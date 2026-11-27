"""deferredgbuf 核心 API（初始未实现，仅标准库）。"""


class GBuffer:
    def __init__(self, w, h, near, far):
        """构造"""
        raise NotImplementedError

    def encode(self, normal, depth):
        """编码"""
        raise NotImplementedError

    def decode(self, packed):
        """解码"""
        raise NotImplementedError

    def reconstruct(self, pix, depth):
        """反投影"""
        raise NotImplementedError
