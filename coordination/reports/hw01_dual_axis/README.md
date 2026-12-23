# HW-01 · ACU5EV 双轴控制底板 R8

[底板原理图 01–06](HW01_R8.pdf) · [板外核线图 H1](HW01_R8_H1.pdf) · [装配两案](31_R8_fit.md) · [480 针主表](01_connector_map.md) · [S07 逐针表](07_function_pins.md) · [原生复核](32_R8_review.md) · [默认装配](33_R8_assembly.md)

**Draft，仅供设计评审。** R8 修正 TF 转换器上电顺序、PHY 复位上拉两处手册冲突，给两轴增加欠压清除和重新授权。专业版复读 325 个电气位号、254 个网络，默认装配 318 件。ERC 0 错误，保留 1 组警告，对应 7 个 X3 待定义脚。R7 的 480 个触点、91 条功能映射、25 条采样数字线和 8 路模拟分配均已逐项对照。

**接板前尚有电气风险。** [Bank 503 两源压差](27_R8_interlock.md)在压力算例下可能超过输入工作上界 151 mV。[三路同时导通](34_R8_load.md)估算约 6.74 mA，低于推荐下限 7 mA。另须确认恢复首脉冲、TF 读卡窗口、PHY 复位专属参数、原装风扇铭牌与端压，以及 AN706 插深和返回。未做实机测量。不得据此接板、制束、投板或功率联调。

## 按图页查设计依据

