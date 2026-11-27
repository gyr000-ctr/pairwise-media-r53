"""normalencode 核心 API（仅使用 Python 标准库）。

三种单位法线编码，编码输出统一为落在 [0, 1] 的 (u, v) 二元组：

- ``sphere``：方位角 + 线性 z 的球面参数化（u 编码方位角、v 线性编码 z）。
             该参数化的 Jacobi 行列式恰为常数 4*pi，本身也是等面积映射。
- ``oct``：  等面积球面编码。每个半球先做 Lambert 方位等面积投影到单位
             圆盘（rho in [0,1]），再用等面积极坐标 u=rho^2、方位角线性
             映射到 v，把圆盘铺成矩形；前半球占单位正方形上半
             （v in [0.5,1)）、后半球占下半（v in [0,0.5)），两半区互斥。
             整条链 Jacobi 行列式恒为 4*pi，因此在单位球面上严格等面积
             （仅存浮点级误差）。
- ``hemi``： Lambert 方位等面积半球投影，仅接受 z >= 0 的法线。

零向量与非法编码分别抛出可区分的异常（均为 ValueError 子类）：
零向量 -> :class:`ZeroNormalError`；非法/越界编码 -> :class:`InvalidEncodingError`。
"""

from math import atan2, cos, isfinite, pi, sin, sqrt

__all__ = (
    "NormalEncode",
    "NormalEncodeError",
    "ZeroNormalError",
    "InvalidNormalError",
    "InvalidEncodingError",
)

_TWO_PI = 2.0 * pi


class NormalEncodeError(ValueError):
    """normalencode 所有可区分报错的公共基类。"""


class ZeroNormalError(NormalEncodeError):
    """对零向量进行编码。"""


class InvalidNormalError(NormalEncodeError):
    """法线含 NaN/Inf，或半球编码收到 z < 0 的法线。"""


class InvalidEncodingError(NormalEncodeError):
    """解码时收到越界或含 NaN/Inf 的 (u, v) 编码。"""


def _unit(normal):
    """校验并归一化法线，返回单位向量三元组。"""
    try:
        x, y, z = normal
    except (TypeError, ValueError):
        raise TypeError("normal must be a 3-component sequence") from None
    if not (isfinite(x) and isfinite(y) and isfinite(z)):
        raise InvalidNormalError("normal contains NaN or Inf")
    length = sqrt(x * x + y * y + z * z)
    if length == 0.0:
        raise ZeroNormalError("zero vector cannot be encoded")
    inv = 1.0 / length
    return x * inv, y * inv, z * inv


def _clamp01(t):
    if t < 0.0:
        return 0.0
    if t > 1.0:
        return 1.0
    return t


def _lambert_to_disk(x, y, zp):
    """Lambert 方位等面积投影：前半球坐标系（zp >= 0）-> 单位圆盘 (a, b)。

    rho^2 = 1 - zp，赤道处 rho=1、极点处 rho=0。后半球先把 z 翻成 -z
    得到 zp，再调用本函数，水平分量全程保持不变。
    """
    k = 1.0 / sqrt(1.0 + zp)
    return x * k, y * k


def _disk_to_hemi(a, b, front):
    """Lambert 逆投影：单位圆盘 -> 半球单位向量（无三角函数）。

    始终先在前半球坐标系求 (x, y, zp)（zp >= 0）；后半球仅翻转 z 符号，
    水平分量保持，确保与正向投影严格互逆。
    """
    rho2 = a * a + b * b
    if rho2 == 0.0:
        return (0.0, 0.0, 1.0 if front else -1.0)
    zp = 1.0 - rho2                     # 前半球坐标，恒 >= 0
    horiz = sqrt(max(0.0, 1.0 - zp * zp))
    m = horiz / sqrt(rho2)
    x = a * m
    y = b * m
    return (x, y, zp if front else -zp)


