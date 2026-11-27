# edgeloop

## 题面（可直接粘贴）

边环选择与带（edge loop/ring）。约束：环按四价顶点规则沿对边前进，与广度优先参考实现一致（≤1e-12）；边界边终止而非绕回；非四价顶点阻断；环长度与网格拓扑一致（欧拉校验）；1 万边不超过 400 ms；非法起点与非法网格可区分报错。 工作目录为仓库内的 edgeloop/。 验收：cd edgeloop && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd edgeloop && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：图形渲染
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
