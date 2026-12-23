# HW-01 · ACU5EV 双轴控制底板 R7

[底板原理图 01–06](HW01_R7.pdf) · [板外核线图 H1](HW01_R7_H1.pdf) · [装配规划](18_R7_fit.md) · [480 针主表](01_connector_map.md) · [S07 逐针表](07_function_pins.md) · [原生复核](25_R7_review.md) · [默认装配](26_R7_assembly.md)

**Draft，仅供设计评审。** 原生复读为 277 个电气位号、226 个网络。R6 的九处封装缺项已逐件处理，仍有七个 X3 未定义脚开路告警。270 个默认装配位中 JAD 订货号待定。先核风扇插头与端压、两组 IO 电源时序、调试反灌、带载 PWM 电流和模拟返回。不得据本版制束、投板或功率联调。

## 设计与装配

先查 [原厂整板、原始走线与裁剪影响](17_R7_board.md)，再看[带尺寸的拟装配图](R7_fit.png)。规划外形 228 × 140 mm，给 AN706 留支撑和插拔空间，尚未定板框或开展布局。实物版本、装配高度和厂商正式装配资料的缺口见[机械记录](18_R7_fit.md)。

|页面|本版重点|论证和待核项|
|---|---|---|
|[01 核心板接口](HW01_R7.pdf#page=1)|X1–4 与 J29–32 同号配合。X3.38 恢复 FAN_PWM，.73 直连 DGND。|[四座方向](04_connector_zones.md) · [保留与裁剪](08_decisions.md)|
|[02 入口、供电与散热](HW01_R7.pdf#page=2)|中心正极直流口 → F1 → PMOS → V12。双监控器控制 VCCO。风扇仅在 POR 释放且 AA11 高时受命令停转。|[电源树](02_power_tree.md) · [负载、热与时序](19_R7_power.md) · [J42/J18 极性及控制](20_R7_fan.md)|
|[03 启动与调试](HW01_R7.pdf#page=3)|保留 JTAG、MR、拨码和 SD1。调试口改 USB 2.0 Type-C，UART0 维持 1.8 V，USB 不供主板。|[启动与电源域](05_boot_debug.md) · [USB 选型](21_R7_usb.md) · [卡座检测](23_R7_card.md)|
|[04 PS GEM3](HW01_R7.pdf#page=4)|单口 JL2121-N040I 与 HR911130A，独立 25 MHz 晶体，POR_BUF 与 PHY_IO18 共同约束复位。|[以太网接线](06_ps_gem3.md) · [PHY、晶体和电感](24_R7_phy.md)|
|[05 驱动与反馈](HW01_R7.pdf#page=5)|A 轴沿用 J16 映射，B 轴拟接，C–F 仅留资源。JA/JB 为 PWM 口，排线红边对 1。禁与 ADC 口互插。|[保护矩阵](03_sampling_protection.md) · [驱动、电平与复位](22_R7_interfaces.md)|
|[06 数字采样](HW01_R7.pdf#page=6)|25 条数字信号到 JAD，一块 AN706 共用数据总线。JAD.2 取 V5，.39/.40 与 V3V3 之间的 R82 默认不装。|[模块电源与返回](22_R7_interfaces.md)|
|[H1 板外核线](HW01_R7_H1.pdf)|按 IU、IV、IW、Vdc 排列。A 为 CH1/2/3/5，B 为 CH6/7/8/4。不采 Idc。|[逐端核对](07_function_pins.md)。J10 的 8 个偶数端及 WA/WB 各 25、26 脚返回待核。|

## 图面对照

点击缩略图查看原尺寸。01 取 X3 同一裁框，120 dpi。其余为整页 100 dpi，均从各版原生 PDF 直接渲染。02 从 A3 扩到 A2，表中缩略图等宽，下载后可按原尺度比较。

|范围|R6 改前|R7 改后|
|---|---|---|
|01 X3 核心座|[![R6 01 X3 核心座](R7_01_before.png)](R7_01_before.png)|[![R7 01 X3 核心座](R7_01_after.png)](R7_01_after.png)|
|02 供电与散热|[![R6 02 供电与散热](R7_02_before.png)](R7_02_before.png)|[![R7 02 供电与散热](R7_02_after.png)](R7_02_after.png)|
|03 启动与调试|[![R6 03 启动与调试](R7_03_before.png)](R7_03_before.png)|[![R7 03 启动与调试](R7_03_after.png)](R7_03_after.png)|
|04 PS GEM3|[![R6 04 PS GEM3](R7_04_before.png)](R7_04_before.png)|[![R7 04 PS GEM3](R7_04_after.png)](R7_04_after.png)|
|05 双轴|[![R6 05 双轴](R7_05_before.png)](R7_05_before.png)|[![R7 05 双轴](R7_05_after.png)](R7_05_after.png)|
|06 AN706|[![R6 06 AN706](R7_06_before.png)](R7_06_before.png)|[![R7 06 AN706](R7_06_after.png)](R7_06_after.png)|
|H1 板外核线|[![R6 H1 板外核线](R7_H1_before.png)](R7_H1_before.png)|[![R7 H1 板外核线](R7_H1_after.png)](R7_H1_after.png)|

## 本地工程与追溯

以本机工作区 `D:\Project\PCB\ACU5EV-DualAxis` 为根目录，以下路径相对该目录。源工程、原厂资料、J16 原件、原始导出及压缩包均留在本机。

- 在嘉立创 EDA 专业版打开 `Carrier_R7/ACU5EV_HW01.eprj3`。同级 `sch/HW01/` 含七页和配套配置。对外阅读时 H1 分册，工程内保留为第七页。
- 完整可移植副本为 `ACU5EV_HW01_R7.zip`。解压后按同一路径打开，已在独立目录复读。R6 目录 `Carrier_R6/` 和原包 `ACU5EV_HW01_R6.zip` 保留。
- [改图前研究提交](https://github.com/kazecode666/AXU5EV/commit/6aa0dad93c0fcab79b9ee0cfb10f355c56267f61) · [R6 完整目录及原版 S07](https://github.com/kazecode666/AXU5EV/tree/9bf806b19ad231a9f0193ccd258768747a1d3fa2/coordination/reports/hw01_dual_axis) · [R6 七页图](HW01_R6.pdf) · [R6 复核](15_R6_review.md) · [R6 装配](16_R6_assembly.md) · [各版历史](09_eda_review.md)

实物接线、上电、下载和控制试验均为 NOT_RUN。未改驱动板、固件、XDC、单轴工程或 #99。
