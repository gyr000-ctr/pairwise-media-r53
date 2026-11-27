"""edgeloop 核心 API（仅使用 Python 标准库）。

术语
----
- ring（边环带）：在四边形面中沿对边前进形成的边序列。遇到非四边形面
  或边界边时终止，不会绕回。
- loop（边环）：从一个顶点出发，沿四价顶点的对边前进形成的边序列。
  非四价顶点阻断前进。
- valence（价数）：以该顶点为端点的不同边的数量。

所有边都以规范化元组 ``(min, max)`` 返回，因此结果与起点边的朝向无关、
两次调用完全确定。拓扑运算只使用整数索引，不涉及浮点。
"""

from collections import deque

__all__ = [
    "EdgeLoop",
    "EdgeLoopError",
    "MeshError",
    "InvalidEdgeError",
    "InvalidVertexError",
]


class EdgeLoopError(ValueError):
    """本模块所有错误的基类（同时是 :class:`ValueError`）。"""


class MeshError(EdgeLoopError):
    """网格本身非法（空网格、坏面、非流形边等）。"""


class InvalidEdgeError(EdgeLoopError):
    """起点边在网格中不存在。"""


class InvalidVertexError(EdgeLoopError):
    """起点顶点在网格中不存在。"""


class EdgeLoop:
    """半边风格的网格拓扑，仅依赖标准库。

    参数
    ----
    verts:
        顶点序列，每项为长度 >= 1 的坐标序列。
    faces:
        面序列，每项为顶点索引元组/列表，面至少包含 3 个互不相同的
        合法索引；一条边最多属于两个面（流形网格）。
    """

    def __init__(self, verts, faces):
        face_list = self._validate(verts, faces)

        n = len(verts)
        self._nverts = n
        # face -> ((a, b), (b, c), ...) 规范化边
        self._face_edges = []
        # 规范化边 -> 相邻面列表（长度 1 为边界边，2 为内部边）
        edge_faces = {}
        # 顶点 -> 入射边集合
        incident = [set() for _ in range(n)]
        # 顶点 -> {入射边: 同面内出射边}，用于面扇区环向排序
        fan_next = [dict() for _ in range(n)]

        seen_faces = set()

        for fi, face in enumerate(face_list):
            f = tuple(face)
            key = f
            if key in seen_faces:
                raise MeshError("duplicate face at index %d" % fi)
            seen_faces.add(key)

            m = len(f)
            fedges = []
            for k in range(m):
                a = f[k]
                b = f[(k + 1) % m]
                e = (a, b) if a < b else (b, a)
                fedges.append(e)
                adj = edge_faces.get(e)
                if adj is None:
                    edge_faces[e] = [fi]
                elif len(adj) == 2:
                    raise MeshError(
                        "non-manifold edge %r shared by more than two faces" % (e,)
                    )
                else:
                    adj.append(fi)
                incident[a].add(e)
                incident[b].add(e)

            self._face_edges.append(tuple(fedges))
            for k, v in enumerate(f):
                prev_v = f[(k - 1) % m]
                next_v = f[(k + 1) % m]
                e_in = (prev_v, v) if prev_v < v else (v, prev_v)
                e_out = (v, next_v) if v < next_v else (next_v, v)
                # 同一入射边出现两个出射边说明面扇区不自洽；不直接报错，
                # 保留先到的一条，后续环向排序无法闭合时自然阻断该顶点。
                fan_next[v].setdefault(e_in, e_out)

        self._edge_faces = edge_faces
        # 冻结为排序元组，保证遍历顺序确定
        self._incident = [tuple(sorted(s)) for s in incident]
        self._edges = tuple(sorted(edge_faces))
        self._nfaces = len(face_list)
        self._fan_next = fan_next

        self._ring_links = self._build_ring_links()
        self._loop_links = self._build_loop_links()

    # ------------------------------------------------------------------ 校验
    @staticmethod
    def _validate(verts, faces):
        try:
            n = len(verts)
        except TypeError:
            raise MeshError("verts must be a sized sequence")
        if n == 0:
            raise MeshError("mesh must contain at least one vertex")
        for vi, v in enumerate(verts):
            try:
                if len(v) < 1:
                    raise MeshError("vertex %d has no coordinates" % vi)
                iter(v)
            except TypeError:
                raise MeshError("vertex %d is not a coordinate sequence" % vi)

        try:
            face_list = list(faces)
        except TypeError:
            raise MeshError("faces must be a sequence")
        if not face_list:
            raise MeshError("mesh must contain at least one face")

        for fi, face in enumerate(face_list):
            try:
                f = tuple(face)
            except TypeError:
                raise MeshError("face %d is not a sequence of indices" % fi)
            if len(f) < 3:
                raise MeshError("face %d has fewer than 3 vertices" % fi)
            if any(not isinstance(idx, int) or isinstance(idx, bool) for idx in f):
                raise MeshError("face %d contains a non-integer index" % fi)
            if min(f) < 0 or max(f) >= n:
                raise MeshError("face %d references an out-of-range vertex" % fi)
            if len(set(f)) != len(f):
                raise MeshError("face %d contains a repeated vertex" % fi)
            face_list[fi] = f
        return face_list

    # ------------------------------------------------------------- 拓扑构建
    def _build_ring_links(self):
        """ring 邻接：每个四边形面把两条对边相连。

        非四边形面不产生任何连接，ring 走到这里即被阻断；边界边没有
        另一侧的面，同样终止。
        """
        links = {e: [] for e in self._edges}
        for fedges in self._face_edges:
            if len(fedges) != 4:
                continue
            for i, j in ((0, 2), (1, 3), (2, 0), (3, 1)):
                links[fedges[i]].append(fedges[j])
        for e in links:
            # 去重并排序，保证 BFS 顺序确定
            links[e] = tuple(sorted(set(links[e])))
        return links

    def _build_loop_links(self):
        """loop 邻接：四价顶点处的对边配对。

        在顶点 v 的面扇区中按环向排好入射边，若恰好有 4 条边且面扇区
        闭合（流形），则第 i 条与第 i+2 条互为对边。非四价顶点不产生
        任何配对，loop 在此终止。
        """
        links = {e: [] for e in self._edges}
        for v in range(self._nverts):
            edges_here = self._incident[v]
            if len(edges_here) != 4:
                continue
            fan = self._order_fan(v, edges_here)
            if fan is None:
                # 面扇区无法闭合（非流形顶点），不配对
                continue
            for i in range(4):
                a = fan[i]
                b = fan[(i + 2) % 4]
                links[a].append(b)
        for e in links:
            links[e] = tuple(sorted(set(links[e])))
        return links

    def _order_fan(self, v, edges_here):
        """把顶点 v 的 4 条入射边按环向排序；无法闭合时返回 None。"""
        nxt_map = self._fan_next[v]
        ordered = [edges_here[0]]
        for _ in range(3):
            nxt = nxt_map.get(ordered[-1])
            if nxt is None or nxt not in edges_here or nxt in ordered:
                return None
            ordered.append(nxt)
        # 闭合校验：最后一条边必须绕回第一条
        if nxt_map.get(ordered[-1]) != ordered[0]:
            return None
        return tuple(ordered)

    # ------------------------------------------------------------- 内部工具
    def _check_edge(self, edge):
        try:
            a, b = edge
        except (TypeError, ValueError):
            raise InvalidEdgeError("edge must be a pair of vertex indices")
        if not isinstance(a, int) or isinstance(a, bool):
            raise InvalidEdgeError("edge endpoint %r is not an integer" % (a,))
        if not isinstance(b, int) or isinstance(b, bool):
            raise InvalidEdgeError("edge endpoint %r is not an integer" % (b,))
        if not (0 <= a < self._nverts and 0 <= b < self._nverts):
            raise InvalidEdgeError("edge %r references an out-of-range vertex" % (edge,))
        key = (a, b) if a < b else (b, a)
        if a == b or key not in self._edge_faces:
            raise InvalidEdgeError("edge %r does not exist in the mesh" % (edge,))
        return key

    def _check_vert(self, vert):
        if not isinstance(vert, int) or isinstance(vert, bool):
            raise InvalidVertexError("vertex %r is not an integer" % (vert,))
        if not 0 <= vert < self._nverts:
            raise InvalidVertexError(
                "vertex %d is out of range [0, %d)" % (vert, self._nverts)
            )
        return vert

    @staticmethod
    def _bfs(seeds, links):
        """从若干种子边出发做广度优先遍历，返回规范化边列表。"""
        visited = set()
        result = []
        queue = deque()
        for seed in sorted(seeds):
            if seed not in visited:
                visited.add(seed)
                result.append(seed)
                queue.append(seed)
        while queue:
            cur = queue.popleft()
            for nxt in links[cur]:
                if nxt not in visited:
                    visited.add(nxt)
                    result.append(nxt)
                    queue.append(nxt)
        return result

    # ------------------------------------------------------------------ API
    def ring(self, edge):
        """返回包含 ``edge`` 的边环带（ring）。

        沿四边形面的对边向两侧广度优先扩展；边界边终止而非绕回，
        非四边形面阻断扩展。返回规范化边元组的列表，首项为规范化后的
        起点边。
        """
        seed = self._check_edge(edge)
        return self._bfs((seed,), self._ring_links)

    def loop(self, vert):
        """返回从顶点 ``vert`` 出发可达的边环（loop）。

        仅在四价顶点处按对边前进，非四价顶点阻断。返回规范化边元组
        的列表。
        """
        v = self._check_vert(vert)
        return self._bfs(self._incident[v], self._loop_links)

    def valence(self, vert):
        """返回顶点的价数（入射边数量），类型为 int。"""
        v = self._check_vert(vert)
        return len(self._incident[v])

    # ------------------------------------------------------------- 拓扑信息
    @property
    def num_vertices(self):
        return self._nverts

    @property
    def num_edges(self):
        return len(self._edges)

    @property
    def num_faces(self):
        return self._nfaces

    def is_boundary(self, edge):
        """边是否为边界边（仅属于一个面）。"""
        key = self._check_edge(edge)
        return len(self._edge_faces[key]) == 1

    def euler(self):
        """欧拉示性数 V - E + F。

        对可定向闭流形网格等于 ``2 - 2g``；带边界网格再减去边界环数。
        可用于校验环长度与整体拓扑是否自洽。
        """
        return self._nverts - len(self._edges) + self._nfaces
