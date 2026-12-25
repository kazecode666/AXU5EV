# d3 / app5 构建与约束核查

[复审索引](../README.md) · [配套清单](../manifest.json) · [构建方法](../../../../../simulation/MotorControl/README.md) · [上一版报告](../../unified/implementation/README.md)

## Vivado 2026.1

一次正式构建。`D:/Project/AXU5EV/.runtime/e4/d3`，源提交 `7a2d7ac6333146ed6adf03653feaa643ddb07e6d`。在 t11 根目录运行 `python scripts/e4_hw.py D:/Project/AXU5EV/.runtime/e4/d3 --frozen D:/Project/AXU5EV/.runtime/t06_96/run3/formal`。原报告保留在 hardware/reports 和 hardware/project。[实际综合清单、宏、HWH、引脚和报告哈希](pl.json) · [报告摘录](vivado.txt) · [布线后路径](paths.csv)。

实际综合 74 项。核对冻结 FOC 29 份、原 AN706 预处理 21 份，手写观察器、实时端点和参数入口参与重建。两个 IP 的综合 Tcl 都带 E4_CONTROL，MC_ID=8388608、MC_IQ=20132659、MC_HASH=803490539、E4_I_TRIP_Q24=25165824、E4_U_Q24=51200。XSA 中的 HWH 复核 0x80002000 的 E4_BUS_GAIN、E4_THRESHOLD、E4_HASH，0x80000000 的 CAL_WINDOW_FRAMES=2048。e4_frame_o / i 同名网络均为 [97:0]，两端时钟标注 49999500 Hz。每帧 5000 拍，实验记录按名义 50 MHz。接口改动未改引脚和 XDC。

| 检查（时间单位 ns） | d2 | d3 |
|---|---:|---:|
| 已布线 / 需布线 | 155352 / 155352 | 155385 / 155385 |
| WNS / WHS / WPWS | +0.311 / +0.010 / +4.000 | +0.230 / +0.011 / +4.000 |
| 最差同步 Setup | +1.418 | +2.251 |
| PS 撤权 Recovery | +3.047 | +3.033 |
| 预处理 max / min / 乘积 Setup | +16.207 / +0.033 / +13.956 | +15.800 / +0.016 / +14.072 |
| ADC 输入 max / min，各 17 条 | +9.266 / +18.605 | +9.643 / +18.521 |
| ADC 输出 max / min，各 4 条 | +1.540 / +3.199 | +1.196 / +3.344 |
| 调试 FIFO 总线偏斜最小裕量 | +9.387 | +9.620 |
| CLB LUT / 寄存器 | 80207 / 96173 | 80343 / 96174 |
| BRAM / DSP | 44.5 / 453 | 44.5 / 453 |

路由错误、TNS、THS、TPWS 和三项失败端点计数均为 0。最终报告中最差最大延时检查为 Recovery，从观察器 reset_left_reg[3] 到 PWM auto_release_reg[0]/CLR，要求 5.000、裕量 +0.230。同步 Setup 从 theta_h_reg[4] 到 Park 的 If_Action_Subsystem1_Out1_1_reg[3]，要求 10.000、数据路径 7.270。Hold 为 SVPWM 除法器 d13_p_reg[15] 到 d14_p_reg[15]，数据路径 0.178。**保持裕量仅 0.011 ns，任何重新实现都需复查。**

