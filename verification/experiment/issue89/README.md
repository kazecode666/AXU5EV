# Issue #89 · AN706 联合反馈和 PWM 验证

D 盘工作区以 PR #88 合并提交 `cbcea532c3ac1cab01beaf3820be190a1202f987` 开发。F1～F5 的 R02_NOMINAL 与 Q1～Q8 的 R01 是各自候选的无功率证据。Q1～Q8 的七份诊断齐全，Q6 结束与 Q8 STOP 前共用一份。

## T9.1 · 联合候选

R03_UNIFIED（应用 `0x41585207`，复用 AN706 profile 3）在同一 ELF 提供三相名义换算、原 1024 点零偏和 R01 QEP 请求。CH4/5 换算关闭，保留原码，FOC Vdc 资格维持无效。名义增益幅值为 Q24 58182，三个默认正值。显式输入负增益时，生成换算模块先扣 Q16 零偏再乘带符号系数，CH1/2/3 和 U/V/W 的顺序沿用。物理极性、实际 CH4/5 增益与 Vdc 仍需各自实测。

机械方向默认正。AN706 观察器的 `ENCODER_REVERSE` 是综合期参数，驱动原生成编码器角方向输入和 IRQ 反馈资格字 bit 9。R5 在生成模型入口用该位选择相对计数 `raw-origin` 或 `origin-raw`，保留原码和 Z 计数。模型位置、速度、行程与对齐使用同一个定向坐标，电角度走原零点、模运算及控制偏置。R03 实际沿用 R01 默认正向位流。反向仅做行为仿真，后续如需实物调整，须审查逆向 PL 配套并另行构建。该修改未增加时序级或改变故障/停止路径。

R5 已在 Vitis 2026.1 编译与链接。工作区为 `.runtime/an706_control/R03_UNIFIED/vitis`，启动项 `Motor_Control_GEM3_AN706_NoPower_R03_UNIFIED`。bit/LTX/XSA 与 R01 逐字节一致，复用原 R01 BSP/FSBL/PS 初始化。R01/R02 的离线检查分别使用各自冻结源码 Git 基线与原清单比对。R03 配套验证见 [SHA-256 清单](unified_candidate.json) 和 [实机操作与接口准备](../../../firmware/r5/motor_control/FIRST_BOARD_AN706_UNIFIED_ZH.md)。

## T9.2 · 载波、死区和可观察性

原 [F28388D 初始化](../../../references/legacy/mil/PMSLM_Init_Params_MBDL4.m)以 100 MHz TBCLK、Up–Down TBPRD=5000、死区 100 拍为目标。[Simulink 参数](../../../simulation/closed_loop/parameters/init_AXU5EV.m)使用 100 µs PWM 和 1 µs 死区。[生产 PWM 时基](../../../hardware/axu5ev/motor_control/rtl/pwm/pwm_timebase.sv)周期为 10000 个 100 MHz 拍，峰值 5000，高/低死区均 100 拍。三者的目标一致，与 R01 诊断字段 `period=10000`、`deadtime=0x00640064` 对应。

生产 RTL 的逐拍用例覆盖三个完整周期、比较端点 0/1/4999/5000、中间占空比、中心对齐、谷值原子三相更新、互补不重叠、短脉冲被死区抑制，以及权限撤销、快速禁止和复位。两向最小数字死区均为 100 个 10 ns 拍，即 **1.000 µs**。原完整链在 50 MHz 控制槽和 100 MHz PWM 的相关时钟仿真中检查 P0 后 50 µs 的实际 P2500 谷值采用，并覆盖定相 CONVST/IRQ、故障和 STOP 撤销。正反方向链均检查原 QEP/Z 数据与控制角。完整 30000 行 PWM 采样和链路 timing.csv 保存在本机 `.runtime/issue89`。精简输出见 [执行证据](offline_execution.txt)。

