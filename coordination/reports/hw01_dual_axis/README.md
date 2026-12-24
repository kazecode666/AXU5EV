# HW-01 · ACU5EV 双轴控制底板 R10

**Draft · 原理图评审，功率运行未放行。** 基于 [R9 390f9bc](https://github.com/kazecode666/AXU5EV/commit/390f9bc2aa8e5587f8ffe809abaa3235d29762d4)，关联 #100。R82、R210 默认不装，正常复位后两轴 PWM 都被禁止。返回待核，禁止据此制束。

[底板彩色 PDF · 01–07](HW01_R10.pdf)　[独立 H1](HW01_R10_H1.pdf)　[装配图](R10_fit.png)　[480 针主表](01_connector_map.md)　[S07 逐针路径](07_function_pins.md)　[原生复核](49_R10_review.md)　[默认 BOM](50_R10_assembly.md)

## 建议先看的四项

|问题|已改电路及仍需决策的条件|
|---|---|
|V5 正常时光耦仍可能欠流|[PWM 带载、共阴极、脉宽和截止](43_R10_pwm.md)。5.00 V 三路同时高，R9 模型每路 6.74 mA。保持 5.10 V 设定与 LXC。仅在限定实装条件下算得 7.213–9.834 mA，尚无合格实测。新增 R209/210 静态装配限制，严禁为通过演示而短接。|
|接口分源与反馈断线|[三个接口和采样时序](44_R10_domains.md)。P25 供 MODE、JTAG 及反馈和采样 A 侧。JREF 从 J14 取得 VDRIVE。四条 ERR 断线时由接收端下拉，许可有效时异步清故障轴 PWM。仍须核核心单侧失电、模块接口及 7 ns 采样余量。|
|掉电、重新授权和网口|[供电与快速跌落](46_R10_power.md) · [授权、FW-01、PHY 和 TF](45_R10_control.md)。增加 V2V5、VDRV、回读偏置监控。快跌算例仅余约 1.52 µs，未证明安全截止。三低回读仍有歧义，现程序未接入新逻辑。PHY 独立复位后限受控冷启动。|
|能否装下、如何接线|[C 案与十二个返回端](48_R10_fit.md) · [入口和风扇](47_R10_input.md)。保留 208 × 130 mm、AN706 同板承托和 FAN8060 默认运行。两孔横距有约 1.5 mm 疑点，不据照片定孔。低线压力启动约 3.987 A，原适配器不能覆盖。|

## 按页复核

表中前后图均取自原生导出。四座 480 针与 95 条功能映射保留。重开导出 434 个位号、309 网、默认装入 426 件，较 R9 多 100 件。原生 ERC 无错误，仅原有七个 X3 待定脚一组警告。

|页|R9|R10|检查内容|
|---|---|---|---|
|01|[原图](R9_01_after.png)|[核心四座](R10_01_after.png)|[四座配合](04_connector_zones.md)，回读四脚不变|
|02|[改前](R9_02_before.png)|[电源](R10_02_after.png)|[P25 与各轨](02_power_tree.md)，风扇保留|
|03|[改前](R9_03_before.png)|[启动与调试](R10_03_after.png)|[MODE、UJT、VTref、TF](05_boot_debug.md)|
|04|[原图](R9_04_after.png)|[GEM3](R10_04_after.png)|[绑带和复位](06_ps_gem3.md)，原连接不变|
|05|[改前](R9_05_before.png)|[两轴](R10_05_after.png)|[接收偏置与控制方向](03_sampling_protection.md)|
|06|[改前](R9_06_before.png)|[AN706](R10_06_after.png)|[7 出、18 入](07_function_pins.md)，JAD 俯视转 180°，1 地、2 V5|
|07|[改前](R9_07_before.png)|[许可与回读](R10_07_after.png)|[五路监控和两轴重新授权](45_R10_control.md)|
|H1|[原图](R9_H1_after.png)|[板外模拟核线](R10_H1_after.png)|按 IU、IV、IW、Vdc，A 取 CH1/2/3/5，B 拟取 CH6/7/8/4，CH4 不作 Idc|

[设计取舍](08_decisions.md) · [历次复核](09_eda_review.md) · [原厂全板研究](17_R7_board.md) · [R9 底板](HW01_R9.pdf) · [R9 H1](HW01_R9_H1.pdf) · [R9 装配](37_R9_fit.md) · [R9 复核](41_R9_review.md) · [R9 BOM](42_R9_assembly.md)

## 本机工程

嘉立创 EDA 专业版入口为 D:\Project\PCB\ACU5EV-DualAxis\Carrier_R10\ACU5EV_HW01.eprj3。同级 ACU5EV_HW01_R10.zip 已独立解压重开。R9 原工程、原包、厂商资料、J16、原始导出和核查脚本均留在本机。[校验值和复核范围](49_R10_review.md)可用于追溯。

未改核心板、驱动板、单轴工程、RTL、XDC、固件或 #99。PCB、制板、制束、接板、上电、下载及实测均为 NOT_RUN。
