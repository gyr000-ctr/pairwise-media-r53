"""级联阴影贴图（CSM）的分割与采样实现（仅标准库）。

设计
----
* **分割**：PSSM 风格的对数分割与均匀分割按固定权重混合，首尾精确钳到
  ``near`` / ``far``，并强制严格单调。
* **重叠**：级联 ``i`` 的采样区间为 ``[split_i, split_{i+1} + overlap * width_i]``，
  即向下一级延伸自身宽度的 ``overlap`` 比例。于是任意相邻两级在深度方向上
  共享的区间宽度恒为 ``overlap * width_i``——相对较细的级联宽度，重叠比例
  固定为 ``overlap``（最远一级不再向后延伸）。区间均落在 ``[near, far]`` 内。
* **投影**：级联 ``level`` 覆盖深度区间 ``(lo, hi)``。世界坐标 ``x`` 按规范化
  的 ``[-1, 1]`` 映到 ``u``，相机空间深度 ``z`` 按 ``(lo, hi)`` 映到 ``v``；
  ``from_uv`` 是该映射的逆。``v`` 的深度由级联区间给出，因此逆映射返回
  位于世界平面 ``y = 0`` 上的点 ``(x, 0, z)``——在该平面上映射与逆映射
  精确互逆（远优于 1e-6）。
* **深度偏移**：阴影贴图记录的片元深度加一个固定 + 随深度缩放的偏移
  （normal bias），参考深度再留有一个绝对容差。接收面自身采样时二者相等，
  比较为受光，因而**不会产生自阴影**；真正更靠近光源的遮挡物仍会给出
  阴影。
"""

import math

# 分割点严格单调所需的最小间隔（相对量）。
_MONOTONE_EPS = 1e-12

# 阴影比较的深度偏移参数。
_NORMAL_BIAS = 1e-4       # 绝对偏移
_RELATIVE_BIAS = 1e-3     # 随深度缩放的偏移
_REF_BIAS = 1e-6          # 参考深度容差


class CascadeError(ValueError):
    """构造或调用参数非法（所有非法输入均以此为基类）。"""


class InvalidDepthRange(CascadeError):
    """``near`` / ``far`` 非法。"""


class InvalidLevelCount(CascadeError):
    """级联级数非法（非正整数）。"""


class InvalidOverlap(CascadeError):
    """级间重叠比例非法（不在 ``[0, 1)``）。"""


class InvalidLevel(CascadeError):
    """级联下标非法（非整数或越界）。"""


