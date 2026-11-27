# tessfactor

## 题面（可直接粘贴）

细分因子与自适应（边缘/内部）。约束：三角形细分因子按边长与屏幕误差计算，与解析式 ≤1e-9；因子必须钳制到 [1, max] 且取整规则确定（向上取偶/奇）；水面细分时共享边两侧因子必须一致；总三角形数按因子公式精确（≤1e-12）；1 万次不超过 300 ms；非法最大因子可区分报错。 工作目录为仓库内的 tessfactor/。 验收：cd tessfactor && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd tessfactor && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：图形渲染
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
