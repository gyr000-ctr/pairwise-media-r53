# normalencode

## 题面（可直接粘贴）

法线编码（球面/八面体/半球）。约束：编码-解码往返夹角 ≤0.1 度（三种编码各自校验）；八面体编码在单位球面上均匀（面积偏差 ≤5%）；半球编码只接受 z≥0 且越界钳制；编码值落在 [0,1] 区间（≤1e-12）；10 万次不超过 300 ms；零向量与非法编码可区分报错。 工作目录为仓库内的 normalencode/。 验收：cd normalencode && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd normalencode && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：图形渲染
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
