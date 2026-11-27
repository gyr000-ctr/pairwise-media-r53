"""tessfactor 核心 API（初始未实现，仅标准库）。"""


class TessFactor:
    def __init__(self, max_factor, target_px):
        """构造"""
        raise NotImplementedError

    def factor(self, length, dist):
        """单边因子"""
        raise NotImplementedError

    def watertight(self, a, b):
        """共享边一致性"""
        raise NotImplementedError

    def triangles(self, edge, inner):
        """三角形数"""
        raise NotImplementedError