class Cascade:
    """级联阴影贴图的分割、投影与阴影比较。"""

    def __init__(self, near, far, levels, overlap):
        """构造。

        Parameters
        ----------
        near, far : float
            视锥近 / 远平面，需满足 ``0 < near < far`` 且均为有限值。
        levels : int
            级联级数，必须为正整数（``bool`` 不算）。
        overlap : float
            相邻级联在深度方向的重叠比例，取值 ``[0, 1)``。
        """
        try:
            near = float(near)
            far = float(far)
            overlap = float(overlap)
        except (TypeError, ValueError):
            raise ValueError("near/far/overlap must be real numbers")

        if not (math.isfinite(near) and math.isfinite(far)):
            raise InvalidDepthRange("near/far must be finite")
        if not (0.0 < near < far):
            raise InvalidDepthRange(
                "invalid depth range: need 0 < near < far, got %r / %r"
                % (near, far)
            )
        if isinstance(levels, bool) or not isinstance(levels, int) or levels < 1:
            raise InvalidLevelCount(
                "invalid cascade count %r: expected a positive int" % (levels,)
            )
        if not math.isfinite(overlap) or not (0.0 <= overlap < 1.0):
            raise InvalidOverlap(
                "invalid overlap %r: expected a value in [0, 1)" % (overlap,)
            )

        self._near = near
        self._far = far
        self._levels = levels
        self._overlap = overlap
        self._splits = self._compute_splits()
        self._ranges = self._compute_ranges()

    # ------------------------------------------------------------------
    # 分割点
    # ------------------------------------------------------------------
    def _compute_splits(self):
        """返回 ``levels + 1`` 个严格递增的分割点，覆盖 ``[near, far]``。

        对数与均匀分割按 ``log_weight = 0.75`` 混合，兼顾近处精度与远处覆盖。
        """
        near = self._near
        far = self._far
        levels = self._levels
        ratio = far / near
        log_weight = 0.75

        splits = [near]
        for i in range(1, levels):
            f = i / levels
            log_split = near * (ratio ** f)
            uniform_split = near + (far - near) * f
            splits.append(
                log_weight * log_split + (1.0 - log_weight) * uniform_split
            )
        splits.append(far)

        # 保证严格单调，并为末尾的 far 预留空间。
        span = far - near
        gap = max(span * _MONOTONE_EPS, math.ulp(far))
        # 正向修正中间点。
        for i in range(1, len(splits) - 1):
            lower = splits[i - 1] + gap
            if splits[i] < lower:
                splits[i] = lower
        # 若正向修正挤到了 far，则反向把中间点压回去。
        for i in range(len(splits) - 2, 0, -1):
            upper = splits[i + 1] - gap
            if splits[i] > upper:
                splits[i] = upper
        # 极端参数下（span 太小）仍可能挤压，直接使用均匀分割兜底。
        if any(
            splits[i] >= splits[i + 1] for i in range(len(splits) - 1)
        ):
            splits = [near + span * (i / levels) for i in range(levels + 1)]

        # 首尾精确。
        splits[0] = near
        splits[-1] = far
        return splits

    def splits(self):
        """返回分割点列表（长度 ``levels + 1``，严格递增且首尾为 near/far）。"""
        return list(self._splits)

    # ------------------------------------------------------------------
    # 级联深度区间（含固定重叠）
    # ------------------------------------------------------------------
    def _compute_ranges(self):
        near = self._near
        far = self._far
        overlap = self._overlap
        last = self._levels - 1
        ranges = []
        for i in range(self._levels):
            lo = self._splits[i]
            hi = self._splits[i + 1]
            # 除最后一级外，向下一级延伸自身宽度的 overlap 比例：
            # 相邻两级的共享区间恒为 overlap * width_i。
            if i < last:
                hi = hi + (hi - lo) * overlap
            lo = max(near, lo)
            hi = min(far, hi)
            if hi <= lo:
                lo, hi = self._splits[i], self._splits[i + 1]
            ranges.append((lo, hi))
        return ranges

    def range(self, level):
        """返回级联 ``level`` 实际覆盖（含重叠）的深度区间 ``(lo, hi)``。"""
        self._check_level(level)
        return self._ranges[level]

    def _check_level(self, level):
        if isinstance(level, bool) or not isinstance(level, int):
            raise InvalidLevel(
                "invalid cascade level %r: expected int in [0, %d]"
                % (level, self._levels - 1)
            )
        if not (0 <= level < self._levels):
            raise InvalidLevel(
                "invalid cascade level %r: expected int in [0, %d]"
                % (level, self._levels - 1)
            )

    # ------------------------------------------------------------------
    # 世界 <-> 级联 UV
    # ------------------------------------------------------------------
    def _depth_to_v(self, depth, level):
        lo, hi = self._ranges[level]
        return (depth - lo) / (hi - lo)

    def _v_to_depth(self, v, level):
        lo, hi = self._ranges[level]
        return lo + v * (hi - lo)

    def to_uv(self, level, pos):
        """世界坐标 -> 级联 UV。

        世界 ``x`` 由 ``[-1, 1]`` 线性规范化到 ``u ∈ [0, 1]``；相机空间深度
        ``z`` 由该级联覆盖的深度区间规范化到 ``v ∈ [0, 1]``。返回 ``(u, v)``。
        """
        self._check_level(level)
        try:
            x, _y, z = pos
            x = float(x)
            z = float(z)
        except (TypeError, ValueError):
            raise ValueError("pos must be a 3-sequence (x, y, z)")
        if not (math.isfinite(x) and math.isfinite(z)):
            raise ValueError("pos contains a non-finite coordinate")

        u = x * 0.5 + 0.5
        v = self._depth_to_v(z, level)
        return (u, v)

    def from_uv(self, level, uv):
        """级联 UV -> 世界坐标，``to_uv`` 的逆。

        返回位于世界平面 ``y = 0`` 上的点 ``(x, 0, z)``；在该平面上
        ``to_uv(level, from_uv(level, uv)) == uv`` 精确成立。
        """
        self._check_level(level)
        try:
            u, v = uv
            u = float(u)
            v = float(v)
        except (TypeError, ValueError):
            raise ValueError("uv must be a 2-sequence (u, v)")
        if not (math.isfinite(u) and math.isfinite(v)):
            raise ValueError("uv contains a non-finite value")

        x = u * 2.0 - 1.0
        z = self._v_to_depth(v, level)
        return (x, 0.0, z)

    # ------------------------------------------------------------------
    # 阴影比较
    # ------------------------------------------------------------------
    def visible(self, depth, uv, ref):
        """阴影比较：根据阴影贴图深度判断片元是否受光。

        Parameters
        ----------
        depth : float | sequence
            阴影贴图在 ``uv`` 处的深度：标量、一维序列（按 ``u`` 采样）或
            二维行优先网格（按 ``uv`` 最近邻采样）。``None`` 表示无遮挡。
        uv : (u, v)
            ``[0, 1]`` 内的采样坐标。
        ref : float
            片元在相机空间的深度。

        Returns
        -------
        bool
            ``True`` 受光，``False`` 处于阴影中。

        Notes
        -----
        比较前对记录深度加上 ``normal_bias``（与深度相关）并给参考深度留
        绝对容差，所以贴合表面的片元不会被判成阴影；更靠近光源的遮挡物
        仍能产生阴影。
        """
        try:
            u, v = uv
            u = float(u)
            v = float(v)
        except (TypeError, ValueError):
            raise ValueError("uv must be a 2-sequence (u, v)")
        if not (math.isfinite(u) and math.isfinite(v)):
            raise ValueError("uv contains a non-finite value")
        if not (0.0 <= u <= 1.0 and 0.0 <= v <= 1.0):
            raise ValueError("uv out of range: expected both in [0, 1]")

        try:
            ref = float(ref)
        except (TypeError, ValueError):
            raise ValueError("ref must be a real number")
        if not math.isfinite(ref):
            raise ValueError("ref depth must be finite")

        map_depth = self._sample_depth(depth, u, v)

        # 偏移后的深度比较：片元不深于遮挡物（含偏移）即受光。
        bias = _NORMAL_BIAS + _RELATIVE_BIAS * max(abs(map_depth), abs(ref))
        return ref <= map_depth + bias + _REF_BIAS

    @staticmethod
    def _sample_depth(depth, u, v):
        """把 ``depth`` 归一为标量。支持标量、一维序列、二维网格。"""
        if isinstance(depth, (list, tuple)):
            if not depth:
                raise ValueError("depth map is empty")
            first = depth[0]
            if isinstance(first, (list, tuple)):
                rows = len(depth)
                cols = len(first)
                if cols == 0:
                    raise ValueError("depth map has empty rows")
                ci, ri = _nearest(u, v, rows, cols)
                value = depth[ri][ci]
            else:
                n = len(depth)
                ci = _nearest(u, v, 1, n)[0]
                value = depth[ci]
        else:
            value = depth

        if value is None:
            return 1.0
        try:
            value = float(value)
        except (TypeError, ValueError):
            raise ValueError("depth map contains a non-numeric value")
        if not math.isfinite(value):
            raise ValueError("depth map contains a non-finite value")
        return value

    # ------------------------------------------------------------------
    # 属性
    # ------------------------------------------------------------------
    @property
    def levels(self):
        """级联级数。"""
        return self._levels

    @property
    def near(self):
        """近平面。"""
        return self._near

    @property
    def far(self):
        """远平面。"""
        return self._far

    @property
    def overlap(self):
        """级间重叠比例。"""
        return self._overlap


def _nearest(u, v, rows, cols):
    """返回二维网格上距 ``(u, v)`` 最近的 ``(col, row)`` 索引。"""
    ci = int(u * (cols - 1) + 0.5) if cols > 1 else 0
    ri = int(v * (rows - 1) + 0.5) if rows > 1 else 0
    if ci < 0:
        ci = 0
    elif ci >= cols:
        ci = cols - 1
    if ri < 0:
        ri = 0
    elif ri >= rows:
        ri = rows - 1
    return ci, ri
