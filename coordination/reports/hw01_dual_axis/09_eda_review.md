# S09 · HW-01 原理图复核索引

## R12 当前评审

[重开与解压、校验值、逐页前后图](63_R12_review.md) · [默认装配 388 件](64_R12_assembly.md) · [原理图](HW01_R12.pdf) · [独立 H1](HW01_R12_H1.pdf) · [装配图](R12_fit.png) · [取舍表](08_decisions.md)

基于 df6339f。新工程 396 位号、1802 脚、1499 已连、273 网，296 个明确 NC，原生 ERC 0 错、1 组七脚 TBD。JT、SW1 与 JAD 见[接口](59_R12_interfaces.md)，X2.34 释放及三路正逻辑见[状态表](60_R12_control.md)，P25 与公共许可见[电源](61_R12_power.md)，12 个返回端见[核线](62_R12_fit.md)。R82、R210 不装。以下版本的专用转接、罩具和旧授权流程仅作追溯。

## R11 历史记录

[原生重开记录、校验值和前后图](57_R11_review.md) · [默认 BOM 与装配](58_R11_assembly.md) · [底板](HW01_R11.pdf) · [独立 H1](HW01_R11_H1.pdf) · [整板取舍](https://github.com/kazecode666/AXU5EV/blob/df6339ffe9798b2c5fdc0922e317c8420ee2ee9c/coordination/reports/hw01_dual_axis/08_decisions.md)

413 位号、1852 脚、1548 已连、284 网，297 个显式 NC，七个 X3 待定脚保留唯一一组 ERC 警告，0 错误。默认 405 件。H1 不进 BOM。R82、R210 不装，逻辑有效并清零后禁止 PWM。返回待核，禁止据此制束。

|核查范围|入口|
|---|---|
|原厂针位、直连、时序与电源压差|[主表](https://github.com/kazecode666/AXU5EV/blob/df6339ffe9798b2c5fdc0922e317c8420ee2ee9c/coordination/reports/hw01_dual_axis/01_connector_map.md)、[S07](https://github.com/kazecode666/AXU5EV/blob/df6339ffe9798b2c5fdc0922e317c8420ee2ee9c/coordination/reports/hw01_dual_axis/07_function_pins.md)、[ADC](51_R11_adc.md)|
|外部误接、驱动、断线和撤权|[端口](52_R11_ports.md)、[带载与脉宽](53_R11_drive.md)、[控制与 FW-01](54_R11_control.md)|
|各轨、入口、扇座、导向及 H1|[电源与快跌](55_R11_power.md)、[装配与返回](56_R11_fit.md)、[规划图](R11_fit.png)|

## R10 历史记录

[当时的目录和逐针表](https://github.com/kazecode666/AXU5EV/tree/d368d8bff082797707644fe087eb53b8411a3488/coordination/reports/hw01_dual_axis) · [R10 装配](48_R10_fit.md)

**R10 以[原生复核](49_R10_review.md)和[默认装配](50_R10_assembly.md)为准。** [底板 01–07](HW01_R10.pdf)与 [H1](HW01_R10_H1.pdf)分开阅读。H1 不计入底板网表和 BOM。返回待核，禁止据此制束。

八页复原得到 434 个位号、1987 个引脚、309 个网络。1675 脚已连，312 脚未接，其中 305 脚有显式 NC，余七个 X3 待定脚沿用 R9 的同一组 ERC 警告。默认装配 426 件，排除六个裸测点和 R82、R210。**双轴 PWM 默认禁止。**

| 要核对的内容 | 查阅位置 |
|---|---|
| 480 针、95 条功能映射、七个 X3 待定脚 | [主表](https://github.com/kazecode666/AXU5EV/blob/d368d8bff082797707644fe087eb53b8411a3488/coordination/reports/hw01_dual_axis/01_connector_map.md)、[四座分区](https://github.com/kazecode666/AXU5EV/blob/d368d8bff082797707644fe087eb53b8411a3488/coordination/reports/hw01_dual_axis/04_connector_zones.md)、[S07 逐针表](https://github.com/kazecode666/AXU5EV/blob/d368d8bff082797707644fe087eb53b8411a3488/coordination/reports/hw01_dual_axis/07_function_pins.md) |
| PWM 光耦带载、电流、脉宽与故障截止 | [带载判据](43_R10_pwm.md)、[采样与保护](https://github.com/kazecode666/AXU5EV/blob/d368d8bff082797707644fe087eb53b8411a3488/coordination/reports/hw01_dual_axis/03_sampling_protection.md) |
| JTAG、ERR/QEP、采样 7 出 18 入 | [分源与断线](44_R10_domains.md)、[启动与调试](https://github.com/kazecode666/AXU5EV/blob/d368d8bff082797707644fe087eb53b8411a3488/coordination/reports/hw01_dual_axis/05_boot_debug.md) |
| 五路联锁、偏置自检、后续 FW-01、TF 和 PHY 单独复位 | [控制要求](45_R10_control.md)、[PS GEM3](https://github.com/kazecode666/AXU5EV/blob/d368d8bff082797707644fe087eb53b8411a3488/coordination/reports/hw01_dual_axis/06_ps_gem3.md) |
| JAD.2、AVCC、模块 J14 与 JREF、轻载和快跌 | [电源树](https://github.com/kazecode666/AXU5EV/blob/d368d8bff082797707644fe087eb53b8411a3488/coordination/reports/hw01_dual_axis/02_power_tree.md)、[采样供电](46_R10_power.md) |
| 入口、散热、JFAN、C 案尺寸及 H1 十二个返回端 | [入口预算](47_R10_input.md)、[装配核查](48_R10_fit.md)、[原尺寸图](R10_fit.png) |
| 原厂硬件依据与裁剪影响 | [逐页研究](17_R7_board.md)、[R10 取舍](https://github.com/kazecode666/AXU5EV/blob/d368d8bff082797707644fe087eb53b8411a3488/coordination/reports/hw01_dual_axis/08_decisions.md) |

## 版本追溯

旧版的数量、页序、警告和装配方案仅对应各自版本。历史记录保留当时的失败与未决项，不能用来判定 R10 的 ERC、封装或电气状态。

| 版本 | 原图 | 复核依据 |
|---|---|---|
| 初版 | [14 页客户端导出](https://github.com/kazecode666/AXU5EV/blob/0cbdb72345c9e0e57fe21dcada0fda2a71eef3d0/coordination/reports/hw01_dual_axis/HW01_Schematic.pdf) | [原复核全文](https://github.com/kazecode666/AXU5EV/blob/9bf806b19ad231a9f0193ccd258768747a1d3fa2/coordination/reports/hw01_dual_axis/09_eda_review.md)。当时 ERC 未通过，61 件缺封装、29 个浮脚 |
| R2 | [底板与板外图](HW01_Schematic.pdf) | [电气复核](10_R2_review.md)、[差异与 ERC](11_R2_checks.md) |
| R3 | [原图](HW01_R3.pdf) | [复核](12_R3_review.md) |
| R4 | [原图](HW01_R4.pdf) | [参考依据](13_R4_references.md) |
| R5 | [原图](HW01_R5.pdf) | [复核](14_R5_review.md) |
| R6 | [七页基线](HW01_R6.pdf) | [复核](15_R6_review.md)、[默认装配](16_R6_assembly.md)、[基线逐针表](https://github.com/kazecode666/AXU5EV/blob/9bf806b19ad231a9f0193ccd258768747a1d3fa2/coordination/reports/hw01_dual_axis/07_function_pins.md) |
| R7 | [底板](HW01_R7.pdf) · [H1](HW01_R7_H1.pdf) | [复核](25_R7_review.md)、[装配](26_R7_assembly.md)、[原版目录与 S07](https://github.com/kazecode666/AXU5EV/tree/e76b74546ed0236f0e1d064611cf9a25c7bddda3/coordination/reports/hw01_dual_axis) |
| R8 | [底板](HW01_R8.pdf) · [H1](HW01_R8_H1.pdf) | [复核](32_R8_review.md)、[装配](33_R8_assembly.md)、[原目录与逐针表](https://github.com/kazecode666/AXU5EV/tree/e6158d7aa95689b5bc25deb6fbfa61db5b9142c5/coordination/reports/hw01_dual_axis) |
| R9 | [底板](HW01_R9.pdf) · [H1](HW01_R9_H1.pdf) | [复核](41_R9_review.md)、[装配](42_R9_assembly.md)、[原目录与逐针表](https://github.com/kazecode666/AXU5EV/tree/390f9bc2aa8e5587f8ffe809abaa3235d29762d4/coordination/reports/hw01_dual_axis) |

[评审包目录](README.md)列出本地可编辑工程和可移植副本。实机接线、上电、下载、启动与功率试验均为 NOT_RUN。
