# PR #99 · A53 裸机只读候选 mbdl4-ro-1

kazecode666/AXU5EV · codex/a53-gem3-standalone · 实施提交 1ff30b1835dac75652a60ca3a9f3e1cb03bc07a5。仅离线评审。未改控制算法、PL、生成源或门禁。trip_ready=false，禁止输出。

[双核 E1 记录与 STOP 回执判读](a53_e1.md) 单独记录后续验证。本页 NOT_RUN 对应原 ro8 离线交付时点。

## 固定基线

配置 build_config.mbdl4.json 的默认 MotorControl/Drive 副本实为 0x4158520c，Issue #93 R2 文档为 0x4158520b / 0x41584203。两者均不得作为本次回退包。使用本机 .runtime/MotorProtection/Drive/MBDL4_CONTROL 的 hardware/ax04b_an706.* 和 vitis/ax04b_realtime。原 ELF 的 .rodata 0x125fe0 读出 0x4158520d，profile 3，IRQ 121，配套头文件 PL 0x41584205。原启动为 MBDL4_CONTROL_Manual。XSA 与平台导出一致，bit 与 IDE 副本和新平台 SDT 一致，LTX 与原 impl_1/design_1_wrapper.ltx 一致。原 motor_params.h 与当前生成头逐字节相同，复用原构建脚本核验 ERT 1.174 和参数指纹 7b364626acfac27e0b2da219eed2be9bacfda3f9bd00293bda2c433b36528847。PL 实际读回待上板。

| 文件 | SHA256 |
|---|---|
| XSA | 5050ced35870b5d85a286f400b26c97a50327b39b3cc7cac6695bc8726f7bc58 |
| bit | 635b8718f98fda04d255ecf28a4e98b8b5a2a08c87fb699932c1bb6ddeed569a |
| LTX | e2728aee33dd5be23f3b9c306cb2cd8b7bfb4a4ea3d748b6e48c9855a9e5a051 |
| 原 R5 | a4a343be0e3fa27b32581324dbd795745db6d4da9e13c7b416d65c521441662e |
| 新 FSBL | d691478b5852c6ff559ff7e6dc65ef267e6ad997d3f11dc1f13e1be60d15d64b |
| network.elf | 7e030a1d311069dd0720ab86a922f021469f66b612a854b696a973122f1b5abf |
| control.elf | e40345e911be91112ccdf3b1ea612b183b9ccccc5e3954dcbcaf5784171b6dc3 |

## 运行边界与核验

- 独立短路径 .runtime/a99/。Vitis 2026.1 build 6511674，vitis/dual/export/.buildstatus 为 export=SUCCESS。同 XSA 的 net 与 rt 均为 standalone。A53 GIC 0xf9010000、GEM3 0xff0e0000、SPI INTID 95，复用 JL2121 和延迟处理中断的 lwIP Raw 适配，TCP_WND 8192，收发描述符各 16。sys_now 读取 CNTPCT/CNTFRQ，不占 TTC。R5 GIC 0xf9000000、PL INTID 121，保留 10 kHz IRQ 和原保护。控制前台每隔至少 10 帧发布一次，STOP 另行处理。没有网络、JSON 或 UART 命令循环。BSP 仍链接 inbyte，main 反汇编确认未调用。
- A53 ELF64 AArch64 入口 0x10000000，LOAD 半开区间 [0x10000000,0x100319c0)、[0x10200000,0x10851380)。emac_bd_space [0x10600000,0x10800000) 由驱动设为不可缓存，非一致性 DMA 的载荷由驱动 flush/invalidate。堆从 0x10800380 起。R5 ELF32 ARM 入口 0x3c，ATCM [0,0x7d8)、DDR [0x100000,0x18b300)，堆从 0x135f00 起。两核主栈 64 KiB、堆 256 KiB，R5 IRQ 栈 16 KiB。两份同名 .map 与 ELF 在各自 build 下。nm 核对网络、PHY、IRQ、模型和发布函数归属。
- 共享 DDR [0x20000000,0x20200000) 独立于两核链接区。A53 MMU、R5 MPU 均设共享不可缓存，64 字节对齐，双方 dmb sy。ABI 0x524f0001，布局由双侧静态断言约束。A53 独写请求，R5 独写快照，每区用奇偶序号检查撕裂。双方启动代号递增并互认，STOP 只认同一对代号和请求号的确认，50 ms 内未确认或输出状态不符不报成功。已捕获的 TCP 断开事件请求停机，静默拔线无检测时限保证。无任何命令可使能，轮询不续 drive-heartbeat。350 ms 未见帧和采样推进则重新握手。状态、采样、诊断分别读取，整份发布不撕裂，不保证各次 PL 读取同一拍。
- 平台日志 .runtime/a99_1.log 保留厂商告警，包括默认分频字段、弃用头、宏重复、拓扑表 NULL 哨兵和未用 PHY 函数。SDT 在未启用 XCLOCKING 时沿用设计时钟，实际协商速率和链路待测。初次平台导出后应用短名被拒，重试遇工作区锁，改用独立应用工作区。首轮应用的枚举宽度警告通过固定共享模式字段消除。最终 .runtime/a99_8.log 两个 Build Finished successfully。

