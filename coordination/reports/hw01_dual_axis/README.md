# HW-01 · ACU5EV 双轴控制底板 R9

[底板 01–07](HW01_R9.pdf) · [板外核线 H1](HW01_R9_H1.pdf) · [同尺度装配图](R9_fit.png) · [480 针主表](01_connector_map.md) · [S07](07_function_pins.md) · [原生复核](41_R9_review.md) · [默认 BOM 与成本](42_R9_assembly.md)

**Draft，仅供设计评审。** 新增独立 07 页，重做采样供电欠压检测，并将两轴控制授权及公共许可引回 PL。原 91 条功能映射不变，另用 X2 的 4 个原空脚。专业版重开实读 333 个位号、259 个网络，默认装配 326 件，较 R8 增加 8 个贴装位，IC 数不变。ERC 0 错误、1 组警告，保留 X3 的 7 个 TBD。离线通用检查仍报未接端与 VBUS 标志，见[逐项解释](41_R9_review.md)。

## 评审重点

|问题|R9 设计结论|仍需核实的条件|
|---|---|---|
|[采样欠压](35_R9_power.md)|V5 设定 5.10 V。US5 在 JAD 侧检测，US65 负责重新计时。按预算，缓降至 4.65 V 会撤两轴授权，回到 4.72 V 长停仍不能放行|正常最迟恢复余量约 11.88 mV。ADC 实脚至下限仅余 25.04 mV 给检测后的跌落和扰动。急跌、取样位置、线损和稳压响应待实测|
|[控制授权与采样恢复](36_R9_grant.md)|读实际控制 OE 网与 DRV_READY。保留先控制、核反馈、再 PWM 的硬件顺序，旧高不续开|当前 RTL 未接入。偏置自检、ADC 重置与验帧、ERR/QEP 重新确认、继电器和首末脉冲仍需验证。回读不能证明驱动动作|
|[FAN8060](38_R9_fan.md) 与 [完整承托](37_R9_fit.md)|已确认 AXU5EVB-E、12 V 两线、80 × 60 mm。恢复 J18 的相对座位，红 1 接 V12，黑 2 接 FAN_RET。推荐 C 案 208 × 130 mm 试配|座体到组件名义净隙约 1.38 mm。插头、原线松弛、风道、实耗、实际高度、J9 插深与两柱仍须测量|
|[TF 与 GEM3](39_R9_io.md)|保留双轨使能和 PHY 隔离复位，调整 USD 阻焊开窗。按五处内圈扇出与受控 QFN 作整板询价比较|未定叠层，需核读卡窗口和焊接良率。PHY 独立复位时 A53 可能继续访问，不能保证首次 MDIO 时序|
|[分源、带载与脉宽](40_R9_domains.md)|复核 MODE、JTAG、VTref 和三路同时导通。低角光耦电流估算约 6.65 mA，低于推荐 7 mA。已有数字仿真出现 20 ns 脉冲|Bank 503 压差、失电注入、驱动板输入上限、Q7/CATH、线损及短脉冲均未闭合|

**不得据此投板、接板、制束或功率联调。** H1 中 A 轴按 IU、IV、IW、Vdc 取 CH1/2/3/5，B 轴拟取 CH6/7/8/4，不采 Idc。J10 八个偶数端与 WA、WB 各 25/26 共 12 个返回端待核。

## 按页读图

