# deferredgbuf

## 题面（可直接粘贴）

延迟 G-Buffer 打包与法线重建。约束：法线压到 2 分量后重建与原始单位法线夹角 ≤0.5 度；深度按对数分布量化后相对误差 ≤1e-3；位置由深度+屏幕坐标反投影，与输入位置 ≤1e-6；打包/解包往返无损的部分必须逐位一致；非法缓冲尺寸可区分报错；100 万像素不超过 500 ms。 工作目录为仓库内的 deferredgbuf/。 验收：cd deferredgbuf && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd deferredgbuf && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：图形渲染
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
