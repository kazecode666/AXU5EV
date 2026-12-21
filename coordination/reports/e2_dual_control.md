# PR #103 · E2 单轴 MBDL4 双核离线交付

[kazecode666/AXU5EV #103](https://github.com/kazecode666/AXU5EV/pull/103) · `codex/e2-dual-control` · [任务书](../tasks/e2_dual_control.md) · [E1](a53_e1.md) · [ro8 基线](a53_ro.md)

**交付停在 Draft Review。** 本机 Vitis 2026.1 生成配套 ELF，主机执行 C/TCP 和 Qt 离屏回归。仅供后续另行安排的无功率联调。控制器保留实际输出接口，`external_outputs=true` 表示构建能力。当前参数 `trip_ready=false`，R5 仍拒绝准备驱动。不得通过改 UI 或移植夹具阈值解除禁止。

## 对应提交

| 内容 | 完整 SHA |
| --- | --- |
| 已合入 #99、#102 的 main | `bbd5b48f5a19b0f77e714078758799e5338c3271` |
| 任务书 | `7561ce31b15550dbc2c105dc0388b8fefe21c87e` |
| 双核控制、STOP 和记录 | `aafdc634f405423b6bd572b294f3960ac5211a2f` |
| 客户端、Studio 与操作确认 | `d3284cd14eb1ad003b48ec11fa33f980caef8be0` |
| 构建和产物检查 | `bd1367d1229470ededf524d60679b2c8fd09ba2a` |
| 主机联调 | `a795f74608168e53205a0596a3856c23ed9fa92b` |

原目录 `D:/Project/AXU5EV` 的 `codex/sim-layout-local` 有 3 个修改中的 SLX 和未跟踪实验记录。获准使用同仓库工作树 `D:/Project/AXU5EV-e2`，保留原工作树与旧工作区。未改 PL、模型、生成算法、PI、限位、参数、启动介质或两套原 ELF。以下相对路径均以 E2 工作树为准。

## 控制和故障边界

- A53_0 独占 GEM3、JL2121、lwIP 和行协议。沿用 [TCP 分发](../../firmware/r5/motor_control/ethernet/motor_control_ethernet.c) 和 [命令解析](../../firmware/r5/motor_control/ax04b/ax05a_parse.h)。[A53 转发](../../firmware/a53_ro/e2_proxy.inc) 将数值参数交给 [R5 前台](../../firmware/a53_ro/e2_service.inc)，调用原 `motor_control_submit → ax05a_submit` 和标定、记录 API。10 kHz IRQ 不等待网络、共享区或回执。
- [ABI](../../firmware/a53_ro/link_ro.h) 为 `0x45320001`，共享 DDR 半开区间 `[0x20000000,0x20200000)`，两侧不可缓存，单写者、64 字节对齐、奇偶序号和 `dmb sy`。两侧静态断言约束 Request 128、Snapshot 1736、Mailbox 1984 字节。A53 和 R5 启动代号分别为 `net_boot`、`boot`。E1 的 ABI 与只读身份保持独立。
- 单连接串行请求。PC 的 `id`、核间 `ipc_request_id`、R5 分配的 `firmware_request_id`、给定 `accepted_revision` 分开。普通请求拒绝重复或倒序，A53 重启不会重置 R5 的请求计数。两核互认、IRQ 和采样推进后才开放普通调用。R5 对距来源快照已达 500 帧的普通调用不执行。A53 等普通调用最多 10 ms，未确认时以停机覆盖请求、撤销握手，不重发原动作。350 ms 是收到请求时的推进检查窗口。
- STOP 绕过普通许可。Studio 先处理断开和 STOP，丢弃旧排队操作，每次只下载一段。A53 优先处理 RX 队列内已完整到达的 STOP，取消它之前未执行的行，上一份 TX 正在发送时也可先请求停机。无法抢占已执行的动作、尚未收全的 STOP 或在途网络数据。R5 返回真实 STOP 决定，A53 核对启动代号、请求号、STOP 确认号、未 armed 和 `drive_status & 31 == 0`。**50 ms 仅为显式 STOP 的核间回执预算**。无回执按可能仍有输出处理。
- Studio 按操作票据与 `receipt_tick` 等待后续 status 未 armed、无 stop_pending、输出低五位清零，且新 sample 正向至少 10000 tick，QEP 缓冲请求和标定忙均撤销。确认仅指控制器反馈，不能证明机械静止、接触器或引脚状态。
- 只有本连接成功取得 `ARM_MBDL4` 后的显式 `drive-heartbeat` 能续期。R5 按控制中断处理的反馈帧倒计数，25000 帧在连续 10 kHz 下约 2.5 s。普通轮询、Trace、A53 存活均不续期。TCP 异常回调和换连接请求停机，静默断网依赖 R5 到期撤权。断开或核重启后 Studio 清除操作、状态与下载，必须重握手、重新确认并人工 Start。未测拔线检测和物理停机上限。

| 功能 | E2 行为 |
| --- | --- |
| 身份和读取 | `version/status/sample/diagnostics`，保留计数、采样有效位、原码、时间戳、位置速度、诊断和 PC 趋势。Studio 识别旧单核、`mbdl4-ro-1` 只读和 `mbdl4-e2-1` 控制。 |
| 无功率反馈 | `an706-config` 按原名义增益、极性及掩码校验，`an706-zero/abort/clear`、`qep-feedback enable` 和行程零点 REFERENCE 沿用原条件。回执和实际生效分开确认。 |
| 单轴命令 | SELECT、CONFIRM、SETPOINT、CLEAR、ARM_MBDL4、RELAY、ENABLE、ALIGN_START、START、PAUSE、STOP 均由 R5 判定。暂停按原条件保留反馈，STOP 撤销许可。对齐、速度、位置保留电流内环。旧 ARM、独立 CURRENT、手动相位微调和 DRIVER_RESET 仍受原限制。PI_RESET、ALIGN_RESET 各用原票据，CLEAR 不替代复位。 |
| 控制器记录 | `trace-start/status/stop/read`。R5 前台间隔至少 20 IRQ 帧调用采集，最多 256 条。冻结后按 capture_id 和 index 每次返回一条，armed 时拒绝下载。PC 趋势独立。 |

## 离线验证

最终测试提交 `a795f74608168e53205a0596a3856c23ed9fa92b` 的完整回归均通过，无跳过。

| 套件 | 结果 | 本机日志 |
| --- | --- | --- |
| C/TCP | 21/21，320.571 s | `.runtime/ethernet2.log` |
| Studio Qt 离屏 | 31/31，228.295 s | `.runtime/studio2.log` |

[主机夹具](../../tests/e2_fixture.c) 在同一线程调度实际读端和发布端，调用原 R5 IRQ、控制决策和生成 C。BSP、PL、时钟及调度由主机模拟。真实 TCP 仅在 127.0.0.1。另用默认参数主机 DLL 运行 CLI 的 version、status 和 STOP。一次 STOP 回显 PC #1、核间 #3、R5 #1、decision=0、receipt_tick=310000、armed=false、drive_status=0，stop_pending 仍为真，符合需要后续反馈确认的语义。没有验证跨核并发时序、真实 MMIO、缓存属性的现场效果或带载期限。

- [C/TCP](../../tests/test_motor_control_ethernet.py) 用 formal 保留默认保护拒绝，用已有 formal_test 离线参数走完准备、继电器、使能、42000 帧对齐、暂停、速度及位置、给定和 STOP。核对显式心跳刷新到 25000，推进 15000 后普通读取仍剩 10000，再推进 10000 后撤权。验证已获许可时断开、A53 单独重启、旧号拒绝、R5 不响应 STOP、队列取消、部分行边界和重新连接无自动启动。测试参数只进主机 DLL。
- [Studio](../../tests/test_motor_control_studio.py) 通过真实 worker、TCP 和 C 服务回显选择、确认、旧 ARM 拒绝、操作票据、STOP 后续反馈、记录冻结下载、R5 重启失效和重新握手。默认保护拒绝由 C 回环单独检查，界面保持准备按钮禁用。分段下载样例 `.runtime/e2net2/e2.ndjson` 含 4 条，间隔 20 帧时 `missed=57` 是原 API 统计的 3×19 个未记录帧，非网络丢包。
- 调试过程保留在本地。pair1 遇到旧 trace 宏同名，改用 capture。t1 遇到测试函数 request 同名，仅夹具改名。t3 首次 STOP 测试的两行共 54 字节，夹具单次 recv 53 字节。现分别断言完整排队 STOP 优先和分片到齐后才执行。pair2 为中间构建，最终只使用 pair3。

## 构建、产物与复跑

Vitis 2026.1 build 6511674，沿用 `D:/Project/AXU5EV/.runtime/a99/vitis/dual/export/dual` 的 standalone rt/net、同一 XSA 和 A53 FSBL。未重新综合或生成平台。[构建](../../scripts/a53_ro.py) 检查 ERT 1.174、默认保护与原参数头，[产物检查](../../scripts/check_a53_ro.py) 用 readelf、nm、objdump 和 map 核对两份 ELF、网络/控制归属、共享头、FSBL、硬件文件与启动设置。`.runtime/pair3.log` 两个 Build Finished successfully，检查 PASS。

本地配套工作区 **`D:/Project/AXU5EV-e2/.runtime/e2/pair3`**。ELF 和同名 .map 各在下表目录。构建生成独立 `network/_ide/launch.json`，名称 `MBDL4_E2_Manual`。工程、日志与二进制均留本机。逐字节核对 Vitis 导入文件，network 16 份、control 26 份均与对应源码一致。

| 文件 | 入口与 LOAD 半开区间 | SHA256 |
| --- | --- | --- |
| `network/build/network.elf` | AArch64 `0x10000000`，`[0x10000000,0x100339c0)`、`[0x10200000,0x10851380)` | `f29621a7c5c89d01d76976f52af641b645d5cb6c555f65b09cf721664afb75d5` |
| `control/build/control.elf` | ARM `0x3c`，`[0,0x7d8)`、`[0x100000,0x186a20)` | `acd9d109b24f6520aad2c1d69dbaa8681df8dadfce313569357dfd0e2c7a2e67` |

网络描述符区 `[0x10600000,0x10800000)`。R5 IRQ 栈 16 KiB，PL INTID 121。A53 保留网络栈与 PHY，R5 无 GEM/lwIP/TCP 符号。两份映像均不覆盖共享区。匹配文件在原根目录 `.runtime/MotorProtection/Drive/MBDL4_CONTROL/hardware/ax04b_an706.{xsa,bit,ltx}`。XSA SHA256 `5050ced35870b5d85a286f400b26c97a50327b39b3cc7cac6695bc8726f7bc58`，bit、LTX、FSBL 与 [ro8 表](a53_ro.md) 逐项核对。Studio 指纹 `7b364626acfac27e0b2da219eed2be9bacfda3f9bd00293bda2c433b36528847`。

以下 PowerShell 为本次实际命令。只复核现有产物时设置 E2_BASE 后单独执行检查命令。重建或重跑时将 pair3、ethernet2、studio2 及日志名同步换成未使用的名称。先在独立终端构建，再在另一个终端运行主机测试，避免 MinGW 干扰交叉编译。

~~~powershell
Set-Location D:/Project/AXU5EV-e2
$env:E2_BASE='D:/Project/AXU5EV'
$env:E2_RUN='pair3'
& E:/AMDDesignTools/2026.1/Vitis/bin/vitis.bat -s scripts/a53_ro.py *> .runtime/pair3.log
python scripts/check_a53_ro.py --e2 pair3
~~~

~~~powershell
Set-Location D:/Project/AXU5EV-e2
$gcc='C:/ProgramData/MATLAB/SupportPackages/R2026b/3P.instrset/mingw_w64.instrset/bin/gcc.exe'
$env:PATH="$(Split-Path $gcc);$env:PATH"
$env:MC_TEST_ROOT='D:/Project/AXU5EV/.runtime/t06_96/run3'
$env:QT_SCALE_FACTOR='0.75'
$env:PYTHONUTF8='1'
$py='D:/Project/AXU5EV/.runtime/studio/venv/Scripts/python.exe'
& $py tests/test_motor_control_ethernet.py --cc $gcc --output .runtime/ethernet2 -v *> .runtime/ethernet2.log
& $py tests/test_motor_control_studio.py --cc $gcc --output .runtime/studio2 -v --candidate-root D:/Project/AXU5EV *> .runtime/studio2.log
~~~

## 后续首次无功率联调和回退

**以下均为 NOT_RUN，须由操作者另行安排。** 本次未连接板卡、未 JTAG 复位/下载、未上电或驱动。真实反馈、链路、双核启动和重启、IRQ 时延、STOP 实际输出、闭环、功率运动和回退实操都待现场验证。

1. 保持功率级和动力隔离，确认独立停机条件，先接好可协商链路。核对上面的配套文件。打开 pair3 工作区，仅选 `MBDL4_E2_Manual`。沿用 `programDevice=false`，该项不会自动编程 PL，依原流程单独核对并使用匹配 bit。LTX 只配套调试，禁止混用旧 PL。
2. 使用同一次系统初始化，RPU split，A53 FSBL 跑到 XFsbl_Exit，不重复 PS 初始化。同一启动项装入 R5F_0 control 和 A53_0 network，均停入口。Debug 先选 R5F_0，Continue，若命中该核 main 入口断点，核实原因后再次 Continue 至 Running。随后对 A53_0 执行相同步骤。异常断点、反复命中或身份不符时停止检查，不运行第二套启动。
3. 在 `D:/Project/AXU5EV-e2` 执行 `& D:/Project/AXU5EV/.runtime/studio/venv/Scripts/python.exe -m scripts.motor_control_studio`，连接 `192.168.50.10:5002`。核对 E2 双核控制、构建号、App `0x4158520d`、PL `0x41584205`、profile 3、参数匹配、帧推进和输出禁止。仅看应用 ID 无法区分三种工程。
4. 检查原码、有效位和诊断。按现场已核实配置检查 AN706 提交与活动版本、偏置和零流标定结果，核对 QEP 资格和位置速度。行程零点只有实际机械零点和余量核实后才能确认。选择并确认模式，核对请求与版本、默认保护提示和准备按钮禁用。禁止继电器、使能、对齐和运动。
5. 核对 STOP 回执与后续反馈、PC 趋势、冻结及分段下载、重连后未授权和无自动启动。正常联调时同一对 boot 下取 D0、D1，记录网络负载、R5 时间、IRQ/ACK 和 overrun 区间增量。跨启动重新取基线，不追查 E1 启动累计。
6. 状态不符或超时先独立确认停机、保持隔离、断开 Studio 并退出双核会话。回退只选一整套。原根目录 `D:/Project/AXU5EV/.runtime/a99/ro8` 使用 `MBDL4_A53_RO_Manual` 双核只读，或 `D:/Project/AXU5EV/.runtime/MotorProtection/Drive/MBDL4_CONTROL/vitis` 使用 `MBDL4_CONTROL_Manual` 单核原硬件、FSBL 与 R5 ELF。单核回退不运行 A53 网络程序。两套回退 ELF 散列已与 ro8 报告复核。