|图页|连接和约束|说明|
|---|---|---|
|[01 核心接口](HW01_R9.pdf#page=1)|四座同号配合，X3.73 接地不设备电。X2.32、34、79、81 到 07|[原厂整板研究](17_R7_board.md) · [四座分区](04_connector_zones.md) · [取舍](08_decisions.md)|
|[02 电源与散热](HW01_R9.pdf#page=2)|中心正极，保留六个裸测点。AA11 / X3.38 低、高阻及硬复位默认运行，POR 释放且命令高才停。两线开关|[电源树](02_power_tree.md) · [入口与风扇](38_R9_fan.md)|
|[03 启动与调试](HW01_R9.pdf#page=3)|SD1、JTAG、拨码、MR、Type-C 与 UART0。USB 不供主板|[启动调试](05_boot_debug.md) · [USB](21_R7_usb.md)|
|[04 PS GEM3](HW01_R9.pdf#page=4)|JL2121-N040I、磁口、USPHY 与 UFRST|[GEM3](06_ps_gem3.md) · [复位条件](39_R9_io.md)|
|[05 双轴驱动](HW01_R9.pdf#page=5)|保留 A、B 两轴 26P 和六颗转换器。JA/JB 禁与 ADC 互插|[控制与采样](03_sampling_protection.md) · [带载](40_R9_domains.md)|
|[06 AN706](HW01_R9.pdf#page=6)|装配俯视转 180°，右下 1 地、左下 2 V5，J10 向左。R82 不装|[插合与支撑](37_R9_fit.md) · [数字接口](07_function_pins.md)|
|[07 联锁与回读](HW01_R9.pdf#page=7)|US5、US18、US65、许可整形、触发器、OE 和三路开漏回读|[供电](35_R9_power.md) · [状态表](36_R9_grant.md)|
|[H1 板外核线](HW01_R9_H1.pdf)|板外示意单独成册，返回待核|[核线表](07_function_pins.md)|

## 装配方案

A 案 228 × 140 mm 与 C 案均完整承托 AN706。C 案面积减少 4,880 mm²，约 15.3%，预计连插头和线尾的操作宽度减少 19 mm。90 × 70 mm 为初始预留区，组件本体为 80 × 60 mm。尚未定板框或进行 PCB 布局布线。

[![A 与 C 同尺度顶视、侧视及风扇座方向](R9_fit.png)](R9_fit.png)

## 图面对照

图像来自专业版白底彩色 PDF，均按 100 dpi 渲染。点击查看原尺寸。R8 的 A1 第 05 页拆为两张 A2，06 和 H1 保持原编号。[R8 历史目录及原表](https://github.com/kazecode666/AXU5EV/tree/e6158d7aa95689b5bc25deb6fbfa61db5b9142c5/coordination/reports/hw01_dual_axis#图面对照)

|变化|R8 改前|R9 改后|
|---|---|---|
|01 X2 增四脚|[![R8 01](R8_01_before.png)](R8_01_before.png)|[![R9 01](R9_01_after.png)](R9_01_after.png)|
|02 P5、风扇标注|[![R8 02](R8_02_after.png)](R8_02_after.png)|[![R9 02](R9_02_after.png)](R9_02_after.png)|
|03 TF 开窗与许可页号|[![R8 03](R8_03_after.png)](R8_03_after.png)|[![R9 03](R9_03_after.png)](R9_03_after.png)|
|04 复位去向与电气类型|[![R8 04](R8_04_after.png)](R8_04_after.png)|[![R9 04](R9_04_after.png)](R9_04_after.png)|
|05 保留轴接口|[![R8 05](R8_05_after.png)](R8_05_after.png)|[![R9 05](R9_05_after.png)](R9_05_after.png)|
|06 V5 与取样点|[![R8 06](R8_06_after.png)](R8_06_after.png)|[![R9 06](R9_06_after.png)](R9_06_after.png)|
|07 原 05 公共逻辑独立成页|[![R8 05](R8_05_after.png)](R8_05_after.png)|[![R9 07](R9_07_after.png)](R9_07_after.png)|
|H1 更版，针序不变|[![R8 H1](R8_H1_after.png)](R8_H1_after.png)|[![R9 H1](R9_H1_after.png)](R9_H1_after.png)|

## 本地工程与追溯

本机根目录为 `D:\Project\PCB\ACU5EV-DualAxis`。厂商原件、J16 原件、EDA 源工程、完整压缩包和原始导出均只留本机。

- 在嘉立创 EDA 专业版打开 `Carrier_R9/ACU5EV_HW01.eprj3`，八页均在 `sch/HW01/`。H1 在工程内为第八页，阅读版单列，不计入底板 BOM 和网表。
- `ACU5EV_HW01_R9.zip` 已在独立目录解压重开。[复核记录](41_R9_review.md)列出差异、校验值与警告。原生导出为 `Carrier_R9.net.json`、`Carrier_R9.erc.json`、`Carrier_R9.bom.csv` 和 `Carrier_R9.pdf`。
- `Carrier_R8/` 和 `ACU5EV_HW01_R8.zip` 原样保留。[R8 原图](HW01_R8.pdf) · [原 H1](HW01_R8_H1.pdf) · [原拟装配](31_R8_fit.md) · [原复核](32_R8_review.md) · [原装配核对](33_R8_assembly.md) · [历版索引](09_eda_review.md)

制板、制束、接板、上电、下载与试验均为 NOT_RUN。未改驱动板、固件、RTL、XDC、单轴工程或 #99。
