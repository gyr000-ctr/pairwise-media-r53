"""shadowcascade 核心 API（初始未实现，仅标准库）。"""


class Cascade:
    def __init__(self, near, far, levels, overlap):
        """构造"""
        raise NotImplementedError

    def splits(self):
        """分割点"""
        raise NotImplementedError

    def to_uv(self, level, pos):
        """世界到 UV"""
        raise NotImplementedError

    def visible(self, depth, uv, ref):
        """阴影比较"""
        raise NotImplementedError
