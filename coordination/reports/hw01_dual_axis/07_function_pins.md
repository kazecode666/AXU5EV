# S07 · R10 功能引脚与逐针电路表

## EDA 端口与实际接线边界

[01 核心座](HW01_R10.pdf#page=1) · [02 电源与风扇](HW01_R10.pdf#page=2) · [03 启动调试](HW01_R10.pdf#page=3) · [04 GEM3](HW01_R10.pdf#page=4) · [05 双轴](HW01_R10.pdf#page=5) · [06 采样](HW01_R10.pdf#page=6) · [07 许可与回读](HW01_R10.pdf#page=7) · [H1 板外](HW01_R10_H1.pdf) · [R10 复核](49_R10_review.md) · [默认装配](50_R10_assembly.md)

核心同号配合，端口名转大写，下标用下划线，例如 adc_db_i[0] → ADC_DB_I_0。A/B_F_Reset 分别为 A_F_RESET、B_F_RESET。驱动口 5 V 侧后缀 _5，输入转换器 A 侧串阻前缀网以 _BUF 结尾。电源对应 +12V=V12、+5V=V5（设定 5.10 V）、+3V3=V3V3、+1V8=V1V8、VCCO_65=VCCO65_1V2。VCCO_66 直接是 V1V8。USB_3V3 与 V3V3 分网。串口桥及 UTX 的 B 侧取 USB_3V3。V5 不与 VBUS 连接。

| 端口 | 板端或模块端视角 | 对端与标识 |
|---|---|---|
| X1…4 | 元件面 Pin 1 右下、左下、右上、左上，奇数排方向依次 ↑ → ← ↓ | 核心 J29…32 翻转配合。封装坐标另见安装面标记 |
| JIN | PJ-102AH .1 正，.2 套筒、.3 开关均接 DGND | 12 V 中心正，核实插头尺寸及电流 |
| JFAN | .1 红 V12，.2 黑 FAN_RET，黑线禁止另接地 | 原厂 AXU5EVB-E J18 对应新板 JFAN。FAN8060，12 V 两线，80 × 60 mm。候选 XH 2.50 mm，拟锁槽朝右，核原插头、极性、端压和电流 |
| JT | 插合面左上 1=TCK，右上 2=地，4/6=2.5 V VTref 只感测 | 同号调试线，键向待确认 |
| JUSB、JTF | Type-C A4/B9 与 B4/A9 取 VBUS，microSD .1 DAT2 | 调试线及 TF 卡，座壳视图须随选型确认 |
| JNET | 器件端 P1 为中心抽头 | 网线端 8P8C 与器件端编号不同，按 HR911130A 候选 |
| JA、JB | 底板插合视图左上 1=UH，红边对 1、缺口向左，奇数左列，25/26 控制地 | 各到本轴 PWM 1–26，同号线束，反面镜像。无电机功率线 |
| JAD | Samtec TSW-120-07-G-D 直公排针，俯视元件面方盘 1 左上，2 右上 | 向下的 J9 母座与 JAD 同号相接，保持首排在上仰视插孔时 1 右上。装配转 180°，方盘 1 右下，2 左下，J10 朝左。实物插深和叠高待核 |
| WA、WB、J10 | 外部接线页，WA/WB 为驱动 ADC 端，方焊盘 1=IA，模块 J10.1=ADIN1 | 线端看入与对插面镜像，按轴别和针号标识，不能把线束当作底板铜箔 |

### R10 · 接口对应

05 的 JA/JB 为竖排插合视图，首脚左上、缺口向左。[拟装配俯视图](48_R10_fit.md)中两座横放，首脚在左下，缺口朝 −Y。06 的 JAD 按标准视图标首脚左上，装配图为容纳 AN706 转 180°，首脚在右下。实际装配须用两端首脚和电源极性复核。

[装配方向、壳脚及 03/04 脚序](10_R2_review.md) · [原生端点变化](11_R2_checks.md)。R10 的 JUSB 两对地脚、S1–4 和 JTF.10–14 为 DGND。JTF.10 是卡检公共端。JT 按无键直针评审，线端仍需核向。JNET.14 接 LED1_SEL0，.12 经 R50 接 LED2_SEL1。JNET.10 为内部终端电容引出，.15/16 为屏蔽焊脚，三者均接 DGND。原图 17/18 为机械定位柱，R5 以无编号非金属化孔表示。

01 页按核心原图 K19 将 X3.32/34 与 X4.7/9/31/39/49/93/97/98 标为 NC。X3.79/81/82/85/86/87/88 仍为 TBD。核心座 121/122 为定位孔，无网络。

| 底板 JA / JB | 驱动 PWM 端 | 方向与对应 |
|---|---|---|
| 1 / 2 / 3 / 4 / 5 / 6 | 1 / 2 / 3 / 4 / 5 / 6 | → UH / UL / VH / VL / WH / WL |
| 7 / 8 / 9 | 7 / 8 / 9 | → RELCON / ENCON / F_RESET |
| 10…18、24 | 10…18、24 | 预留，底板不接 |
| 19 / 20 | 19 / 20 | ← ERRI / ERRU，U3 禁用时无效 |
| 21 / 22 / 23 | 21 / 22 / 23 | ← QEP A / B / Z |
| 25 / 26 | 25 / 26 | 控制地，不能由此指定模拟返回 |

A 轴核对本地 J16 V0.3 原生 J2 与转接图 PWM.1…26。B 轴为同定义拟接，无实物验线结论。H1 独立于底板网表、PCB 和 BOM。本表只核对信号及相邻返回端。各轴 ADC.25、26 和 J10 八个偶数端需逐端核实，未指定相互连线，禁止据此制束。

### H1 板外模拟接口 · B 轴拟接

正对驱动板 ADC 口，缺口朝左，方焊盘 1 左上。WA、WB 均为 2×13，奇左偶右。线端正视与板端镜像。模块元件面俯视 J10 为 2×8，CH1 在上，信号靠左侧板边，返回靠板心。

| WA / WB 针号 | 驱动板原脚名 | 本线束 |
|---|---|---|
| 1 / 2 / 3 | CH1_IA_ADC / CH1_IB_ADC / CH1_IC_ADC | 分别为 IU、IV、IW。两块驱动板均沿用 CH1_ 前缀 |
| 4 / 6 | IDC1_ADC / TEMP | 两轴均不接，无 Idc |
| 5 | VDC1 | 调理后的 Vdc，接 A 的 CH5 或 B 的 CH4 |
| 7–24 | NULL | 原接口空脚 |
| 25 / 26 | GND / GND | 各为独立待核端点 |

按 [AN706 2015 参考图](https://coulston.github.io/Advanced-Digital-Design/techDocs/AN706%20Schematic.pdf) J10。图内八个偶数端均接模拟地。表中逐一列出模块侧返回及驱动侧待核端点，板外通断未知。每路只接调理后信号，参考档位 ±5 V，实物 RANGE 和输入范围待证。就地观察 J10 对应焊端，不加长分支。驱动端标记按 MBDL4 说明书 PDF p10–12 和原理图 ADC 座。

| 线标 / 量纲 | 驱动口 | 模块 J10 信号 | J10 相邻返回 | 驱动返回待核 | 标定 |
|---|---|---|---|---|---|
| A_IU_CH1 / A | WA.1 | 1 | 2 | WA.25/26 | A-I |
| A_IV_CH2 / A | WA.2 | 3 | 4 | WA.25/26 | A-I |
| A_IW_CH3 / A | WA.3 | 5 | 6 | WA.25/26 | A-I |
| B_VDC_CH4 / V | WB.5 | 7 | 8 | WB.25/26 | 独立 B-V |
| A_VDC_CH5 / V | WA.5 | 9 | 10 | WA.25/26 | A-V |
| B_IU_CH6 / A | WB.1 | 11 | 12 | WB.25/26 | 独立 B-I |
| B_IV_CH7 / A | WB.2 | 13 | 14 | WB.25/26 | 独立 B-I |
| B_IW_CH8 / A | WB.3 | 15 | 16 | WB.25/26 | 独立 B-I |

[A-I、A-V 名义来源与 B 路缺项](03_sampling_protection.md)。WA.4、WB.4 均不用。每路零偏独立。MBDL4 的 ADC 与 PWM 25/26 虽同标 GND，U16 的 GND、U19 的 DGND、P2.1 的 24V−、P3.1 的 MOT_GND 名称和路径不同。图中 U16/U19/U23 涉及不同电源返回，驱动板的 R82/R83 引入 MOT_GND 到电压调理输入，不构成可短接证明。不能据此认定已隔离或可共地。


[目录](README.md) · [S01 逐针追溯](01_connector_map.md)。每行是一条电气路径，从左到右列核心、转换、底板、外设，入向信号反向读。箭头以 SoC 为准。X1～4 对应 J29～32 同号触点。PS_MIO、Bxx 为核心别名，功能列为底板网名。供电见 S02。154 个回流地及 X3.73 的备电端接地见 S01。新板位号由本稿定义，选型未定的端点按参考脚序。

## 05 · A 轴沿用 J16 的端子定义

**装配限制**　R209 下拉 UFA/B.12 的 PWM_ARM，R210 默认不装。正常复位后两轴 PWM 均禁止。[带载与准入](43_R10_pwm.md)未通过前不得装入。每轴 CTRL_ON 与整形后 ENCON、ERRI、ERRU 经 UOKA/B、UPASS 到 UFA/B.13。任一为低清本轴 PWM，不清控制 OE。UES.1/.3 接 A/B_ENCON，UEA/B.1/.3 接本轴 ERRI/U。反馈 A 电源及 C60/C69 改 V2V5。

JA/JB.19–23 按 ERRI、ERRU、QEPA、QEPB、QEPZ 排列，B 端 R211–215、R216–220 各 10 kΩ 到地，A 端在 33 Ω 后按同序 R221–225、R226–230 各 33.2 kΩ 到地。断线故障和 QEP 无效分开处理，详见[接收窗口](44_R10_domains.md)。

电源与复位共用 DRV_READY，控制和 PWM 分轴记忆。故障恢复后按 07 页先验公共许可与采样，发 CTRL_EN 新沿，核回读、反馈与 EN 后才可请求 PWM。撤 PWM_EN 仅禁本轴 UA1 或 UB1，撤 CTRL_EN 时本轴三片均高阻，ERR、QEP 回读无效，F_RESET 的驱动端有上拉。PWM 的 5 V 侧按 1–6 针各接 10 kΩ ±1% 下拉至 DGND，A 用 R84–89，B 用 R90–95。两轴使能信号由 X2 侧 1 kΩ 下拉，A 用 R62/65，B 用 R77/80。各经 10 kΩ（R61/64、R76/79）到 NPN 基极。PWM 端与 ADC 端均为 26P，禁止互插。

功能网 | 核心针 / 新座针 | 核心网 · Bank | 方向 · 电平 V | 连接或转换脚 | 新板端点 → 外设端子
---|---|---|---|---|---
A_PWM_UH | J30.28 / X2.28 | B45_L9_N · 45 | 出 · 3.3 → 5 | UA1.3 → UA1.21 | JA.1 / PWM.1 PWM1
A_PWM_UL | J30.26 / X2.26 | B45_L9_P · 45 | 出 · 3.3 → 5 | UA1.4 → UA1.20 | JA.2 / PWM.2 PWM2
A_PWM_VH | J30.31 / X2.31 | B45_L5_N · 45 | 出 · 3.3 → 5 | UA1.5 → UA1.19 | JA.3 / PWM.3 PWM3
A_PWM_VL | J30.33 / X2.33 | B45_L5_P · 45 | 出 · 3.3 → 5 | UA1.6 → UA1.18 | JA.4 / PWM.4 PWM4
A_PWM_WH | J30.40 / X2.40 | B45_L12_N · 45 | 出 · 3.3 → 5 | UA1.7 → UA1.17 | JA.5 / PWM.5 PWM5
A_PWM_WL | J30.38 / X2.38 | B45_L12_P · 45 | 出 · 3.3 → 5 | UA1.8 → UA1.16 | JA.6 / PWM.6 PWM6
A_RELCON | J30.46 / X2.46 | B45_L11_N · 45 | 出 · 3.3 → 5 | UA2.3 → UA2.21 | JA.7 / PWM.7 RELCON
A_ENCON | J30.44 / X2.44 | B45_L11_P · 45 | 出 · 3.3 → 5 | UA2.4 → UA2.20，指令另到 UES.1 | JA.8 / PWM.8 ENCON
A_F_Reset | J30.50 / X2.50 | B45_L6_N · 45 | 出 · 3.3 → 5 | UA2.5 → UA2.19 | JA.9 / PWM.9 F_Reset
A_QEPA | J30.52 / X2.52 | B45_L6_P · 45 | 入 · 2.5 ← 5 | R56 33 Ω ← UA3.3 ← UA3.21，A/B 端 R223/R213 | JA.21 / PWM.21 QEPA
A_QEPB | J30.56 / X2.56 | B46_L6_N · 46 | 入 · 2.5 ← 5 | R57 33 Ω ← UA3.4 ← UA3.20，A/B 端 R224/R214 | JA.22 / PWM.22 QEPB
A_QEPZ | J30.58 / X2.58 | B46_L6_P · 46 | 入 · 2.5 ← 5 | R58 33 Ω ← UA3.5 ← UA3.19，A/B 端 R225/R215 | JA.23 / PWM.23 QEPZ
A_ERRI | J30.62 / X2.62 | B46_L3_N · 46 | 入 · 2.5 ← 5 | R59 33 Ω ← UA3.6 ← UA3.18，A/B 端 R221/R211 | JA.19 / PWM.19 ERRI
A_ERRU | J30.64 / X2.64 | B46_L3_P · 46 | 入 · 2.5 ← 5 | R60 33 Ω ← UA3.7 ← UA3.17，A/B 端 R222/R212 | JA.20 / PWM.20 ERRU
A_PWM_EN | J30.68 / X2.68 | B46_L2_N · 46 | 出 · 3.3 | QA1.3 → 07 UINV、UFA 与 UOE.6 | UA1.22 / 板内 OE
A_CTRL_EN | J30.70 / X2.70 | B46_L2_P · 46 | 出 · 3.3 | QA2.3 → 07 UINV、UFA 与 UOE.3 | UA2.22、UA3.22 / 板内 OE

## 05 · B 轴拟接

功能网 | 核心针 / 新座针 | 核心网 · Bank | 方向 · 电平 V | 连接或转换脚 | 新板端点 → 外设端子
---|---|---|---|---|---
B_PWM_UH | J30.74 / X2.74 | B46_L4_N · 46 | 出 · 3.3 → 5 | UB1.3 → UB1.21 | JB.1 / PWM.1 PWM1
B_PWM_UL | J30.76 / X2.76 | B46_L4_P · 46 | 出 · 3.3 → 5 | UB1.4 → UB1.20 | JB.2 / PWM.2 PWM2
B_PWM_VH | J30.82 / X2.82 | B46_L12_N · 46 | 出 · 3.3 → 5 | UB1.5 → UB1.19 | JB.3 / PWM.3 PWM3
B_PWM_VL | J30.80 / X2.80 | B46_L12_P · 46 | 出 · 3.3 → 5 | UB1.6 → UB1.18 | JB.4 / PWM.4 PWM4
B_PWM_WH | J30.43 / X2.43 | B45_L4_N · 45 | 出 · 3.3 → 5 | UB1.7 → UB1.17 | JB.5 / PWM.5 PWM5
B_PWM_WL | J30.45 / X2.45 | B45_L4_P · 45 | 出 · 3.3 → 5 | UB1.8 → UB1.16 | JB.6 / PWM.6 PWM6
B_RELCON | J30.51 / X2.51 | B46_L11_N · 46 | 出 · 3.3 → 5 | UB2.3 → UB2.21 | JB.7 / PWM.7 RELCON
B_ENCON | J30.49 / X2.49 | B46_L11_P · 46 | 出 · 3.3 → 5 | UB2.4 → UB2.20，指令另到 UES.3 | JB.8 / PWM.8 ENCON
B_F_Reset | J30.55 / X2.55 | B46_L10_N · 46 | 出 · 3.3 → 5 | UB2.5 → UB2.19 | JB.9 / PWM.9 F_Reset
B_QEPA | J30.57 / X2.57 | B46_L10_P · 46 | 入 · 2.5 ← 5 | R71 33 Ω ← UB3.3 ← UB3.21，A/B 端 R228/R218 | JB.21 / PWM.21 QEPA
B_QEPB | J30.61 / X2.61 | B46_L7_N · 46 | 入 · 2.5 ← 5 | R72 33 Ω ← UB3.4 ← UB3.20，A/B 端 R229/R219 | JB.22 / PWM.22 QEPB
B_QEPZ | J30.63 / X2.63 | B46_L7_P · 46 | 入 · 2.5 ← 5 | R73 33 Ω ← UB3.5 ← UB3.19，A/B 端 R230/R220 | JB.23 / PWM.23 QEPZ
B_ERRI | J30.67 / X2.67 | B46_L9_N · 46 | 入 · 2.5 ← 5 | R74 33 Ω ← UB3.6 ← UB3.18，A/B 端 R226/R216 | JB.19 / PWM.19 ERRI
B_ERRU | J30.69 / X2.69 | B46_L9_P · 46 | 入 · 2.5 ← 5 | R75 33 Ω ← UB3.7 ← UB3.17，A/B 端 R227/R217 | JB.20 / PWM.20 ERRU
B_PWM_EN | J30.73 / X2.73 | B46_L5_N · 46 | 出 · 3.3 | QB1.3 → 07 UINV、UFB 与 UOE.11 | UB1.22 / 板内 OE
B_CTRL_EN | J30.75 / X2.75 | B46_L5_P · 46 | 出 · 3.3 | QB2.3 → 07 UINV、UFB 与 UOE.8 | UB2.22、UB3.22 / 板内 OE

## 07 · 保留的 4 个回读与偏置触点

方向以核心板为准。两对 P/N 分作四个单端 3.3 V 逻辑脚。PL_RB_BIAS 为同源偏置输出，已增加分压监控。须由 PL 主动给高并核对焊盘状态。未配置、偏置低或高阻时，三根低有效回读可能全低，此时一律无效。

端口 | 核心 / 底板 | 原网 · Bank 球 | 方向 · V | 07 路径 | 含义
---|---|---|---|---|---
DRV_RDY_N | J30.32 / X2.32 | B45_L10_P · 45 B11 | 入 · 3.3 | UIO.3 → URB.6→2，R205/R208，DRV_READY 另到 UISO.1 | 公共许可，非帧有效
PL_RB_BIAS | J30.34 / X2.34 | B45_L10_N · 45 A10 | 出 · 3.3 | R203–205 各 4.7 kΩ，R235/236 → USRB.5 | 核心域回读偏置
A_CTRL_FB_N | J30.79 / X2.79 | B46_L1_P · 46 B15 | 入 · 3.3 | UINV.6 → URB.1→7，R203/R206 | A 控制和反馈组实际 OE 命令
B_CTRL_FB_N | J30.81 / X2.81 | B46_L1_N · 46 A15 | 入 · 3.3 | UINV.12 → URB.3→5，R204/R207 | B 控制和反馈组实际 OE 命令

[判据和状态表](45_R10_control.md)要求每路独立同步。EN 全低，先确认两路 FB_N 为高。公共许可稳定后重新复位和校验 ADC。给本轴 CTRL_EN 新沿并确认对应 FB_N 高→低，待 ERR/QEP 重新同步且有效，检查故障后才允许 PWM_EN 新沿。公共许可丢失时两轴失效，旧命令、帧和位置状态不可沿用。反馈组 OE 不能代表 PWM OE、驱动板动作或继电器状态。当前 RTL、XDC 和固件尚未接入四脚。

## 06 · JAD 同号接 AN706 J9

JREF.1 接模块 J14.1 引入 VDRV，.2 接 J14.2 数字地，.3 空。禁止外部送电。UAC、UDBL、UDBH、USTAT 均 .1=V2V5，.23/.24=VDRV，.22 由 UISO.6 的 ADC_OE_N 驱动。UAC.2 高，其余 .2 低。控制和数据经 M_ 网接 JAD，方向及针序如下。R239–245 对七个控制按下表顺序偏置，CS/RD 上拉、其余下拉。R246/247 对 BUSY/FIRST，R248–263 对 DB0…15 下拉。旧程序未接回读，不能直接驱动本版。见[供电及读窗](44_R10_domains.md)。

按 [J15 原板针表](../../../hardware/axu5ev/an706/J15_MAP.csv) 核对 40 位。下表 25 条数字信号按针序列出，方向以核心为准，7 出、18 入。DB[15:0] 是共用并行数据位，CH1–8 是模拟通道，二者无逐位对应关系。

| JAD / J9 同号脚 | 底板处理 |
|---|---|
| 1、37、38 | DGND |
| 2 | V5，C72 10 µF 和 C73 100 nF 并联至 DGND |
| 11、13、14、31–36 | 模块接口表留空，底板 NC |
| 39、40 | 同接 D3V3_MOD，仅经 R82 至 V3V3，默认不贴。模块稳压输出与 VDRIVE 关系见复核记录 |

功能网 | 核心针 / 新座针 | 核心网 · Bank | 方向 · 电平 V | 连接或转换脚 | 新板端点 → 外设端子
---|---|---|---|---|---
adc_os_o[1] | J31.67 / X3.67 | B43_L2_N · 43 | 出 · 3.3 → VDRV | UAC.3 → UAC.21 → M_OS1 | JAD.3 / J9.3 OS1
adc_os_o[0] | J31.69 / X3.69 | B43_L2_P · 43 | 出 · 3.3 → VDRV | UAC.4 → UAC.20 → M_OS0 | JAD.4 / J9.4 OS0
adc_convst_o | J31.63 / X3.63 | B44_L8_N · 44 | 出 · 3.3 → VDRV | UAC.5 → UAC.19 → M_CONVST | JAD.5 / J9.5 CONVSTAB
adc_os_o[2] | J31.61 / X3.61 | B44_L8_P · 44 | 出 · 3.3 → VDRV | UAC.6 → UAC.18 → M_OS2 | JAD.6 / J9.6 OS2
adc_rd_n_o | J31.55 / X3.55 | B44_L9_N · 44 | 出 · 3.3 → VDRV | UAC.7 → UAC.17 → M_RD_N | JAD.7 / J9.7 RD
adc_reset_o | J31.57 / X3.57 | B44_L9_P · 44 | 出 · 3.3 → VDRV | UAC.8 → UAC.16 → M_RESET | JAD.8 / J9.8 RESET
adc_busy_i | J31.49 / X3.49 | B44_L11_N · 44 | 入 · 2.5 ← VDRV | USTAT.3 ← USTAT.21 ← M_BUSY | JAD.9 / J9.9 BUSY
adc_cs_n_o | J31.51 / X3.51 | B44_L11_P · 44 | 出 · 3.3 → VDRV | UAC.9 → UAC.15 → M_CS_N | JAD.10 / J9.10 CS
adc_first_i | J31.45 / X3.45 | B43_L10_P · 43 | 入 · 2.5 ← VDRV | USTAT.4 ← USTAT.20 ← M_FIRST | JAD.12 / J9.12 FIRSTDATA
adc_db_i[0] | J31.33 / X3.33 | B44_L3_N · 44 | 入 · 2.5 ← VDRV | UDBL.3 ← UDBL.21 ← M_DB0 | JAD.15 / J9.15 DB0
adc_db_i[1] | J31.31 / X3.31 | B44_L3_P · 44 | 入 · 2.5 ← VDRV | UDBL.4 ← UDBL.20 ← M_DB1 | JAD.16 / J9.16 DB1
adc_db_i[2] | J31.27 / X3.27 | B44_L12_N · 44 | 入 · 2.5 ← VDRV | UDBL.5 ← UDBL.19 ← M_DB2 | JAD.17 / J9.17 DB2
adc_db_i[3] | J31.25 / X3.25 | B44_L12_P · 44 | 入 · 2.5 ← VDRV | UDBL.6 ← UDBL.18 ← M_DB3 | JAD.18 / J9.18 DB3
adc_db_i[4] | J31.21 / X3.21 | B44_L1_N · 44 | 入 · 2.5 ← VDRV | UDBL.7 ← UDBL.17 ← M_DB4 | JAD.19 / J9.19 DB4
adc_db_i[5] | J31.19 / X3.19 | B44_L1_P · 44 | 入 · 2.5 ← VDRV | UDBL.8 ← UDBL.16 ← M_DB5 | JAD.20 / J9.20 DB5
adc_db_i[6] | J31.15 / X3.15 | B44_L5_N · 44 | 入 · 2.5 ← VDRV | UDBL.9 ← UDBL.15 ← M_DB6 | JAD.21 / J9.21 DB6
adc_db_i[7] | J31.13 / X3.13 | B44_L5_P · 44 | 入 · 2.5 ← VDRV | UDBL.10 ← UDBL.14 ← M_DB7 | JAD.22 / J9.22 DB7
adc_db_i[8] | J31.9 / X3.9 | B44_L6_N · 44 | 入 · 2.5 ← VDRV | UDBH.3 ← UDBH.21 ← M_DB8 | JAD.23 / J9.23 DB8
adc_db_i[9] | J31.7 / X3.7 | B44_L6_P · 44 | 入 · 2.5 ← VDRV | UDBH.4 ← UDBH.20 ← M_DB9 | JAD.24 / J9.24 DB9
adc_db_i[10] | J31.3 / X3.3 | B44_L10_N · 44 | 入 · 2.5 ← VDRV | UDBH.5 ← UDBH.19 ← M_DB10 | JAD.25 / J9.25 DB10
adc_db_i[11] | J31.1 / X3.1 | B44_L10_P · 44 | 入 · 2.5 ← VDRV | UDBH.6 ← UDBH.18 ← M_DB11 | JAD.26 / J9.26 DB11
adc_db_i[12] | J31.28 / X3.28 | B44_L2_N · 44 | 入 · 2.5 ← VDRV | UDBH.7 ← UDBH.17 ← M_DB12 | JAD.27 / J9.27 DB12
adc_db_i[13] | J31.26 / X3.26 | B44_L2_P · 44 | 入 · 2.5 ← VDRV | UDBH.8 ← UDBH.16 ← M_DB13 | JAD.28 / J9.28 DB13
adc_db_i[14] | J31.20 / X3.20 | B43_L8_N · 43 | 入 · 2.5 ← VDRV | UDBH.9 ← UDBH.15 ← M_DB14 | JAD.29 / J9.29 DB14
adc_db_i[15] | J31.22 / X3.22 | B43_L8_P · 43 | 入 · 2.5 ← VDRV | UDBH.10 ← UDBH.14 ← M_DB15 | JAD.30 / J9.30 DB15

## 02 · 风扇、复位分配与固定接地

对照 [R9 原表](https://github.com/kazecode666/AXU5EV/blob/390f9bc2aa8e5587f8ffe809abaa3235d29762d4/coordination/reports/hw01_dual_axis/07_function_pins.md)，95 条映射不变，包括 R9 增加的四个回读和偏置脚。按 AXU5EVB-E 原厂 J18 核新板 JFAN，低、高阻或硬复位时预期运行，不保证调速。X3.73 作为固定接地单列，详见 [480 针主表](01_connector_map.md)。X3.73 直达核心 K2 U3.Y18 的 VCC_PSBATT，底板直接接 DGND。X3.75 是独立的 MR，不能直接与该地脚短接。

功能网 | 核心针 / 新座针 | 核心网 · Bank | 方向 · 电平 V | 连接或转换脚 | 新板端点 → 外设端子
---|---|---|---|---|---
FAN_PWM | J31.38 / X3.38 | B43_L9_P · 43 AA11 | 出 · 3.3 | UBF.3→4 → UAND.1，与 .2 同高才停 | UAND.4 → R122 → QN → QF → JFAN.2
PS_POR_B | J31.80 / X3.80 | PS_POR_B · 503 | 出 · 核心上拉 3.3 | U87.27 → UBF.1→6，R120 下拉输入 | POR_BUF → UAND.2、UIO.2、UISO.3

## 03 · 启动、调试与卡座

[USD 单卡 20 球方案](45_R10_control.md)的 A2、B3 分别为 V1V8、V3V3，C2/C3 地，E3 接 TF_EN。VCCO_OK 到 USTF.3，USTF.5 检测 V1V8，.1 经 UBTF 驱动 E3。R27/R164 分别下拉两侧时钟，R30/R31 为卡端 DAT3、CMD 上拉。

JT_OE_N 由 UISO.4 驱动，R237 上拉。D2/4/6/8 接地保护，D3 由 V2V5 向 JT_PULL 单向供电，D5/7/9 移除。MR 由 R25 10 kΩ 上拉、R139 95.3 kΩ 下拉，按下 KEY 经 R140 100 Ω 到地。PS_POR_B 由核心输出。JUSB 的 A6/B6 同接 DP → UBR.4，A7/B7 同接 DM → UBR.5。A5/B5 经 R130/131 各 5.1 kΩ 到地，A8/B8 不接。UUSB.1 取 VBUS，.5 输出 USB_3V3 到 UBR.6/.7 及 UTX.7，UBR.8 取 R132/R133 分压。UTX.6 改由 IO_RUN 经 R137、R138 分压使能。MODE、JT 和 VTref 与核心 503 分源，详见[反灌检查](44_R10_domains.md)。见 [Type-C 引脚及供电状态](21_R7_usb.md)。

功能网 | 核心针 / 新座针 | 核心网 · Bank | 方向 · 电平 V | 连接或转换脚 | 新板端点 → 外设端子
---|---|---|---|---|---
FPGA_TDI | J30.2 / X2.2 | FPGA_TDI · 503 | 入 · 2.5 → 503 | UJT.9→8，R16、D8 | JT.9 / 调试线 9
FPGA_TCK | J30.4 / X2.4 | FPGA_TCK · 503 | 入 · 2.5 → 503 | UJT.2→3，R13、D2 | JT.1 / 调试线 1
FPGA_TDO | J30.8 / X2.8 | FPGA_TDO · 503 | 出 · 3.3 → 2.5 | UJT.12→11，R14、D4 | JT.3 / 调试线 3
FPGA_TMS | J30.10 / X2.10 | FPGA_TMS · 503 | 入 · 2.5 → 503 | UJT.5→6，R15、D6 | JT.5 / 调试线 5
PS_MODE0 | J32.13 / X4.13 | PS_MODE0 · 503 | 入 · 2.5 → 503 | R23 2.2 kΩ 至 V2V5，R24 220 Ω 至地 | SW1.4↔5 / 串阻至地
PS_MODE1 | J32.15 / X4.15 | PS_MODE1 · 503 | 入 · 2.5 → 503 | R21 2.2 kΩ 至 V2V5，R22 220 Ω 至地 | SW1.3↔6 / 串阻至地
PS_MODE2 | J32.19 / X4.19 | PS_MODE2 · 503 | 入 · 2.5 → 503 | R19 2.2 kΩ 至 V2V5，R20 220 Ω 至地 | SW1.2↔7 / 串阻至地
PS_MODE3 | J32.21 / X4.21 | PS_MODE3 · 503 | 入 · 2.5 → 503 | R17 2.2 kΩ 至 V2V5，R18 220 Ω 至地 | SW1.1↔8 / 串阻至地
MR | J31.75 / X3.75 | MR · PMIC | 入 · 3.3 | U87.13 | KEY.3/4 / 按键，.1/2 经 R140 接地
PS_UART0_TX | J32.86 / X4.86 | PS_MIO43 · 501 | 出 · 1.8 → 3.3 | UTX.5 → 8 | UBR.25 / Type-C 数据桥 RX
PS_UART0_RX | J32.92 / X4.92 | PS_MIO42 · 501 | 入 · 1.8 ← 3.3 | R136 330 Ω ← UTX.4 ← 1 | UBR.26 / Type-C 数据桥 TX
SD_D0 | J32.73 / X4.73 | PS_MIO46 · 501 | 双向 · 1.8 ↔ 3.3 | USD.D1↔D4 | JTF.7 / 卡座 D0
SD_D1 | J32.61 / X4.61 | PS_MIO47 · 501 | 双向 · 1.8 ↔ 3.3 | USD.E1↔E4 | JTF.8 / 卡座 D1
SD_D2 | J32.63 / X4.63 | PS_MIO48 · 501 | 双向 · 1.8 ↔ 3.3 | USD.A1↔A4 | JTF.1 / 卡座 D2
SD_D3 | J32.79 / X4.79 | PS_MIO49 · 501 | 双向 · 1.8 ↔ 3.3 | USD.B1↔B4 | JTF.2 / 卡座 D3
SD_CMD | J32.75 / X4.75 | PS_MIO50 · 501 | 双向 · 1.8 ↔ 3.3 | USD.C1↔C4 | JTF.3 / 卡座 CMD
SD_CLK | J32.88 / X4.88 | PS_MIO51 · 501 | 出 · 1.8 → 3.3 | USD.D2→D3 | JTF.5 / 卡座 CLK
SD_CD | J32.57 / X4.57 | PS_MIO45 · 501 | 入 · 1.8 | R28 330Ω、R29 10k 上拉 | JTF.9 / 卡座 CD

## 04 · MAC 到板载 PHY

USPHY.3 取 IO_RUN，.5 监视 PHY_IO18，.1 由 R46 14.7 kΩ 上拉至 V3V3，经 R180/R181 分压，UFRST.2→4 同域推挽驱动 UETH.12。详见[复位、绑带及时序](45_R10_control.md)。

功能网 | 核心针 / 新座针 | 核心网 · Bank | 方向 · 电平 V | 连接或转换脚 | 新板端点 → 外设端子
---|---|---|---|---|---
PHY1_TXD0 | J32.50 / X4.50 | PS_MIO65 · 502 | 出 · 1.8 | 直连 | UETH.18 / PHY TXD0
PHY1_TXD1 | J32.52 / X4.52 | PS_MIO66 · 502 | 出 · 1.8 | 直连 | UETH.17 / PHY TXD1
PHY1_TXD2 | J32.56 / X4.56 | PS_MIO67 · 502 | 出 · 1.8 | 直连 | UETH.16 / PHY TXD2
PHY1_TXD3 | J32.58 / X4.58 | PS_MIO68 · 502 | 出 · 1.8 | 直连 | UETH.15 / PHY TXD3
PHY1_TXCK | J32.62 / X4.62 | PS_MIO64 · 502 | 出 · 1.8 | 直连 | UETH.20 / PHY TXCK
PHY1_TXCTL | J32.64 / X4.64 | PS_MIO69 · 502 | 出 · 1.8 | 直连 | UETH.19 / PHY TXCTL
PHY1_RXD0 | J32.76 / X4.76 | PS_MIO71 · 502 | 入 · 1.8 | R35 串联 | UETH.25 / PHY RXD0
PHY1_RXD1 | J32.74 / X4.74 | PS_MIO72 · 502 | 入 · 1.8 | R34 串联至 RX1_TXDLY | UETH.24 / PHY RXD1
PHY1_RXD2 | J32.70 / X4.70 | PS_MIO73 · 502 | 入 · 1.8 | R33 串联 | UETH.23 / PHY RXD2
PHY1_RXD3 | J32.68 / X4.68 | PS_MIO74 · 502 | 入 · 1.8 | R32 串联 | UETH.22 / PHY RXD3
PHY1_RXCK | J32.82 / X4.82 | PS_MIO70 · 502 | 入 · 1.8 | R37 串联 | UETH.27 / PHY RXCK
PHY1_RXCTL | J32.80 / X4.80 | PS_MIO75 · 502 | 入 · 1.8 | R36 串联 | UETH.26 / PHY RXCTL
PHY1_MDC | J32.37 / X4.37 | PS_MIO76 · 502 | 出 · 1.8 | 直连 | UETH.13 / PHY MDC
PHY1_MDIO | J32.33 / X4.33 | PS_MIO77 · 502 | 双向 · 1.8 | R44 上拉至 PHY_IO18 | UETH.14 / PHY MDIO
