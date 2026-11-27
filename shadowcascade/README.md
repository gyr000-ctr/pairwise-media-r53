# shadowcascade

## 题面（可直接粘贴）

级联阴影贴图分割与采样。约束：对数分割点单调且覆盖 [near, far]（≤1e-9）；级间重叠比例固定；世界坐标到级联 UV 的映射与其逆互逆（≤1e-6）；阴影比较用偏移后深度且不产生自阴影（可测）；1 万次采样不超过 400 ms；非法级数可区分报错。 工作目录为仓库内的 shadowcascade/。 验收：cd shadowcascade && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd shadowcascade && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：图形渲染
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
