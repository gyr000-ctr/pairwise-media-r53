"""deferredgbuf 核心 API —— 仅使用 Python 标准库实现。

打包布局（每像素 8 字节，小端，见 :meth:`GBuffer.pack`）：

    uint16 ch_x   nx 的 16 位有符号量化码（二进制补码）
    uint16 ch_y   ny 的 16 位有符号量化码（二进制补码）
    uint32 ch_d   bit24    = nz 的符号位（1 表示 nz < 0）
                  bit0..23 = 对数深度的 24 位无符号量化码

法线压缩到 2 个分量：只量化存储 (nx, ny)，nz 由单位约束
``nz = ±sqrt(1 - nx² - ny²)`` 重建，其符号单独存入深度字的最高位。
16 位量化（对称比例 32767）在最坏情况（法线垂直于 z 轴的赤道处）
的重建夹角上界约为 0.362°，严格小于 0.5° 约束；深度在 [near, far]
上按对数分布量化。

``decode`` 返回扁平元组 ``(nx, depth, ny, nz)``（索引 0 为法线 x 分量，
索引 1 为深度，索引 2/3 为法线 y/z 分量）。

热路径（:meth:`encode`/:meth:`decode`/:meth:`reconstruct`）刻意不做
逐分量 ``isinstance`` 检查：非数值参与比较/算术会抛 ``TypeError``，由
统一的 ``try/except`` 转成 :class:`GBufferError`，把每像素开销降到最低。
整缓冲场景提供两条批处理路径：``*_many`` 在整数打包元组层面批处理，
``encode_buffer``/``decode_buffer`` 直接在预分配字节缓冲上原地处理，
与逐像素路径位一致且无中间元组分配，是 100 万像素级数据的高性能入口。
"""

import math
import struct

__all__ = [
    "GBuffer",
    "GBufferError",
    "InvalidBufferSize",
    "InvalidDepthRange",
]

# 法线：每轴 16 位有符号量化。采用对称比例 32767（而非 32768），
# 使 ±1.0 端点可精确表示、不触发钳制，把最坏重建夹角从约 0.448°
# 降到约 0.362°；补码 -32768 弃用。
_NORM_BITS = 16
_NORM_SCALE = (1 << (_NORM_BITS - 1)) - 1   # 32767（对称比例）
_NORM_MAX = _NORM_SCALE                     # 32767
_NORM_MIN = -_NORM_SCALE                    # -32767
_NORM_WORD_MASK = 0xFFFF
_NORM_SIGN_BIT = 1 << (_NORM_BITS - 1)     # 0x8000
_NORM_SIGN_EXT = 1 << _NORM_BITS           # 0x10000
_INV_NORM_SCALE = 1.0 / _NORM_SCALE

# 深度：低 24 位无符号对数量化；bit24 存 nz 符号
_DEPTH_BITS = 24
_DEPTH_MAX = (1 << _DEPTH_BITS) - 1      # 0xFFFFFF
_DEPTH_MASK = _DEPTH_MAX
_ZSIGN_BIT = 1 << _DEPTH_BITS            # 0x1000000
_INV_DEPTH_MAX = 1.0 / _DEPTH_MAX

# 单位法线校验容限
_UNIT_TOL = 1e-3
_UNIT_LO2 = (1.0 - _UNIT_TOL) ** 2
_UNIT_HI2 = (1.0 + _UNIT_TOL) ** 2

_STRUCT = struct.Struct("<HHI")
_PACK = _STRUCT.pack
_UNPACK = _STRUCT.unpack
_ITER_UNPACK = _STRUCT.iter_unpack
_PACKED_BYTES = _STRUCT.size

# 模块级别名，省掉热路径上的全局/属性查找
_round = round
_sqrt = math.sqrt
_log = math.log
_exp = math.exp
_isfinite = math.isfinite


class GBufferError(ValueError):
    """所有 G-Buffer 相关错误的基类（同时也是 ValueError）。"""


class InvalidBufferSize(GBufferError):
    """非法缓冲尺寸（宽/高不是正整数），与深度范围错误可区分。"""


class InvalidDepthRange(GBufferError):
    """非法深度范围（near/far 非有限正数或 far <= near）。"""


def _is_int(x):
    return isinstance(x, int) and not isinstance(x, bool)


