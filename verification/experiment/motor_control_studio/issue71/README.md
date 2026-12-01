# Motor Control Studio V2.2 · 离线验收

对应 [Issue #71](https://github.com/kazecode666/AXU5EV/issues/71)。V2.2 开发基于 PR #68 的 R2 审查提交 `295f9d66cf164decc27b05051cb4e79770aea6ca`，提交审查时以包含 PR #68 的 `main` 提交 `ab34653f7270e72379e640e5de5c6c23a24ea15e` 为基线。[R1 分支审查](https://github.com/kazecode666/AXU5EV/issues/71#issuecomment-7303840019) · [字段映射](FIELD_MAP_ZH.md) · [中文操作说明](../../../../docs/MOTOR_CONTROL_STUDIO_ZH.md)

## Windows 界面

截图为 Windows Qt 客户区，测试窗口设置为 1080×570 逻辑像素，并以 Qt 缩放分别验证 100% 和 125%。离线回环用真实 C GEM3 服务及模拟 PL，标定、QEP、Z 和故障读数由夹具构造。PWM 回读使用既有夹具配置，界面上的 50 µs 是夹具提供的周期。R03 的名义 100 µs 和上下死区另以定向测试验证换算。

| 场景 | V2.1 | V2.2 分支审查版 |
| --- | --- | --- |
| REAL 未标定、缓冲关闭与控制器故障判定 | [底层诊断](../issue67/diagnostics.png) | [驱动状态和故障 · 125%](real-before-calibration-125.png) · [ADC 和编码器 · 125%](real-before-calibration-feedback-125.png) |
| REAL 标定后、缓冲启用，保持功率输出禁止 | [反馈标定](../issue67/r1-real-calibration.png) | [驱动状态和故障 · 125%](real-after-calibration-125.png) · [ADC 和编码器 · 100%](real-after-calibration-feedback-100.png) |
| 计数增量、PWM 与无效计算电压 | [底层诊断](../issue67/diagnostics.png) | [计数和 PWM · 125%](real-counters-and-pwm-125.png) |
| 原始 80 字与命令响应 | [底层诊断](../issue67/diagnostics.png) | [高级诊断 · 125%](real-advanced-125.png) |

R1 修订在本机 `.runtime/studio/issue71/pr-r1-125-png/` 保留 `real-output-anomaly.png` 与 `real-counters-and-pwm.png`。Git 传输不可用时通过 GitHub 连接器提交源码和既有对照图，新截图保留本地。异常截图在本机夹具数据中模拟 F_Reset_n 低和 120 秒快照年龄。页首保留上次读回及停止实验提示，STOP 按钮仍可用。

## 回归命令

从 V2.2 checkout 根目录执行。若同一 checkout 含现成的 R03 和 SELFTEST R02，则可省略 `--candidate-root`。该参数仅用于读取已有候选并验证 XSDB 辅助脚本，测试输出仍落在指定新目录。

```powershell
$StudioPython = 'D:/Project/AXU5EV/.runtime/studio/venv/Scripts/python.exe'
$StudioGcc = 'C:/ProgramData/MATLAB/SupportPackages/R2026b/3P.instrset/mingw_w64.instrset/bin/gcc.exe'
$env:QT_QPA_PLATFORM = 'windows'
$env:QT_SCALE_FACTOR = '1.0'
& $StudioPython tests/test_motor_control_studio.py --candidate-root D:/Project/AXU5EV --output .runtime/studio/issue71/windows100 --screenshots .runtime/studio/issue71/png100 -v
$env:QT_SCALE_FACTOR = '1.25'
& $StudioPython tests/test_motor_control_studio.py --candidate-root D:/Project/AXU5EV --output .runtime/studio/issue71/windows125 --screenshots .runtime/studio/issue71/png125 -v
& $StudioPython tests/test_motor_control_ethernet.py --cc $StudioGcc --output .runtime/studio/issue71/network -v
```

## 验证范围

| 检查 | 结果 | 本地日志 |
| --- | --- | --- |
| Windows Qt 100% Studio | 15/15 PASS | `.runtime/studio/issue71/pr-r1-100.log` |
| Windows Qt 125% Studio | 15/15 PASS | `.runtime/studio/issue71/pr-r1-125.log` |
| GEM3 C 主机回环 | 4/4 PASS | `.runtime/studio/issue71/pr-r1-network.log` |

- Windows Studio 保留 V2.1 的既有运行、Trace/趋势、全局监视、游标统计、PNG、增益和准备流程。新增 REAL 诊断回环覆盖 0x08/0x18 输出位、0x03 故障、标定前后、负累计计数、未见与已见 Z、非法增量、有效零和无效速度、过期、诊断读数不可用、重启、断线、复制与 STOP。
- 定向解码夹具覆盖未知 STOP 枚举、异常输出组合、独立请求及输出、跨来源身份不一致、100 MHz 整周期/死区、有效与越界比较读回。
- R1 修订验证名义 Q24 整数的真实 C 暂存回执、三路异常功率位和低有效复位的 UI 提示、旧读数标识、缺失扩展和无诊断、独立 PWM 总许可与部分/全部许可，以及同帧和失配的 FOC 参考编号。
- GEM3 回环复用真实 C 业务服务和模拟 PL。现场引脚、REAL IO、功率运动、JTAG、Vivado/Vitis 构建、ARM 执行、吞吐与 SDF 均为 `NOT_RUN`。
