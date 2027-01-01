# HW-01 R4 绘图对照（试画前）

|落页|原图对读|采用与取舍|
|---|---|---|
|02|[TI LM76005 p22 图 8-2](https://www.ti.com/lit/ds/symlink/lm76005.pdf#page=22) 把 BOOT 跨回 SW，FB 取自电感后。[QEVM p4 图3-1](https://www.ti.com/lit/ug/snvu694a/snvu694a.pdf#page=4) 另有输入滤波和可选反馈。ALINX AXU5EVB-E D19 在主干下排电容与分压。|本板按 D19 对齐 SW 和输出，在上方留 BST 支路，下方闭合 FB，TP 落在输出端，不加 EVM 跳线或滤波。|
|01|BX72-251215 p2 将 Bank 34/35/13 并排，在脚边标网；JC6E80_SCH p6 按端口分段，跨页有页码；F28P650 底板 p1 左上按座对应。|四座按实际奇偶编号并排，功能入口标页码，标清逻辑图和封装 Pin 1 的区别，不移植 Bank 或交换针号。|
|03|AXU5EVB-E D4 的 JTAG 保护分列，D12 的 U21 到 J17 连续，卡检独立。BX72 p8 桥旁放去耦，[Espressif Ethernet Kit A V1.2 p4](https://dl.espressif.com/dl/schematics/SCH_ESP32-Ethernet-Kit_A_V1.2_20200528.pdf#page=4) 的 U7 USB D−/D+ 到 7/8，调试通道分组。|上排按信号列放钳位和上拉，下排两个接口链各自闭合，卡侧上拉与 CD 落到实线。USB_3V3 独立。不移植桥型号与选源。|
|04|[ST MB1364 C01 p6](https://www.st.com/resource/en/schematic_pack/mb1364-h743zi-c01_schematic.pdf#page=6) 从 U15 经磁件 U17 到 CN14，X4 就近。ALINX D7 把四对 MDI 直接接入带磁口，电源按域排在上侧。|本板按 D7 同高对脚，按对留隙，CT 在上，LED 在下。RMII 两对不能作为本板接线依据。|
|05|[TI F28379D p14、17](https://www.ti.com/lit/ug/sprui77c/sprui77c.pdf#page=17) 排针用短网名，J14 等 QEP 通道同形。28388 至尊底板 V1.1 p1 EQEP 的 U9 把阻排贴脚。J16–MBDL4 V0.3 A3 p1 用 U1/U2/U3 三排，左右接口独立，Q1/Q2 各管一组 OE。|左右两轴各三层，入口标 X2 针号，OE 与反馈串阻在本层，JA/JB 短网标。只继承构图，按 S07 的 ERR、QEP、下拉和地连接。|
|06 / H1|F28P650 p1 PWM&AD 的 J3 用紧凑奇偶针表，JC6E80 p15 把三相和检测电路连续画在同页；原厂 MBDL4 p1 将 PWM 与 ADC 分口。|底板只把数字数据、状态、控制按方向成组，39/40 和 R82 画实线。线束按实体 J10 针号画一次，返回止于开口，不把模拟电路并入底板。|

[XTP484](https://docs.amd.com/v/u/en-US/ZCU104-Schematics-XTP484) 和 [XTP469](https://docs.amd.com/v/u/en-US/ZCU106-Schematics-XTP469) 用本地原包 PDF 核对。ZCU104 Rev 1.0 p11 将 Bank 500/501/502 分组，短网名收尾，p12 将 Bank 503 的 MODE 上拉、SW6 和下拉接成一组，复位另列。ZCU106 Rev 1.0 p22 的调试桥分出供电和缓冲，p54 的 U133 与 J100 同页，检测独立引出。01 保留接口对应，03 按功能收拢模式、复位、卡检测，不套用别板电平、阻值或监督器。国标公开目录按 GB/T 6988.1-2024、4728.2/.3/.4/.5-2018 查阅，未逐条核正文。红符号、蓝网名、绿导线属项目风格。