现有 realtime ILA 是 8192 × 100 MHz，覆盖 81.92 µs。保留布线候选不动时，可触发并分窗观察相位，单次窗口覆盖不了整周期。下一次需要数字跨周期观测时，优先评审在 100 MHz 域为内部 U/V/W 互补边沿锁存自由运行 tick，配对相邻同向边沿测周期、相反输出边沿测死区，保存通道、方向和溢出标志。若直接将 198 位探针加深到 16384，额外约 1.62 Mbit（理论至少约 44 个 36 Kib RAM 块，实际受端口宽度和布局约束），还需重新检查 probe 路由和时序。时间戳方案亦需单独进行资源、CDC 与时序评审。外部回环未核对备用引脚、电平和隔离，本轮没有接线方案。内部数字证据不签核驱动器传播延迟、栅极电平或功率死区。

## T9.3/T9.4 · 无母线联调与原软件限位

采用独立 RELCON 单项最小方案，现场执行和具备输出能力的映像需单独 Review。驱动端状态证据、低有效故障门控、STOP/复位/失联撤销及隔离条件见 [现场指南](../../../firmware/r5/motor_control/FIRST_BOARD_AN706_UNIFIED_ZH.md#t93--mbdl4-无母线接口联调)。未探测物理引脚或运行任何有输出的测试。

生成 R5 的实际位置软边界为 ±110 mm，只限制向外的最终速度命令；硬边界为有效实际位置 ±120 mm（含边界）并锁存。显式清故障须回到范围内、反馈健康且 PWM 请求关闭。上述阈值与 GEM3 审查位置给定的 ±110 mm 是独立路径。没有物理限位输入，原状态机和配置保持。主机用实际生成 C 和现有适配器覆盖正负两侧的向外/向内、硬边界、边界上拒绝清除、回界内保持锁存及停机下显式恢复。方向反相的位置/速度验证与此使用同一生成模型入口。实机临时边界需评审安全位置和恢复策略，不靠近机械端点。

## T9.5 · Studio

全局底栏电角度读取 `encoder_angle_rad`，同时核对编码器角、QEP 请求和反馈资格。断线、过期、STOP 和无效时显示「—」。编码器角标签明确未对齐，控制用角在诊断合同中保持独立。Windows Studio 原生回环覆盖 R01、R02、R03、无效、回卷和 STOP。

## 复跑

在仓库根目录使用全新输出路径。Windows native GCC 为 MATLAB MinGW 支持包，Studio 使用本机已有 venv。

~~~powershell
$out = 'D:/Project/AXU5EV/.runtime/issue89'
& scripts/motor_control_run_rtl.ps1 -Suite pwm-carrier -RunDir "$out/pwm_carrier"
& scripts/motor_control_run_rtl.ps1 -Suite an706-chain -RunDir "$out/unified_forward"
& scripts/motor_control_run_rtl.ps1 -Suite an706-reverse -RunDir "$out/unified_reverse"
python verification/experiment/an706_board_feedback/20261208/followup/recompute.py --rtl-run-dir "$out/signed_gain"
$gcc = 'C:/ProgramData/MATLAB/SupportPackages/R2026b/3P.instrset/mingw_w64.instrset/bin/gcc.exe'
python tests/test_motor_control_ethernet.py --cc $gcc --output "$out/host_final" -v
$env:QT_QPA_PLATFORM = 'windows'
& .runtime/studio/venv/Scripts/python.exe tests/test_motor_control_studio.py --output "$out/qt_final" --candidate-root D:/Project/AXU5EV -v
python -E scripts/check_an706_nominal.py --unified --control .runtime/an706_control/R03_UNIFIED --output "$out/check_R03"
~~~

R03 联合反馈实板、真实电流/位置极性、电磁相位对齐、运行时 IRQ→COMMIT、RELCON 等驱动器响应、物理限位行程和功率闭环为 `NOT_RUN`。本轮未重新综合或布线，没有新 PL 位流。