## PR #99 离线复审 · STOP 与断链

复审基线 f00e148a66ab0dab0a7c0b671a027bd72371ec01，主机测试提交 63ee158543b80ff8d2d0f122021892f2b8bbca5e。本次只改测试和说明，目标程序未变。再次运行 `python scripts/check_a53_ro.py ro8` 通过，两份 ELF 散列与上表相同，未重新构建。

### STOP 成功与拒绝

[测试夹具](../../tests/a53_ro_fixture.c) 将请求行送入 `motor_control_reply`，正式 [A53 读端](../../firmware/a53_ro/reader.inc) 发布 STOP。主机时钟在等待期间调度正式 [R5 前台](../../firmware/a53_ro/publish.c)，它读取请求、调用停机接口、写确认号并发布快照。下一次读取 IRQ 帧时交回 A53。时钟、调度、BSP 头、停机接口与硬件读数均为主机替身，未引入固件。此项检验协议和邮箱，未模拟双核并发时序或真实 PL 撤销过程。

- 协议 ID 19，A53 代号 31、R5 代号 12、STOP 请求号 42，返回 decision=0、firmware_request_id=42、receipt_tick=123456、armed=false、drive_status=0。
- ID 10 无回执，20 旧请求号 41，21 旧 A53 代号，22 旧 R5 代号，23 仍 armed，24 驱动位 0x08 未撤销，25 新请求 43 只见上一份真实回执 42。七项均返回 STOP_UNCONFIRMED。测试未手填 ack。

### 哪些事件会请求 R5 停机

核对本机 `.runtime/a99/ro8/network` 的实际导入源与 network.elf，及 `.runtime/a99/vitis/dual` 下的 `export/dual/sw/net/include/lwipopts.h` 和 `psu_cortexa53_0/net/bsp/libsrc/lwip220/src/lwip-2.2.0`。以下为静态路径分析，现场行为均为 NOT_RUN。