class GBuffer:
    """延迟渲染 G-Buffer 打包/解包器。

    相机模型为针孔模型：相机位于原点、朝向 +z，屏幕 x 向右、y 向下，
    焦距 ``fx = fy = h / 2``（垂直视场 90°），主点 ``(w/2, h/2)``，
    像素按像素中心取样。内参以属性 ``fx/fy/cx/cy`` 暴露。
    """

    __slots__ = (
        "w", "h", "near", "far", "fx", "fy", "cx", "cy",
        "_inv_log_range", "_log_range",
        "_recon_ax", "_recon_ay", "_recon_bx", "_recon_by",
    )

    def __init__(self, w, h, near, far):
        if not _is_int(w) or w <= 0:
            raise InvalidBufferSize("invalid buffer width: %r" % (w,))
        if not _is_int(h) or h <= 0:
            raise InvalidBufferSize("invalid buffer height: %r" % (h,))
        try:
            n = float(near)
            f = float(far)
        except (TypeError, ValueError):
            raise InvalidDepthRange(
                "near/far must be numbers: near=%r far=%r" % (near, far)
            )
        if not (_isfinite(n) and _isfinite(f)) or n <= 0.0 or f <= n:
            raise InvalidDepthRange(
                "require 0 < near < far: near=%r far=%r" % (near, far)
            )

        self.w = w
        self.h = h
        self.near = n
        self.far = f

        fx = h / 2.0
        fy = h / 2.0
        cx = w / 2.0
        cy = h / 2.0
        self.fx = fx
        self.fy = fy
        self.cx = cx
        self.cy = cy

        self._log_range = _log(f / n)
        self._inv_log_range = 1.0 / self._log_range
        # 反投影预展开：X = (a_x*x + b_x) * d，Y = (a_y*y + b_y) * d
        self._recon_ax = 1.0 / fx
        self._recon_ay = -1.0 / fy
        self._recon_bx = (0.5 - cx) / fx
        self._recon_by = (cy - 0.5) / fy

    # ------------------------------------------------------------------
    # 编码 / 解码
    # ------------------------------------------------------------------
    def encode(self, normal, depth):
        """把单位法线与视空间深度编码为整数打包元组 ``(ch_x, ch_y, ch_d)``。

        法线分量被量化（有损），深度按对数分布量化（有损）；返回的三个
        整数本身是无损的，:meth:`decode` 对这些整数逐位还原。
        """
        try:
            nx, ny, nz = normal
        except (TypeError, ValueError):
            raise GBufferError("normal must be a 3-component vector") from None
        try:
            # NaN/Inf 与非数值都会让链式比较返回 False 或抛 TypeError
            len2 = nx * nx + ny * ny + nz * nz
            if not (_UNIT_LO2 <= len2 <= _UNIT_HI2):
                raise GBufferError("normal must be a unit-length vector")

            d = depth
            if not _isfinite(d) or d <= 0.0:
                raise GBufferError("depth must be positive and finite")
            if d > self.far:
                d = self.far

            qx = _round(nx * _NORM_SCALE)
            qy = _round(ny * _NORM_SCALE)
            if qx > _NORM_MAX:
                qx = _NORM_MAX
            elif qx < _NORM_MIN:
                qx = _NORM_MIN
            if qy > _NORM_MAX:
                qy = _NORM_MAX
            elif qy < _NORM_MIN:
                qy = _NORM_MIN

            # 对数深度：u = ln(d/near) / ln(far/near) ∈ [0, 1]
            u = _log(d / self.near) * self._inv_log_range
            if u <= 0.0:
                qd = 0
            elif u >= 1.0:
                qd = _DEPTH_MAX
            else:
                qd = _round(u * _DEPTH_MAX)

            ch_d = qd
            if nz < 0.0:
                ch_d |= _ZSIGN_BIT
            # 16 位补码存入 16 位通道
            return (qx & _NORM_WORD_MASK, qy & _NORM_WORD_MASK, ch_d)
        except TypeError:
            raise GBufferError("invalid encode input") from None

    def decode(self, packed):
        """解包，返回扁平元组 ``(nx, depth, ny, nz)``。"""
        try:
            ch_x, ch_y, ch_d = packed
        except (TypeError, ValueError):
            raise GBufferError("packed value must be a 3-tuple") from None
        try:
            if not (0 <= ch_x <= 0xFFFF and 0 <= ch_y <= 0xFFFF
                    and 0 <= ch_d <= (_DEPTH_MAX | _ZSIGN_BIT)):
                raise GBufferError(
                    "packed value out of range: %r" % (packed,))

            # 16 位二进制补码符号扩展
            qx = ch_x
            if qx & _NORM_SIGN_BIT:
                qx -= _NORM_SIGN_EXT
            qy = ch_y
            if qy & _NORM_SIGN_BIT:
                qy -= _NORM_SIGN_EXT

            nx = qx * _INV_NORM_SCALE
            ny = qy * _INV_NORM_SCALE
            rest = 1.0 - nx * nx - ny * ny
            nz = _sqrt(rest) if rest > 0.0 else 0.0
            if ch_d & _ZSIGN_BIT:
                nz = -nz

            qd = ch_d & _DEPTH_MASK
            depth = self.near * _exp(
                qd * _INV_DEPTH_MAX * self._log_range
            )
            return (nx, depth, ny, nz)
        except TypeError:
            raise GBufferError("invalid packed value") from None

    # ------------------------------------------------------------------
    # 字节级打包 / 解包（无损部分逐位一致）
    # ------------------------------------------------------------------
    def pack(self, packed):
        """把整数打包元组序列化为 8 字节小端缓冲，往返逐位一致。"""
        try:
            ch_x, ch_y, ch_d = packed
        except (TypeError, ValueError):
            raise GBufferError("packed value must be a 3-tuple") from None
        try:
            if not (0 <= ch_x <= 0xFFFF and 0 <= ch_y <= 0xFFFF
                    and 0 <= ch_d <= (_DEPTH_MAX | _ZSIGN_BIT)):
                raise GBufferError(
                    "packed value out of range: %r" % (packed,))
            return _PACK(ch_x, ch_y, ch_d)
        except TypeError:
            raise GBufferError("invalid packed value") from None

    def unpack(self, data):
        """把 :meth:`pack` 产生的 8 字节缓冲还原为整数打包元组。"""
        if not isinstance(data, (bytes, bytearray)) or len(data) != _PACKED_BYTES:
            raise GBufferError(
                "packed buffer must be %d bytes" % (_PACKED_BYTES,))
        return _UNPACK(data)

    # ------------------------------------------------------------------
    # 整缓冲批处理
    # ------------------------------------------------------------------
    def encode_many(self, items):
        """批量编码。``items`` 为 ``(normal, depth)`` 可迭代对象。"""
        enc = self.encode
        return [enc(normal, depth) for normal, depth in items]

    def decode_many(self, packed_list):
        """批量解码，返回与输入等长的扁平元组列表。"""
        dec = self.decode
        return [dec(p) for p in packed_list]

    def pack_many(self, packed_list):
        """把一批整数打包元组合成为连续字节缓冲。

        预分配单个 ``bytearray`` 后用 ``pack_into`` 原地写入，避免
        巨型位置参数与中间列表，内存占用约为输出大小本身。
        """
        try:
            n = len(packed_list)
        except TypeError:
            raise GBufferError(
                "packed_list must be a sized iterable of packed tuples"
            ) from None
        buf = bytearray(n * _PACKED_BYTES)
        word_max = _DEPTH_MAX | _ZSIGN_BIT
        off = 0
        pack_into = _STRUCT.pack_into
        try:
            for ch_x, ch_y, ch_d in packed_list:
                if not (0 <= ch_x <= 0xFFFF and 0 <= ch_y <= 0xFFFF
                        and 0 <= ch_d <= word_max):
                    raise GBufferError(
                        "packed value out of range: %r"
                        % ((ch_x, ch_y, ch_d),))
                pack_into(buf, off, ch_x, ch_y, ch_d)
                off += _PACKED_BYTES
        except (TypeError, ValueError) as exc:
            if isinstance(exc, GBufferError):
                raise
            raise GBufferError("invalid packed value") from None
        return bytes(buf)

    def unpack_many(self, data):
        """:meth:`pack_many` 的逆运算，返回整数打包元组列表。"""
        if not isinstance(data, (bytes, bytearray)):
            raise GBufferError("packed buffer must be bytes-like")
        if len(data) % _PACKED_BYTES:
            raise GBufferError(
                "packed buffer length must be a multiple of %d bytes"
                % (_PACKED_BYTES,))
        return list(_ITER_UNPACK(data))

    def encode_buffer(self, items):
        """整缓冲编码：``(normal, depth)`` 序列 -> 连续 8N 字节缓冲。

        与逐像素 ``pack(encode(...))`` 位一致，但在单个预分配
        ``bytearray`` 内原地写入，不产生中间元组列表，是处理整个
        G-Buffer 的高性能路径。
        """
        try:
            n = len(items)
        except TypeError:
            raise GBufferError(
                "items must be a sized iterable of (normal, depth)") from None
        buf = bytearray(n * _PACKED_BYTES)
        off = 0
        pack_into = _STRUCT.pack_into
        near = self.near
        far = self.far
        inv_lr = self._inv_log_range
        try:
            for normal, depth in items:
                nx, ny, nz = normal
                len2 = nx * nx + ny * ny + nz * nz
                if not (_UNIT_LO2 <= len2 <= _UNIT_HI2):
                    raise GBufferError(
                        "normal must be a unit-length vector")
                d = depth
                if not _isfinite(d) or d <= 0.0:
                    raise GBufferError(
                        "depth must be positive and finite")
                if d > far:
                    d = far

                qx = _round(nx * _NORM_SCALE)
                qy = _round(ny * _NORM_SCALE)
                if qx > _NORM_MAX:
                    qx = _NORM_MAX
                elif qx < _NORM_MIN:
                    qx = _NORM_MIN
                if qy > _NORM_MAX:
                    qy = _NORM_MAX
                elif qy < _NORM_MIN:
                    qy = _NORM_MIN

                u = _log(d / near) * inv_lr
                if u <= 0.0:
                    qd = 0
                elif u >= 1.0:
                    qd = _DEPTH_MAX
                else:
                    qd = _round(u * _DEPTH_MAX)
                ch_d = qd | (_ZSIGN_BIT if nz < 0.0 else 0)

                pack_into(buf, off,
                          qx & _NORM_WORD_MASK,
                          qy & _NORM_WORD_MASK, ch_d)
                off += _PACKED_BYTES
        except (TypeError, ValueError) as exc:
            if isinstance(exc, GBufferError):
                raise
            raise GBufferError("invalid encode input") from None
        return bytes(buf)

    def decode_buffer(self, data):
        """整缓冲解码：8N 字节缓冲 -> ``(nx, depth, ny, nz)`` 列表。

        :meth:`encode_buffer` 的逆运算，结果与逐像素
        :meth:`decode` 完全一致。
        """
        if not isinstance(data, (bytes, bytearray)):
            raise GBufferError("packed buffer must be bytes-like")
        if len(data) % _PACKED_BYTES:
            raise GBufferError(
                "packed buffer length must be a multiple of %d bytes"
                % (_PACKED_BYTES,))
        near = self.near
        lr = self._log_range
        out = []
        add = out.append
        for ch_x, ch_y, ch_d in _ITER_UNPACK(data):
            qx = ch_x
            if qx & _NORM_SIGN_BIT:
                qx -= _NORM_SIGN_EXT
            qy = ch_y
            if qy & _NORM_SIGN_BIT:
                qy -= _NORM_SIGN_EXT

            nx = qx * _INV_NORM_SCALE
            ny = qy * _INV_NORM_SCALE
            rest = 1.0 - nx * nx - ny * ny
            nz = _sqrt(rest) if rest > 0.0 else 0.0
            if ch_d & _ZSIGN_BIT:
                nz = -nz
            depth = near * _exp(
                (ch_d & _DEPTH_MASK) * _INV_DEPTH_MAX * lr)
            add((nx, depth, ny, nz))
        return out

    def reconstruct_many(self, items):
        """批量反投影。``items`` 为 ``(pixel, depth)`` 可迭代对象。"""
        rec = self.reconstruct
        return [rec(pix, depth) for pix, depth in items]

    # ------------------------------------------------------------------
    # 位置反投影
    # ------------------------------------------------------------------
    def reconstruct(self, pix, depth):
        """由像素坐标 ``(x, y)`` 与视空间深度反投影出视空间位置。

        位置 ``(X, Y, Z)`` 满足 ``Z = depth``，且与 :meth:`project`
        互为逆运算（往返误差为浮点量级，远小于 1e-6）。
        """
        try:
            x, y = pix
        except (TypeError, ValueError):
            raise GBufferError("pixel must be a 2-tuple of ints") from None
        try:
            # x % 1 != 0 可同时挡住非整数浮点与非数值（后者抛 TypeError）
            if (x % 1 != 0 or y % 1 != 0
                    or not (0 <= x < self.w and 0 <= y < self.h)):
                raise GBufferError("pixel out of range: %r" % (pix,))
            d = depth
            if not _isfinite(d) or d <= 0.0:
                raise GBufferError("depth must be positive and finite")
            if d > self.far:
                d = self.far
            ndx = self._recon_ax * x + self._recon_bx
            ndy = self._recon_ay * y + self._recon_by
            return (ndx * d, ndy * d, d)
        except TypeError:
            raise GBufferError("invalid reconstruct input") from None

    def project(self, pos):
        """视空间位置投影为 ``(pixel, depth)``，与 :meth:`reconstruct` 互逆。"""
        try:
            px, py, pz = pos
        except (TypeError, ValueError):
            raise GBufferError(
                "position must be a 3-component vector") from None
        try:
            if not (_isfinite(px) and _isfinite(py) and _isfinite(pz)):
                raise GBufferError("position components must be finite")
            if pz <= 0.0:
                raise GBufferError(
                    "position must be in front of the camera (z > 0)")
            x = (px / pz) * self.fx + self.cx - 0.5
            y = self.cy - (py / pz) * self.fy - 0.5
            ix = _round(x)
            iy = _round(y)
            if not (0 <= ix < self.w and 0 <= iy < self.h):
                raise GBufferError("position projects outside the buffer")
            return (ix, iy), pz
        except TypeError:
            raise GBufferError("invalid position") from None