|页|设计和装配重点|复核依据|
|---|---|---|
|[01 核心接口](HW01_R8.pdf#page=1)|X1–4 与 J29–32 同号配合。X3.73 接 DGND，不设备电。保留七处 TBD。|[整板研究](17_R7_board.md) · [四座分区](04_connector_zones.md) · [裁剪影响](08_decisions.md)|
|[02 电源与散热](HW01_R8.pdf#page=2)|只以 AXU5EVB-E 原装组件为准。原厂 J18 对应新板 JFAN，红 1 接 V12，黑 2 为开关返回。X3.38 / J31.38 为 Bank 43 AA11。供电有效时低、高阻、PL 未配置及硬复位预期运行，只有 POR 释放且命令高才停。两线开关，未确认可调速。|[电源树与测点](02_power_tree.md) · [入口、起转与温升](30_R8_fan.md) · [稳压器](19_R7_power.md)|
|[03 启动与调试](HW01_R8.pdf#page=3)|SD1 改用 TXS0206A 和独立延时使能。保留 Type-C、UART0、JTAG、拨码与 MR。USB 不给主板供电。|[上电方案比较](28_R8_tf.md) · [启动与调试](05_boot_debug.md) · [USB](21_R7_usb.md) · [卡座](23_R7_card.md)|
|[04 PS GEM3](HW01_R8.pdf#page=4)|R46 改 14.7 kΩ，USPHY 的开漏端与 JL2121-N040I 的复位端分开，UFRST 取 PHY_IO18。|[复位与绑带](29_R8_phy.md) · [GEM3 接线](06_ps_gem3.md) · [晶体与磁件](24_R7_phy.md)|
|[05 双轴驱动](HW01_R8.pdf#page=5)|恢复后每轴先给 CTRL_EN 新上升沿，确认反馈和受控端状态，再给 PWM_EN 新沿。JA、JB 为 PWM 口，禁与 ADC 口互插。|[四阶段与联锁](27_R8_interlock.md) · [保护与采样](03_sampling_protection.md) · [带载判据](34_R8_load.md)|
|[06 AN706](HW01_R8.pdf#page=6)|JAD 选 TSW-120-07-G-D。标准针序转 180° 后右下 1 地、左下 2 V5，J10 朝左。R82 保持 DNP。|[J9 插合与支撑](31_R8_fit.md) · [数字接口](07_function_pins.md)|
|[H1 板外核线](HW01_R8_H1.pdf)|依次为 IU、IV、IW、Vdc。A 轴 CH1/2/3/5，B 轴拟用 CH6/7/8/4，不采 Idc。J10 八个偶数端和 WA、WB 各 25/26 共 12 个返回待核，禁止据此制束。|[信号与返回端](31_R8_fit.md) · [核线表](07_function_pins.md)|

## 装配方案

建议先按 **A 案 228 × 140 mm** 试配，AN706 两只支柱落在同一载板上。B 案 184 × 140 mm 减少 19.3% 板面积，但模块外伸 38 mm，带托架的预估总宽仍约 226 mm。两案均须实核风道、四座、固定孔、板边操作与双轴排线弯折。下图为同尺度空间规划，未定板框或开展 PCB 布局布线。

[![完整承托与局部外伸，同尺度俯视图](R8_fit.png)](R8_fit.png)

## 图面对照

点击查看整页原尺寸。两侧均由对应版本的专业版彩色 PDF 按 100 dpi 渲染。05 从 A2 扩至 A1，表内等宽显示。[01 原图](HW01_R7.pdf#page=1)与 [01 本版](HW01_R8.pdf#page=1)仅更版。旧版比较可查看 [R7 历史目录](https://github.com/kazecode666/AXU5EV/tree/e76b74546ed0236f0e1d064611cf9a25c7bddda3/coordination/reports/hw01_dual_axis#图面对照)。

|范围|R7 改前|R8 改后|
|---|---|---|
|02 供电与散热|[![R7 02 供电与散热](R7_02_after.png)](R7_02_after.png)|[![R8 02 供电与散热](R8_02_after.png)](R8_02_after.png)|
|03 启动与调试|[![R7 03 启动与调试](R7_03_after.png)](R7_03_after.png)|[![R8 03 启动与调试](R8_03_after.png)](R8_03_after.png)|
|04 PS GEM3|[![R7 04 PS GEM3](R7_04_after.png)](R7_04_after.png)|[![R8 04 PS GEM3](R8_04_after.png)](R8_04_after.png)|
|05 双轴联锁|[![R7 05 双轴联锁](R7_05_after.png)](R7_05_after.png)|[![R8 05 双轴联锁](R8_05_after.png)](R8_05_after.png)|
|06 AN706|[![R7 06 AN706](R7_06_after.png)](R7_06_after.png)|[![R8 06 AN706](R8_06_after.png)](R8_06_after.png)|
|H1 板外核线|[![R7 H1 板外核线](R7_H1_after.png)](R7_H1_after.png)|[![R8 H1 板外核线](R8_H1_after.png)](R8_H1_after.png)|

## 本地工程与追溯

本机根目录为 `D:\Project\PCB\ACU5EV-DualAxis`。厂商原件、J16 原件、EDA 源工程、完整压缩包和原始导出均只留本机。

- 在嘉立创 EDA 专业版打开 `Carrier_R8/ACU5EV_HW01.eprj3`，七页均在 `sch/HW01/`。H1 在工程内为第七页，阅读版单列，不计入底板 BOM 和网表。
- `ACU5EV_HW01_R8.zip` 已在独立目录解压重开。[复核记录](32_R8_review.md)列出差异、校验值与警告。原生导出为 `Carrier_R8.net.json`、`Carrier_R8.erc.json`、`Carrier_R8.bom.csv` 和 `Carrier_R8.pdf`。
- `Carrier_R7/` 和 `ACU5EV_HW01_R7.zip` 原样保留。[R7 原图](HW01_R7.pdf) · [原 H1](HW01_R7_H1.pdf) · [原拟装配](18_R7_fit.md) · [原复核](25_R7_review.md) · [原装配核对](26_R7_assembly.md) · [历版索引](09_eda_review.md)

制板、制束、接板、上电、下载与试验均为 NOT_RUN。未改驱动板、固件、XDC、单轴工程或 #99。
