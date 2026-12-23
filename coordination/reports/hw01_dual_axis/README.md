# HW-01 · ACU5EV 双轴控制底板 R5

[七页彩色原理图](HW01_R5.pdf) · [S07 功能逐针表](07_function_pins.md) · [电气复核与剩余问题](14_R5_review.md) · [R4 原图](HW01_R4.pdf) · [R4 核对记录](https://github.com/kazecode666/AXU5EV/blob/70d0f4a684d3d7bc600c7d6ee0a178ae93e96b0e/coordination/reports/hw01_dual_axis/README.md)

**Draft，仅供原理图评审。ERC 未通过。** R5 有 229 件器件、210 个网络和 1,012 个有网端点。9 件仍缺封装，X3 有 7 个未定义脚。供电时序、驱动端偏置和模拟返回仍需实物复核。

本地工作区为 `D:\Project\PCB\ACU5EV-DualAxis`。打开 `Carrier_R5/ACU5EV_HW01.eprj3`，保留同目录 `sch/`。可移植副本为 `ACU5EV_HW01_R5.zip`。R4 目录和压缩包原样保留。本次原生工程、网表、ERC、检查脚本和参考图只存本地。

## 读图与预览

沿用 R4 页序，默认彩色 PDF 直接由原生工程导出。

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
|[01 核心座](HW01_R5.pdf#page=1)|A2|X1–4 对应 J29–32。奇左偶右，标题下另标安装面首脚和奇数排方向。网标外侧数字为去向页。|
|[02 供电](R5_02.png)|A3|JIN.3 经 D1、F1 至 V12。P5.5 → L1 → V5 → C7–10，反馈由 R3/R4 中点回 P5.1。TP1–5 依次测 V12、V5、V3V3、V1V8、VCCO65，TP11/12 为地。|
|[03 启动调试](HW01_R5.pdf#page=3)|A2|上半页由 X2 追四路钳位至 JT，右侧为 MODE、MR 与 BAT。下半页为 USB、UART0 和 TF。C74/C75 接 UBR.7/8，C30/C31 接 UBR.6。|
|[04 GEM3](R5_04.png)|A3|UETH.1/2、4/5、6/7、9/10 直达 JNET.2/3、4/7、5/6、8/9。JNET.10 为内部终端电容引出，15/16 是屏蔽焊脚。R44 上拉 MDIO，R34 串在 RXD1。|
|[05 双轴](R5_05.png)|A2|左 A 右 B。从 X2 追 PWM、控制至 JA/JB，再从 21/22/23/19/20 反追 QEP、ERR。各轴 Q2 共控 U2、U3，CTRL_EN 低时回读无效。|
|[06 采样](HW01_R5.pdf#page=6)|A3|X3 的 25 条数字信号至 JAD。JAD.2 取 V5，.39/40 至 V3V3 的 R82 保持不装。|
|[H1 板外](HW01_R5.pdf#page=7)|A3|IU/IV/IW/Vdc 分别对应 A 的 CH1/2/3/5、B 的 CH6/7/8/4。ADC.4 均不接，无 Idc。空心圆表示返回待核，不据此制束。|

## 03 JTAG 同尺度对照

R4 中 D2、D4、D6 下方的地符号压在下一行的 V3V3 横线上。改前分别高亮两网，确认无短接。R5 将四个下钳位支路向左错开，各自仍在原信号与 DGND 之间。两图从各自原生 PDF 按同一裁框、192 dpi 渲染。

|[R4 改前](R5_03_JTAG_before.png)|[R5 改后](R5_03_JTAG_after.png)|
|---|---|
|![R4 三处下钳位地符号与下行电源线重叠](R5_03_JTAG_before.png)|![R5 下钳位支路左移后两网分开](R5_03_JTAG_after.png)|

[画法参考](13_R4_references.md) · [R3 复核](12_R3_review.md) · [R2 电气依据](10_R2_review.md) · [R2 封装与 ERC](11_R2_checks.md)

本次未做实机试验、制束、PCB 布局布线或投板，未改固件、XDC、单轴工程或 #99。
