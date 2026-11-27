"""normalencode 核心 API（初始未实现，仅标准库）。"""


class NormalEncode:
    def encode(self, normal, method):
        """编码"""
        raise NotImplementedError

    def decode(self, uv, method):
        """解码"""
        raise NotImplementedError

    def solid_angle_error(self, method):
        """面积偏差"""
        raise NotImplementedError