- [ADC 约束](../../../../../hardware/axu5ev/motor_control/constraints/an706_chain.xdc)输入 20/50，输出 0/12，捕获 setup 3 / hold 2 拍。DB[15:0] 和 FIRST 同一角下的输入数据路径 max 为 1.442–1.603，跨度 0.161，min 为 1.173–1.358，跨度 0.185。bus_skew 的 4 项只覆盖 dbg_hub FIFO。ADC 没有专门的 set_bus_skew，所列跨度不能替代板级偏斜测量。
- 无时钟、内部未约束端点均为 0。BUSY、QEP A/B/Z、ERRI/ERRU 六个异步输入的首级同步器有 false path，CDC-3 均为两级。J15 25/25、J16 16/16 引脚及 LVCMOS33 核对一致。J16 的 11 个输出有实际逻辑驱动，未给定外部延时，TIMING-18 保留。板外接收时序、复位脉宽、互补死区和撤权实测均为 NOT_RUN。
- LUTAR-1 共 11 条，调试核 5 条、控制及 PWM 异步清除链 6 条，保留快速封锁，静态时序不能排除实物毛刺。CDC-15 四条在调试核。XDCB-5 两条及 CLKC-40/56 建议保留。DRC 的 DPIP-2 / DPOP-3 / DPOP-4 分别 271 / 210 / 312，另有 PDCN-1569 三条和 RTSTAT-10 一条。空 waiver 对象、高扇出复位及其对功耗估计的影响仍需注意。没有新增豁免或放宽约束。

## Vitis 2026.1 与 Studio

固件源提交 `b4d17da11791fe952e33f39401316df386b42719`。用[离线脚本](../../firmware.ps1)指定 Base 为 `D:/Project/AXU5EV`，Candidate 为该目录下 `.runtime/e4/d3`，Run 为 `app5`。从上面导出的 XSA 新建平台、FSBL、两个应用、启动项，随后独立再运行 `python scripts/check_a53_ro.py --e4 D:/Project/AXU5EV/.runtime/e4/d3 app5`。两次检查均通过。清单 SHA256 为 `ae7a1b1b940da730c740bef44b1762e38cd58f8a7c5f0b5918bf05579405d8db`。

| 对象 | 离线文件核对 |
|---|---|
| platform/dual/export/dual | export=SUCCESS，dual.xpfm、hw/ax04b_an706.xsa、sw/boot/fsbl.elf 配套。平台 XSA 与硬件 XSA 字节相同。 |
| app5/control/build/control.elf | R5F_0，入口 0x3c，8 个编译单元，包含 1.175 ERT、控制适配和 publish.c。 |
| app5/network/build/network.elf | A53_0，入口 0x10000000，4 个编译单元，包含 network.c、协议服务和以太网适配。 |
| app5/network/_ide/launch.json | 唯一项 `MBDL4_E4_Unified_Manual`。resetSystem、RPU split、A53 FSBL 至 XFsbl_Exit，R5F_0 → A53_0，均 stopAtEntry，programDevice=false。启动项未执行。 |
| app5/network/_ide/bitstream/ax04b_an706.bit | 与硬件 BIT 和 XSA 内 BIT 字节相同。LTX 来自同次实现。 |
| e4_motor.json | 与 package/motor.json、t11 的桌面模块快照字节相同。[隔离设置断开启动检查](../ui/shortcut.txt)。 |

[实际编译及启动设置](vitis.json)取自两套 compile_commands.json、导入文件、启动 JSON、加载段检查及构建输出。两核分别检查 E4_SOURCE_GIT 与 E4_CONTROL，未使用 E4_HOST_TEST 或 E3_PROFILE。导入的 motor_params.h 与本次生成头一致。两份 ELF 均含参数指纹、实际提交串，进一步在各 ELF 的 LOAD 段找到提交。运行时身份反例来自[主机回环](../host/pair.txt)，板上握手、实时开销和 PHY 协商为 NOT_RUN。

[编译告警及独立复核](pair.txt)包含 13 条平台目录告警，涉及 XEmacPs_Config 的 S1GDiv0 初始化、弃用类型头、lwIP 拓扑表空指针转整数、未使用 PHY 函数和 FSBL 宏重定义。net 域 xemacps_g.c 和 xtopology_g.c 与 d2 对应文件逐字节相同，未改动厂商代码。旧版交付仍按 [app4 清单](../../unified/manifest.json)与[旧 Studio](rollback.txt)整套保留。
