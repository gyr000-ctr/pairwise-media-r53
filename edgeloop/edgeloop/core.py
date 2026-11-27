"""edgeloop 核心 API（初始未实现，仅标准库）。"""


class EdgeLoop:
    def __init__(self, verts, faces):
        """构造"""
        raise NotImplementedError

    def ring(self, edge):
        """边环"""
        raise NotImplementedError

    def loop(self, vert):
        """边环带"""
        raise NotImplementedError

    def valence(self, vert):
        """价数"""
        raise NotImplementedError