| 事件 | 请求路径与边界 |
|---|---|
| 显式 STOP、Studio 正常断开 | 已完成只读握手时，Studio 断开先发 STOP。A53 的 ro_stop 写新请求号，轮询同一对启动代号、匹配 ack、未 armed 且 drive_status 低 5 位为零。**50 ms 仅为显式 STOP 的本地回执等待预算**，不含网络排队、拔线识别或机械停机。未确认按可能仍有输出处理。 |
| 收到 FIN | 已注册回调的连接在 tcp_in.c 的 TCP_EVENT_CLOSED 后进入 eth_platform.c 的 received，空 pbuf 走 tcp_abort，tcp.c 的 tcp_abandon 通过 TCP_EVENT_ERR 通知 disconnected。 |
| 收到有效 RST、连接被替换或 TCP 异常终止 | tcp_in.c 以 ERR_RST 通知错误回调，替换旧连接会 tcp_abort，重传耗尽也可触发 ERR_ABRT。与 FIN 一样，disconnected 调用 A53 的 mbdl4_disconnected 撤销握手、写 STOP，不等确认。正常断开可能再产生一次 STOP。R5 前台仅处理指向本次启动的请求，调用 R5 的 mbdl4_disconnected → disarm。没有从远端关闭到本地回调或物理停机的实测时限。 |
| 静默拔线 | 不保证收到 FIN/RST。NO_SYS=1、NO_SYS_NO_TIMERS=0，前台运行 xemacif_input 与 sys_check_timeouts。TCP_MAXRTX=12 是重传次数，空闲连接可能没有待确认报文。LWIP_TCP_KEEPALIVE=0，应用也未设置 SOF_KEEPALIVE。没有证明此时必然触发 STOP，**无可证明的检测上限**。 |

Xilinx 端口 netif/xadapter.c 只在 OS_IS_FREERTOS 分支建立检测线程。AArch64 nm 显示 eth_link_detect 和 emacps_link_status 已链接，但没有 link_detect_thread。objdump -d 可见 eth_link_detect 内部跳转到 emacps_link_status，未见调用 eth_link_detect 的直接分支。应用只在启动时设置 link up，未注册链路下降停机回调。350 ms 是请求时检查 R5 数据推进的阈值。R5 的 25000 帧主机超时仅在 safety.armed 时计数，本候选不允许 ARM。两者均不能用作拔线检测。

最小改进建议（未实施）为在 A53 前台用单调时钟定期检查 JL2121 链路，处理锁存状态和 MDIO 错误，连续失链时一次性撤销会话并沿用 STOP 请求路径。若需覆盖交换机另一侧断线，再加独立客户端空闲超时，禁止代替 drive-heartbeat。需实测轮询调度、MDIO 最坏耗时和 R5 回执后才能给出时限。

### 晚插网线 · 仅供另行授权后的无功率联调

1. 保持功率级隔离，确认独立停机，先接通可协商全双工的对端。JL2121 适配在 xemacpsif_physpeed.c 对地址 1 的状态寄存器 1 连读两次，等待 0x24 两位均置位。最多 300 轮，每次失败等待 100 ms，约 30 s 加访问开销。轮询结束前插线并完成协商仍可能成功。
2. 观察启动串口。协商超时对应 ETH01 PHY_FAIL code=4、GEM3 INIT_FAIL phy=4，其他错误需另查 PHY ID、MDIO 或双工。NetInterfaceStart 失败会短路 NetListen，network.c 的 main 返回 2，不进入轮询，也不自动重试。**失败后仅补插网线或点 Studio 重连不会重新启动监听**。未见 TCP_READY 本身不足以判定拔线。
3. 已确认启动失败时，先断开 Studio，核对线缆、对端和原配套工程。若同一调试会话中 R5、PL 和 PS 初始化仍有效且能单独控制 A53_0，仅在 A53_0 上重新装入并从入口运行原配套 network/build/network.elf，勿从失败返回点继续，勿重跑 FSBL、复位系统或启动第二个网络服务。若无法隔离单核操作或仍失败，停止尝试，按下方整套手动流程重新初始化或回退。
4. 见 GEM3 TCP_READY 192.168.50.10:5002 后重新连接，确认新握手、只读身份和帧推进。若已监听后才掉线，不能套用启动超时结论。晚插、单核恢复、FIN/RST、静默拔线、真实 STOP 和停机时延均为 NOT_RUN。

## 主机回归与复跑

从 D:/Project/AXU5EV 执行。首轮未指定配套导出，两项跳过，默认 Qt 离屏宽度触发科学计数法显示断言失败。MotorProtection/formal_test 缺 offline-only 标签，不符合当前保护来源检查。最终使用同指纹且含正确标签的 t06_96/run3，QT_SCALE_FACTOR=0.75。ethernet4.log 18/18，studio4.log 29/29，无跳过。覆盖旧服务、读写限制、错参和错 PL、两种启动顺序、撕裂、超时、重启、断开、STOP 未确认及窗口权限。模拟保护值只进主机测试。

