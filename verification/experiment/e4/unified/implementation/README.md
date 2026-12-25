# d2 / app4 配套复核

[交付索引](../README.md) · [manifest](../manifest.json) · [实际综合源和引脚](pl.json) · [布线与约束摘录](vivado.txt) · [关键路径](paths.csv) · [两核实际编译](vitis.json) · [配套检查](pair.txt) · [重建说明](../../../../../simulation/MotorControl/README.md)

## Vivado 2026.1

本机 `D:/Project/AXU5EV/.runtime/e4/d2`，完整工具输出留在 `hardware/reports`、`hardware/project` 和 `vivado.log`。表内均为该次实现结果，单位 ns。归档路径表从各报告逐条提取，pl.json 保留完整本地报告的 SHA256。实际综合清单 74 项，包括冻结 FOC 29 个文件和 AN706 预处理 21 个文件。两处 IP 实际综合 Tcl 中均有 `E4_CONTROL`、`MC_ID=8388608`、`MC_IQ=20132659`、`E4_I_TRIP_Q24=25165824`、`MC_HASH=2046389379`。XSA 的 HWH 在 0x80002000 给出同一门限和摘要，0x80000000 校准期限 2048。HWH 标注 49999500 Hz，验收时刻按 50 MHz 名义值。无实际板端读回。

| 检查 | 路由后结果 |
|---|---|
| 路由 | 155352 / 155352，错误 0。CLB LUT 80207，寄存器 96173，BRAM 44.5，DSP 453 |
| min_max | WNS +0.311，WHS +0.010，WPWS +4.000。TNS / THS / TPWS 均 0，三个失败端点计数均 0 |
| 最差最大延时检查 | Recovery，从观察器 phase_reg[2] 到 PWM auto_release_reg[0]/CLR，要求 5.000，裕量 +0.311。单独 ps_revoke_recovery 的两条均 +3.047 |
| 同步 Setup | FOC theta_h_reg[8] 到 Park If_Action_Subsystem_Out1_1_reg[6]，半周期要求 10.000，数据路径 8.148，裕量 +1.418 |
| Hold | SVPWM T1T2 除法器 corrected_d_p_1_reg[45] 到 d1_p_reg[45]，数据路径 0.273。**+0.010** 很小，重新实现必须重查 |
| 预处理 | preprocess_max / min 最差 +16.207 / +0.033，preprocess_product_setup +13.956 |
| ADC 输入 max / min | DB[15:0] 与 FIRST 各 17 条，最差 +9.266 / +18.605。控制输出 RD、CS、CONVST、RESET 各 4 条，+1.540 / +3.199 |
| 偏斜覆盖 | report_bus_skew 四组均满足，最小裕量 +9.387，范围仅 dbg_hub FIFO。ADC 无独立 set_bus_skew。由各 17 条同一角的 Data Path Delay 计算，输入 max 1.542–1.984 跨度 0.442，min 1.282–1.706 跨度 0.424。此差值不包含板级偏斜，也不代替专项约束 |

[原 XDC](../../../../../hardware/axu5ev/motor_control/constraints/an706_chain.xdc) 对 ADC 采用输入 20/50、输出 0/12、捕获 setup 3 / hold 2 拍。无时钟和内部未约束端点均为 0。6 路异步输入 BUSY、QEP A/B/Z、ERRI/ERRU 只到第一级同步器设 false path，CDC-3 报告各有两级。J15 25/25、J16 16/16 与球位和 LVCMOS33 匹配。6 路 PWM、PWM_EN、ENCON、RELCON、F_Reset 和 CTRL_EN 共 11 路输出均有非恒定驱动，快速封锁路径审计通过。J16 的 11 路未设置外部 output delay。未以任意假定补约束，需另核板外接收条件、极性、复位、互补死区和真实撤权延时。

**保留的告警。** TIMING-18 为上述 11 个输出。LUTAR-1 共 11 个，其中调试核 5、控制及 PWM 异步清除链 6。保留快速禁止，复核恢复、移除及逻辑仿真，不据此保证实体电路无毛刺。CDC-15 四项在调试核。XDCB-5 两项为查询效率提示。DRC 含 DSP 流水化建议 DPIP-2 / DPOP-3 / DPOP-4 共 271 / 210 / 312 项、调试核 LUT 方程 PDCN-1569 三项及 RTSTAT-10 一项。工具还提示空 waiver 对象和高扇出复位影响功耗估计。未以修改生成流水、放宽约束或屏蔽告警换取结果，功耗与板级波形未验收。

## Vitis 2026.1

固件源码提交 `b5d0385b7e1ada91d53b7d9f65f3562571f00ace`。两次 `vitis -s` 在同一 d2 下先导出 dual 平台和 FSBL，再导入应用。构建末尾及独立重复执行 `python scripts/check_a53_ro.py --e4 D:/Project/AXU5EV/.runtime/e4/d2 app4` 均 PASS。配套清单 SHA256 `6e9ae8e6dc970afaaaa68e1f6ae0fd685ff8e72f4f4221e635159512a83ac0e9`。后续交付提交只归档证据，勿把最终文档提交号当作固件身份。

| 路径 | 复核 |
|---|---|
| `platform/dual/export/dual/dual.xpfm` | export=SUCCESS，平台内 hw/ax04b_an706.xsa 与硬件目录 XSA 字节一致，A53 FSBL 在 sw/boot/fsbl.elf |
| `app4/control/build/control.elf` | R5F_0，8 个编译单元，含 ax04b_main.c、适配器、1.175 ERT、publish.c。入口 0x3c |
| `app4/network/build/network.elf` | A53_0，4 个编译单元，eth_service.c、eth_platform.c、motor_control_ethernet.c、network.c。入口 0x10000000 |
| `app4/network/_ide/launch.json` | 仅 MBDL4_E4_Unified_Manual。resetSystem、RPU split、A53 FSBL 至 XFsbl_Exit，顺序 R5F_0 → A53_0，均 stopAtEntry。programDevice=false。未启动 |
| `app4/network/_ide/bitstream/ax04b_an706.bit` | 与 hardware/ax04b_an706.bit、XSA 内同名 BIT 逐字节一致。LTX 与该次实现一同导出 |
| `e4_motor.json` | 与 package/motor.json 及[桌面模块实际快照](../ui/desktop.txt)一致。再从快捷方式解析工作目录与解释器，隔离设置、断开状态启动核验通过 |

[vitis.json](vitis.json) 按实际 compile_commands.json 逐项记录宏、编译器、导入源文件 SHA256、平台、映射文件、脚本与启动项设置。两核全部编译单元定义 E4_CONTROL 和同一 E4_SOURCE_GIT，未带 E4_HOST_TEST 或 E3_PROFILE。核对实际编译路径与导入文件，两个 motor_params.h 和 package 逐字节相同。应用 ELF 含同一指纹，网络 ELF 含固件提交。版本、配置或台架放行依据不匹配不得推进。现场审核文件不存在。

[编译告警与独立复查](pair.txt)保留 13 条平台目录告警。含 XEmacPs_Config 的 S1GDiv0 初始化、弃用类型头、lwIP 拓扑表末尾 NULL 转整数、未使用 PHY 函数和 FSBL psu_init.c 宏重定义。核对 net 域 xtopology_g.c 与 xemacps_g.c 和 d1 对应文件相同。未修改厂商源码。实际启动、PHY 协商、网络负载、FSBL 初始化、引脚和功率操作均 NOT_RUN。