class NormalEncode:
    """法线编码器：encode / decode 均以 method 字符串选择编码方式。"""

    def encode(self, normal, method):
        """将单位法线编码为 [0, 1] 区间的 (u, v)。"""
        x, y, z = _unit(normal)

        if method == "sphere":
            u = 0.5 + atan2(y, x) / _TWO_PI
            v = 0.5 - z * 0.5

        elif method == "oct":
            # 1) 半球 Lambert 等面积投影：球面 -> 单位圆盘
            front = z >= 0.0
            zp = z if front else -z
            a, b = _lambert_to_disk(x, y, zp)
            # 2) 等面积极坐标：u=rho^2（径向），方位角 phi 线性铺到 v。
            #    前半球占 v in [0.5, 1)，后半球占 v in [0, 0.5)，两半区互斥，
            #    沿 v=0.5 切分，赤道（rho=1, u=1）在两半区各自闭合，无重叠歧义。
            rho2 = a * a + b * b
            phi = atan2(b, a)
            if phi < 0.0:
                phi += _TWO_PI
            t = phi / _TWO_PI              # in [0, 1)
            u = rho2
            v = 0.5 + 0.5 * t if front else 0.5 * t

        elif method == "hemi":
            if z < 0.0:
                raise InvalidNormalError("hemi encoding requires z >= 0")
            a, b = _lambert_to_disk(x, y, z)
            u = 0.5 + 0.5 * a
            v = 0.5 + 0.5 * b

        else:
            raise ValueError("unknown method: %r" % (method,))

        # 硬钳制到 [0, 1]，消除 ~1e-16 级别的浮点抖动
        return (_clamp01(u), _clamp01(v))

    def decode(self, uv, method):
        """将 (u, v) 解码回单位法线三元组。"""
        try:
            u, v = uv
        except (TypeError, ValueError):
            raise TypeError("uv must be a 2-component sequence") from None
        if not (isfinite(u) and isfinite(v)):
            raise InvalidEncodingError("uv contains NaN or Inf")

        if method == "hemi":
            # 半球解码：越界钳制而不是报错
            u = _clamp01(u)
            v = _clamp01(v)
            a = u + u - 1.0
            b = v + v - 1.0
            rho2 = a * a + b * b
            if rho2 > 1.0:
                inv = 1.0 / sqrt(rho2)
                a *= inv
                b *= inv
            return _disk_to_hemi(a, b, True)

        # sphere / oct 不允许越界编码
        if not (0.0 <= u <= 1.0 and 0.0 <= v <= 1.0):
            raise InvalidEncodingError("uv out of [0, 1]")

        if method == "sphere":
            phi = _TWO_PI * (u - 0.5)
            z = 1.0 - 2.0 * v
            s2 = 1.0 - z * z
            s = sqrt(s2) if s2 > 0.0 else 0.0
            return (s * cos(phi), s * sin(phi), z)

        if method == "oct":
            # 半区 -> 方位角与径向，同时判定前/后半球。
            # 前半球 v in [0.5, 1)，后半球 v in [0, 0.5)，两半区互斥，
            # 故 v >= 0.5 唯一确定前半球，极点也不会落到错误半区。
            front = v >= 0.5
            t = (2.0 * v - 1.0) if front else (2.0 * v)
            phi = _TWO_PI * t
            rho = sqrt(max(0.0, u))
            a = rho * cos(phi)
            b = rho * sin(phi)
            return _disk_to_hemi(a, b, front)

        raise ValueError("unknown method: %r" % (method,))

    def solid_angle_error(self, method):
        """最大相对面积偏差（单位球面面积元 vs 均匀正方形面积元）。

        在单位正方形网格中心用有限差分求解码映射的 Jacobi 行列式
        J = |dn/du x dn/dv|，与理想等面积值比较，返回 max|J/J0 - 1|。
        整球编码理想值 4*pi；半球编码有效域为圆盘（uv 面积 pi/4），理想值 8。
        """
        if method == "hemi":
            # 半球有效域为圆盘，uv 面积 pi/4 对应半球立体角 2*pi，理想 J=8
            ideal = 8.0
        elif method in ("sphere", "oct"):
            # 整球立体角 4*pi 铺满单位正方形（面积 1），理想 Jacobi 行列式 4*pi
            ideal = 4.0 * pi
        else:
            raise ValueError("unknown method: %r" % (method,))

        grid = 48
        step = 1.0 / grid
        # 步长取小一些：oct 在 v=0.5 处有前/后半球接缝，跨接缝的有限差分
        # 会得到伪梯度；h=1e-5 配合避开接缝的网格中心，可把测量误差压到 1% 内。
        h = 1e-5
        h2 = h * h
        decode = self.decode
        worst = 0.0

        for i in range(grid):
            u = (i + 0.5) * step
            for j in range(grid):
                v = (j + 0.5) * step
                if method == "hemi":
                    # 圆盘外为钳制区，不参与面积度量
                    if (2.0 * u - 1.0) ** 2 + (2.0 * v - 1.0) ** 2 > 1.0:
                        continue
                n0 = decode((u, v), method)
                nu = decode((u + h, v), method)
                nv = decode((u, v + h), method)

                ax = nu[0] - n0[0]
                ay = nu[1] - n0[1]
                az = nu[2] - n0[2]
                bx = nv[0] - n0[0]
                by = nv[1] - n0[1]
                bz = nv[2] - n0[2]

                cx = ay * bz - az * by
                cy = az * bx - ax * bz
                cz = ax * by - ay * bx
                jac = sqrt(cx * cx + cy * cy + cz * cz) / h2

                err = abs(jac / ideal - 1.0)
                if err > worst:
                    worst = err
        return worst