本轮复跑日志位于 .runtime/a99/，ethernet5.log 18/18（54.830 s），studio5.log 29/29（57.844 s），无跳过。首次夹具链接存在两核同名符号冲突（ethernet5a.log），仅在测试翻译单元内区分名称后专项通过（ethernet5b.log），再运行完整套件。

~~~powershell
$gcc='C:/ProgramData/MATLAB/SupportPackages/R2026b/3P.instrset/mingw_w64.instrset/bin/gcc.exe'
$env:PATH="$(Split-Path $gcc);$env:PATH"
$env:MC_TEST_ROOT=(Resolve-Path .runtime/t06_96/run3).Path
$env:QT_SCALE_FACTOR='0.75'
$env:PYTHONUTF8='1'
$py='.runtime/studio/venv/Scripts/python.exe'
& $py tests/test_motor_control_ethernet.py --cc $gcc --output .runtime/a99/ethernet5 -v *> .runtime/a99/ethernet5.log
& $py tests/test_motor_control_studio.py --cc $gcc --output .runtime/a99/studio5 -v *> .runtime/a99/studio5.log
~~~

构建在另一个 PowerShell 中执行。已有导出直接建两应用，首次无平台时先运行一次生成平台。复跑时将 ro8 和上述测试目录末尾数字改为未用编号，保留旧日志和工作区。

~~~powershell
$env:RO_RUN='ro8'
& E:/AMDDesignTools/2026.1/Vitis/bin/vitis.bat -s scripts/a53_ro.py *> .runtime/a99_8.log
python scripts/check_a53_ro.py ro8
~~~

## 手动入口与回退

以下仅供另行授权后的无功率现场验收。此次板卡连接、JTAG、复位、下载、介质写入、上电、GEM3 实链路、真实 AN706、两核重启与 STOP、10 kHz 最坏时延、闭环和回退实操全部 NOT_RUN。

1. 隔离功率级，核对前述硬件三件套。使用 .runtime/a99/ro8 工作区，network/_ide/launch.json 的 MBDL4_A53_RO_Manual。继承原手动配置 programDevice=false，需按原流程单独核对并加载对应 bit，LTX 仅用于匹配调试。系统初始化只做一次，RPU split，A53 FSBL 到 XFsbl_Exit，使用 vitis/dual/export/dual/sw/boot/fsbl.elf，不能再执行另一套 PS 初始化。
2. 同一配置装入 control/build/control.elf 到 R5F_0、network/build/network.elf 到 A53_0，均停入口。先在 Debug 视图选择 R5F_0 并 Continue。如果停在 main() 入口断点，确认当前核与暂停原因后，再对该核 Continue，确认状态为 Running。随后对 A53_0 做同样检查。两核可能分别命中 main()，一次 Continue 不一定已进入主循环。若因异常、其他断点或反复命中入口而暂停，先查明原因。勿再次系统复位或运行另一启动项。逆序应显示等待。真实启动顺序及 FSBL 交接尚待现场确认。
3. 用 .runtime/studio/venv/Scripts/python.exe -m scripts.motor_control_studio 连接 192.168.50.10:5002。核对 A53_0 通信 · R5F_0 控制 · 只读、悬停构建号、帧推进和采样有效位。写入、运动、控制器历史记录均不可用。数据失效需断开重连。STOP 回执不能证明物理停机。
4. 异常时独立确认停机并保持隔离，断开 Studio，停止两核，退出候选。恢复上述 MotorProtection 原整套 XSA/bit/LTX、原 FSBL、PS 初始化及原 R5 ELF，使用原 vitis 工作区 MBDL4_CONTROL_Manual。确认仅 R5F_0 网络服务和原参数身份，不运行 A53 网络 ELF。
