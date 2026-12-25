# 桌面与记录核验 · 仅离线

## 桌面入口

开始前、提交 Studio 后均从 Windows 桌面读取 `C:/Users/lww/Desktop/Motor Control Studio.lnk`。快捷方式未改写，后验 SHA-256 `f7fed1fdc9c4f995b65daa4b37fbe412856764dc8b78171d21a5b4bc44bd1ff7`。起始目录决定同名包的版本。

| 项目 | 修改前 | 本次复核 |
|---|---|---|
| 解释器 | `D:/Project/AXU5EV/.runtime/studio/venv/Scripts/python.exe` | 相同 |
| 参数 | `-m scripts.motor_control_studio` | 相同，无外部覆盖 |
| 起始位置 | `C:/Users/lww/.codex/worktrees/t11/AXU5EV` | 相同，保留此工作树及分支 |
| 模块与参数 | 该目录下 scripts/motor_control_studio 的 window.py、parameters.py、e4_motor.json，app2 | 相同位置，app3，配置文件未变 |

用快捷方式读出的解释器、模块名和实际工作目录在隔离 QSettings 下经 runpy 执行 [__main__.py](../../../../scripts/motor_control_studio/__main__.py)，Qt offscreen。标题 AXU5EV Motor Control Studio 3 · E4 双核控制 · E4-2。初始 worker 为空、无已连接身份、连接按钮可用。实取模块与 E4 参数路径均命中 t11，mbdl4-e4-2，0x45344103 / 0x45345001，指纹与[清单](manifest.json)相同。未操作用户正在使用的窗口、现场网络或桌面偏好。后续操作用同一解释器、真实 Studio 类和本机回环，未做 Windows Shell 人工双击验收。

恢复入口时按表还原三项属性。回退固件须同时选用已核对的 [app2 源码](https://github.com/kazecode666/AXU5EV/tree/640c6ddaf3b2694df65ce81558fc8a320230f417/scripts/motor_control_studio)所在干净工作树根作起始位置，禁止用本版解释 app2。合并后待主目录独立完成本地模型和分支同步、确认含 #108 合并点，再把快捷方式起始位置切到该主线工作树根，保留解释器与参数，断开状态重启，核对标题、模块、参数、清单。异常先恢复 t11。当前主目录仍是另一分支，不能提前切换。现场仅需双击快捷方式。

## 数据如何核对

1. [6 个 Qt 操作用例](qt.txt)覆盖禁驱动、旧包和错配拒绝、过期确认、复位编号、首故障测速、退出和抢占。[3 个记录用例](recording.txt)验证有符号原码和名义电压、掩码撤销、采样版本不匹配、无效帧、事件回看、换启动代号不做差、校准前后统计及 STOP 回执后新帧。旧记录缺字段显示未知。
2. [全流程](flow.txt)使用 [test_e42_flow.py](../../../../tests/test_e42_flow.py)，离线双核代码及真实 Qt 控件。记录前断开初始状态另按上节核对。模拟原码及推进节奏由夹具指定，PL 回执与现场灯态均为模拟。截图含义见[操作卡](../E4_2_ZH.md)。开发中首版截图曾选中折叠菜单内的隐藏项，同步保存 PNG 时也遇到过期确认和连接中断，均未绕过联锁。改为标注可见入口、等新帧、断开后保存图像。最终运行通过。
3. 本地 t11 的 `.runtime/e4/app3/95d2f371a9174e67b73237fdaac8282b/` 保留未标注原图及 records 原目录。[experiment 摘录](experiment_excerpt.json)保存模拟标识、版本、参数、操作和回执、两核代号、诊断、阶段、PC 延迟摘要、现场备注及本地文件哈希。host 夹具不带 ARM 源码戳，记录为 null。ELF 的版本戳见[构建核对](pair.txt)。[trend 摘录](trend_excerpt.csv)取全部 49 行的 26 个字段。回看后导出 export_001.csv，按列名逐行比较与本次 trend.csv 的 118 个字段全部相同。图中标记挂在事件后的首个 PC 样本，悬停看合并事件。精确顺序查 JSON 与采样号。
4. 初始草稿按 nominal 提交版本 1。零流前后有效趋势窗口各 6 / 10 点，三相和均值约 −0.420554 / 0 A。前者是人为给定的原码与旧草稿的差，不能作台架结论。PL 模拟结果单独为 1024 点，活动版本 2，偏置 10813 / 10812 / 10814 count。CH5 3656 count，母线栏全空，FOC 和预充均否。有效窗按掩码、三相活动与采样版本、健康、校准状态分组，列 n、均值、最小、最大、总体标准差和峰峰值。不足两点不报波动。
5. 同次启动 1 / 1，三份诊断 IRQ 和精确 ACK 都为 11802 → 27792 → 31742，增量 15990 / 3950。COMMIT、overrun、reject 均为零。STOP 回执后新帧 29292，CTRL_EN 请求撤销、逻辑输出禁止。板上时延、仪表、实际灯态和端子均 NOT_RUN。
