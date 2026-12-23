# HW-01 · ACU5EV 双轴控制底板 R6

[七页彩色原理图](HW01_R6.pdf) · [S07 逐针表](07_function_pins.md) · [电气与图面复核](15_R6_review.md) · [默认装配核对](16_R6_assembly.md) · [05 双轴样例](R6_05.png)

**Draft，仅供原理图评审。** 底板 229 件器件的针号和网络与 R5 一致。原生 ERC 未通过，9 件缺封装，X3 仍有 7 个待定脚。默认装配清单 227 个位号，BAT、R82 不贴。B 轴拟接，H1 不作制束依据。

本地工作区为 `D:\Project\PCB\ACU5EV-DualAxis`。在嘉立创 EDA 专业版打开 `Carrier_R6/ACU5EV_HW01.eprj3`，保留同级 `sch/`。完整可移植副本为 `ACU5EV_HW01_R6.zip`，解压后按上述路径打开。R5 目录、原 ZIP 和接手时的 R6 草稿快照均保存在本地。

## 06 和 H1 同尺度对照

点击预览查看整页。四张图均按 144 dpi 直接渲染，尺寸为 2397 × 1701 像素。

|页|R5 改前|R6 改后|
|---|---|---|
|06 数字接口|[![R5 JAD 按功能分列](R6_06_before.png)](R6_06_before.png)|[![R6 JAD 按 1 至 40 针排列](R6_06_after.png)](R6_06_after.png)|
|H1 板外模拟接口|[![R5 长线连接](R6_H1_before.png)](R6_H1_before.png)|[![R6 板端针序及十二个外部返回端](R6_H1_after.png)](R6_H1_after.png)|

06 可从 JAD.1 / 2 顺序查到 39 / 40，箭头指向信号接收端。右下按轴列出 CH1–8 和 J10 信号脚。H1 两端采用相同线标。例如 `B_VDC_CH4` 从 WB.5 到 J10.7，邻脚 J10.8 的空心圆表示外部返回待核。

## 全册索引

```mermaid
flowchart TD
 P["02 入口与供电"] --> X["01 核心座"]
 X <-->|X2、X3、X4| D["03 启动与调试"]
 X <-->|X4 RGMII| E["04 PS GEM3"]
 X <-->|X2 / J30| M["05 双轴驱动与反馈"]
 X <-->|X3 / J31| A["06 AN706 数字侧"]
 H["H1 板外 ADC 口"] -.->|模块 J10| A
```

02 供电至 01 及 03–06。MR 由按键到 X3.75，PS_POR_B 独立从 X3.80 到 04。05 的 B 轴为拟接，H1 是板外接线核对图。

|页码|图幅|沿信号路径读图|
|---|---|---|
|[01 核心座](HW01_R6.pdf#page=1)|A2|X1–4 对应 J29–32。奇左偶右，标题下另标安装面首脚和奇数排方向。网标外侧数字为去向页。|
|[02 供电](HW01_R6.pdf#page=2)|A3|JIN.3 经 D1、F1 至 V12。P5.5 → L1 → V5 → C7–10，反馈由 R3/R4 中点回 P5.1。TP1–5 依次测 V12、V5、V3V3、V1V8、VCCO65，TP11/12 为地。|
|[03 启动调试](HW01_R6.pdf#page=3)|A2|上半页由 X2 追四路钳位至 JT，右侧为 MODE、MR 与 BAT。下半页为 USB、UART0 和 TF。C74/C75 接 UBR.7/8，C30/C31 接 UBR.6。|
|[04 GEM3](HW01_R6.pdf#page=4)|A3|UETH.1/2、4/5、6/7、9/10 直达 JNET.2/3、4/7、5/6、8/9。JNET.10 为内部终端电容引出，15/16 是屏蔽焊脚。R44 上拉 MDIO，R34 串在 RXD1。|
|[05 双轴](R6_05.png)|A2|左 A 右 B。从 X2 追 PWM、控制至 JA/JB，再从 21/22/23/19/20 反追 QEP、ERR。各轴 Q2 共控 U2、U3，CTRL_EN 低时回读无效。|
|[06 采样](HW01_R6.pdf#page=6)|A3|X3 的 25 条数字信号至 JAD。JAD.2 取 V5，.39/40 至 V3V3 的 R82 保持不装。|
|[H1 板外](HW01_R6.pdf#page=7)|A3|IU/IV/IW/Vdc 分别对应 A 的 CH1/2/3/5、B 的 CH6/7/8/4。ADC.4、ADC.6 均不接，无 Idc。空心圆表示返回待核，不据此制束。|

## 历史版本

[R5 原图](HW01_R5.pdf) · [R5 复核](14_R5_review.md) · [R5 完整目录与旧 S07](https://github.com/kazecode666/AXU5EV/tree/d6c674fb083bb827438c5ec4677e8289217e9573/coordination/reports/hw01_dual_axis) · [R4 原图](HW01_R4.pdf)

## 03 JTAG 同尺度对照

R4 中 D2、D4、D6 下方的地符号压在下一行的 V3V3 横线上。改前分别高亮两网，确认无短接。R5 将四个下钳位支路向左错开，各自仍在原信号与 DGND 之间。两图从各自原生 PDF 按同一裁框、192 dpi 渲染。

|[R4 改前](R5_03_JTAG_before.png)|[R5 改后](R5_03_JTAG_after.png)|
|---|---|
|![R4 三处下钳位地符号与下行电源线重叠](R5_03_JTAG_before.png)|![R5 下钳位支路左移后两网分开](R5_03_JTAG_after.png)|

[画法参考](13_R4_references.md) · [R3 复核](12_R3_review.md) · [R2 电气依据](10_R2_review.md) · [R2 封装与 ERC](11_R2_checks.md)

本次未做实机试验、制束、PCB 布局布线或投板，未改固件、XDC、单轴工程或 #99。
