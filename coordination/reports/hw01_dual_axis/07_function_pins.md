# S07 · R5 功能引脚与逐针电路表

## EDA 端口与实际接线边界

[01 核心座](HW01_R5.pdf#page=1) · [03 启动调试](HW01_R5.pdf#page=3) · [04 GEM3](HW01_R5.pdf#page=4) · [05 双轴](HW01_R5.pdf#page=5) · [06 采样](HW01_R5.pdf#page=6) · [H1 板外](HW01_R5.pdf#page=7) · [R5 复核](14_R5_review.md)

核心同号配合，端口名转大写，下标用下划线，例如 adc_db_i[0] → ADC_DB_I_0。A/B_F_Reset 分别为 A_F_RESET、B_F_RESET。驱动口 5 V 侧后缀 _5，输入转换器 A 侧串阻前缀网以 _BUF 结尾。电源对应 +12V=V12、+5V=V5、+3V3=V3V3、+1V8=V1V8、VCCO_65=VCCO65_1V2。VCCO_66 直接是 V1V8。USB_3V3 与 V3V3 分网。原厂底板第 7 页的 D9 在新图为 D10。

| 端口 | 板端或模块端视角 | 对端与标识 |
|---|---|---|
| X1…4 | 元件面 Pin 1 右下、左下、右上、左上，奇数排方向依次 ↑ → ← ↓ | 核心 J29…32 翻转配合。封装坐标另见安装面标记 |
| JIN | 按 D19 焊端 .3 正，.1 套筒、.2 开关均接 DGND | 12 V 插头，极性及插合尺寸待核 |
| JT | 插合面左上 1=TCK，右上 2=地，4/6=VTref | 同号调试线，键向待确认 |
| JUSB、JTF | Mini-B .1 VBUS，microSD .1 DAT2 | 调试线及 TF 卡，座壳视图须随选型确认 |
| JNET | 器件端 P1 为中心抽头 | 网线端 8P8C 与器件端编号不同，按 HR911130A 候选 |
| JA、JB | 底板插合视图左上 1=UH，奇数左列，25/26 控制地 | 各到同轴 PWM 1–26，同号线束，反面镜像。无电机功率线 |
| JAD | 1=DGND，2=V5，按首脚标记同号配模块 J9 | R82 为 39/40 至 V3V3 的选装位，R5 维持 DNP，实际工作条件待定 |
| WA、WB、J10 | 外部接线页，WA/WB 为驱动 ADC 端，方焊盘 1=IA，模块 J10.1=ADIN1 | 线端看入与对插面镜像，按轴别和针号标识，不能把线束当作底板铜箔 |

### R5 · 接口对应

[装配方向、壳脚及 03/04 脚序](10_R2_review.md) · [原生端点变化](11_R2_checks.md)。JUSB.6…9 和 JTF.10…13 为 DGND。JT 按无键直针评审，线端仍需核向。JNET.14 接 LED1，.12 经 R50 接 LED2。JNET.10 为内部终端电容引出，.15/16 为屏蔽焊脚，三者均接 DGND。原图 17/18 为机械定位柱，R5 以无编号非金属化孔表示。

01 页按核心原图 K19 将 X3.32/34 与 X4.7/9/31/39/49/93/97/98 标为 NC。X3.79/81/82/85/86/87/88 仍为 TBD。核心座 121/122 为定位孔，无网络。

| 底板 JA / JB | 驱动 PWM 端 | 方向与对应 |
|---|---|---|
| 1 / 2 / 3 / 4 / 5 / 6 | 1 / 2 / 3 / 4 / 5 / 6 | → UH / UL / VH / VL / WH / WL |
| 7 / 8 / 9 | 7 / 8 / 9 | → RELCON / ENCON / F_RESET |
| 10…18、24 | 10…18、24 | 预留，底板不接 |
| 19 / 20 | 19 / 20 | ← ERRI / ERRU，U3 禁用时无效 |
| 21 / 22 / 23 | 21 / 22 / 23 | ← QEP A / B / Z |
| 25 / 26 | 25 / 26 | 控制地，不能由此指定模拟返回 |

A 轴核对本地 J16 V0.3 原生 J2 与转接图 PWM.1…26。B 轴为同定义拟接，无实物验线结论。H1 独立于底板网表和 BOM。每一路的返回候选表示 ADC.25 或 26 到该行偶数端子之间的物理线尚未确认，禁止同时短接作推定。

### H1 外部线束 · 信号已配，返回针为候选

按 [AN706 2015 参考图](https://coulston.github.io/Advanced-Digital-Design/techDocs/AN706%20Schematic.pdf) J10。偶数返回只是模块参考，表列不表示已经与驱动 25/26 导通。每路只接调理后信号，参考档位 ±5 V，实物 RANGE 和输入范围待证。就地观察 J10 对应焊端，不加长分支。驱动端标记按 MBDL4 说明书 PDF p10–12 和原理图 ADC 座。

| 线标 / 量纲 | 驱动口 | 模块 J10 信号 | J10 返回候选 | 驱动返回候选 | 标定 |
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


[目录](README.md) · [S01 逐针追溯](01_connector_map.md)。每行是一条电气路径，从左到右列核心、转换、底板、外设，入向信号反向读。箭头以 SoC 为准。X1～4 对应 J29～32 同号触点。PS_MIO、Bxx 为核心别名，功能列为底板网名。供电与 154 个地脚分别按 S02 和 S01。新板位号由本稿定义，选型未定的端点按参考脚序。

## 05 · A 轴沿用 J16 的端子定义

两轴 PWM_EN 独立控制本轴 U1。CTRL_EN 低时本轴 U2/U3 高阻，ERR、QEP 回读无效，F_RESET 的驱动端有上拉。PWM 的 5 V 侧按 1–6 针依次接 10 kΩ 下拉至 DGND，A 用 R84–89，B 用 R90–95。

功能网 | 核心针 / 新座针 | 核心网 · Bank | 方向 · 电平 V | 连接或转换脚 | 新板端点 → 外设端子
---|---|---|---|---|---
A_PWM_UH | J30.28 / X2.28 | B45_L9_N · 45 | 出 · 3.3 → 5 | UA1.3 → UA1.21 | JA.1 / PWM.1 PWM1
A_PWM_UL | J30.26 / X2.26 | B45_L9_P · 45 | 出 · 3.3 → 5 | UA1.4 → UA1.20 | JA.2 / PWM.2 PWM2
A_PWM_VH | J30.31 / X2.31 | B45_L5_N · 45 | 出 · 3.3 → 5 | UA1.5 → UA1.19 | JA.3 / PWM.3 PWM3
A_PWM_VL | J30.33 / X2.33 | B45_L5_P · 45 | 出 · 3.3 → 5 | UA1.6 → UA1.18 | JA.4 / PWM.4 PWM4
A_PWM_WH | J30.40 / X2.40 | B45_L12_N · 45 | 出 · 3.3 → 5 | UA1.7 → UA1.17 | JA.5 / PWM.5 PWM5
A_PWM_WL | J30.38 / X2.38 | B45_L12_P · 45 | 出 · 3.3 → 5 | UA1.8 → UA1.16 | JA.6 / PWM.6 PWM6
A_RELCON | J30.46 / X2.46 | B45_L11_N · 45 | 出 · 3.3 → 5 | UA2.3 → UA2.21 | JA.7 / PWM.7 RELCON
A_ENCON | J30.44 / X2.44 | B45_L11_P · 45 | 出 · 3.3 → 5 | UA2.4 → UA2.20 | JA.8 / PWM.8 ENCON
A_F_Reset | J30.50 / X2.50 | B45_L6_N · 45 | 出 · 3.3 → 5 | UA2.5 → UA2.19 | JA.9 / PWM.9 F_Reset
A_QEPA | J30.52 / X2.52 | B45_L6_P · 45 | 入 · 3.3 ← 5 | R56 33 Ω ← UA3.3 ← UA3.21 | JA.21 / PWM.21 QEPA
A_QEPB | J30.56 / X2.56 | B46_L6_N · 46 | 入 · 3.3 ← 5 | R57 33 Ω ← UA3.4 ← UA3.20 | JA.22 / PWM.22 QEPB
A_QEPZ | J30.58 / X2.58 | B46_L6_P · 46 | 入 · 3.3 ← 5 | R58 33 Ω ← UA3.5 ← UA3.19 | JA.23 / PWM.23 QEPZ
A_ERRI | J30.62 / X2.62 | B46_L3_N · 46 | 入 · 3.3 ← 5 | R59 33 Ω ← UA3.6 ← UA3.18 | JA.19 / PWM.19 ERRI
A_ERRU | J30.64 / X2.64 | B46_L3_P · 46 | 入 · 3.3 ← 5 | R60 33 Ω ← UA3.7 ← UA3.17 | JA.20 / PWM.20 ERRU
A_PWM_EN | J30.68 / X2.68 | B46_L2_N · 46 | 出 · 3.3 | QA1.B → C 反相 | UA1.22 / 板内 OE
A_CTRL_EN | J30.70 / X2.70 | B46_L2_P · 46 | 出 · 3.3 | QA2.B → C 反相 | UA2.22、UA3.22 / 板内 OE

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
B_ENCON | J30.49 / X2.49 | B46_L11_P · 46 | 出 · 3.3 → 5 | UB2.4 → UB2.20 | JB.8 / PWM.8 ENCON
B_F_Reset | J30.55 / X2.55 | B46_L10_N · 46 | 出 · 3.3 → 5 | UB2.5 → UB2.19 | JB.9 / PWM.9 F_Reset
B_QEPA | J30.57 / X2.57 | B46_L10_P · 46 | 入 · 3.3 ← 5 | R71 33 Ω ← UB3.3 ← UB3.21 | JB.21 / PWM.21 QEPA
B_QEPB | J30.61 / X2.61 | B46_L7_N · 46 | 入 · 3.3 ← 5 | R72 33 Ω ← UB3.4 ← UB3.20 | JB.22 / PWM.22 QEPB
B_QEPZ | J30.63 / X2.63 | B46_L7_P · 46 | 入 · 3.3 ← 5 | R73 33 Ω ← UB3.5 ← UB3.19 | JB.23 / PWM.23 QEPZ
B_ERRI | J30.67 / X2.67 | B46_L9_N · 46 | 入 · 3.3 ← 5 | R74 33 Ω ← UB3.6 ← UB3.18 | JB.19 / PWM.19 ERRI
B_ERRU | J30.69 / X2.69 | B46_L9_P · 46 | 入 · 3.3 ← 5 | R75 33 Ω ← UB3.7 ← UB3.17 | JB.20 / PWM.20 ERRU
B_PWM_EN | J30.73 / X2.73 | B46_L5_N · 46 | 出 · 3.3 | QB1.B → C 反相 | UB1.22 / 板内 OE
B_CTRL_EN | J30.75 / X2.75 | B46_L5_P · 46 | 出 · 3.3 | QB2.B → C 反相 | UB2.22、UB3.22 / 板内 OE

## 06 · JAD 同号接 AN706 J9

功能网 | 核心针 / 新座针 | 核心网 · Bank | 方向 · 电平 V | 连接或转换脚 | 新板端点 → 外设端子
---|---|---|---|---|---
adc_os_o[1] | J31.67 / X3.67 | B43_L2_N · 43 | 出 · 3.3 | 直连 | JAD.3 / J9.3 OS1
adc_os_o[0] | J31.69 / X3.69 | B43_L2_P · 43 | 出 · 3.3 | 直连 | JAD.4 / J9.4 OS0
adc_convst_o | J31.63 / X3.63 | B44_L8_N · 44 | 出 · 3.3 | 直连 | JAD.5 / J9.5 CONVSTAB
adc_os_o[2] | J31.61 / X3.61 | B44_L8_P · 44 | 出 · 3.3 | 直连 | JAD.6 / J9.6 OS2
adc_rd_n_o | J31.55 / X3.55 | B44_L9_N · 44 | 出 · 3.3 | 直连 | JAD.7 / J9.7 RD
adc_reset_o | J31.57 / X3.57 | B44_L9_P · 44 | 出 · 3.3 | 直连 | JAD.8 / J9.8 RESET
adc_busy_i | J31.49 / X3.49 | B44_L11_N · 44 | 入 · 3.3 | 直连 | JAD.9 / J9.9 BUSY
adc_cs_n_o | J31.51 / X3.51 | B44_L11_P · 44 | 出 · 3.3 | 直连 | JAD.10 / J9.10 CS
adc_first_i | J31.45 / X3.45 | B43_L10_P · 43 | 入 · 3.3 | 直连 | JAD.12 / J9.12 FIRSTDATA
adc_db_i[0] | J31.33 / X3.33 | B44_L3_N · 44 | 入 · 3.3 | 直连 | JAD.15 / J9.15 DB0
adc_db_i[1] | J31.31 / X3.31 | B44_L3_P · 44 | 入 · 3.3 | 直连 | JAD.16 / J9.16 DB1
adc_db_i[2] | J31.27 / X3.27 | B44_L12_N · 44 | 入 · 3.3 | 直连 | JAD.17 / J9.17 DB2
adc_db_i[3] | J31.25 / X3.25 | B44_L12_P · 44 | 入 · 3.3 | 直连 | JAD.18 / J9.18 DB3
adc_db_i[4] | J31.21 / X3.21 | B44_L1_N · 44 | 入 · 3.3 | 直连 | JAD.19 / J9.19 DB4
adc_db_i[5] | J31.19 / X3.19 | B44_L1_P · 44 | 入 · 3.3 | 直连 | JAD.20 / J9.20 DB5
adc_db_i[6] | J31.15 / X3.15 | B44_L5_N · 44 | 入 · 3.3 | 直连 | JAD.21 / J9.21 DB6
adc_db_i[7] | J31.13 / X3.13 | B44_L5_P · 44 | 入 · 3.3 | 直连 | JAD.22 / J9.22 DB7
adc_db_i[8] | J31.9 / X3.9 | B44_L6_N · 44 | 入 · 3.3 | 直连 | JAD.23 / J9.23 DB8
adc_db_i[9] | J31.7 / X3.7 | B44_L6_P · 44 | 入 · 3.3 | 直连 | JAD.24 / J9.24 DB9
adc_db_i[10] | J31.3 / X3.3 | B44_L10_N · 44 | 入 · 3.3 | 直连 | JAD.25 / J9.25 DB10
adc_db_i[11] | J31.1 / X3.1 | B44_L10_P · 44 | 入 · 3.3 | 直连 | JAD.26 / J9.26 DB11
adc_db_i[12] | J31.28 / X3.28 | B44_L2_N · 44 | 入 · 3.3 | 直连 | JAD.27 / J9.27 DB12
adc_db_i[13] | J31.26 / X3.26 | B44_L2_P · 44 | 入 · 3.3 | 直连 | JAD.28 / J9.28 DB13
adc_db_i[14] | J31.20 / X3.20 | B43_L8_N · 43 | 入 · 3.3 | 直连 | JAD.29 / J9.29 DB14
adc_db_i[15] | J31.22 / X3.22 | B43_L8_P · 43 | 入 · 3.3 | 直连 | JAD.30 / J9.30 DB15

## 03 · 启动、调试与卡座

MR 按键到 X3.75。PS_POR_B 独立，从 01 的 X3.80 到 04 的 D10。JUSB.1 和 UBR.7/8 同属 VBUS，C74、C75 就近去耦。C30、C31 保留在 UBR.6 的 USB_3V3 侧。

功能网 | 核心针 / 新座针 | 核心网 · Bank | 方向 · 电平 V | 连接或转换脚 | 新板端点 → 外设端子
---|---|---|---|---|---
FPGA_TDI | J30.2 / X2.2 | FPGA_TDI · 503 | 入 · 3.3 | 上拉、钳位 | JT.9 / 调试线 9
FPGA_TCK | J30.4 / X2.4 | FPGA_TCK · 503 | 入 · 3.3 | 上拉、钳位 | JT.1 / 调试线 1
FPGA_TDO | J30.8 / X2.8 | FPGA_TDO · 503 | 出 · 3.3 | 上拉、钳位 | JT.3 / 调试线 3
FPGA_TMS | J30.10 / X2.10 | FPGA_TMS · 503 | 入 · 3.3 | 上拉、钳位 | JT.5 / 调试线 5
PS_MODE0 | J32.13 / X4.13 | PS_MODE0 · 503 | 入 · 3.3 | 独立上拉 | SW1.4↔5 / 串阻至地
PS_MODE1 | J32.15 / X4.15 | PS_MODE1 · 503 | 入 · 3.3 | 独立上拉 | SW1.3↔6 / 串阻至地
PS_MODE2 | J32.19 / X4.19 | PS_MODE2 · 503 | 入 · 3.3 | 独立上拉 | SW1.2↔7 / 串阻至地
PS_MODE3 | J32.21 / X4.21 | PS_MODE3 · 503 | 入 · 3.3 | 独立上拉 | SW1.1↔8 / 串阻至地
MR | J31.75 / X3.75 | MR · PMIC | 入 · 3.3 | U87.13 | KEY.3/4 / 按键
VBAT_IN | J31.73 / X3.73 | VBAT_IN · 备份 | 入 · 备用 | 默认 R83 0Ω 到地 | BAT 默认不装，装前拆 R83，直达 VCC_PSBATT，最高 1.89 V，禁直连 3 V
PS_POR_B | J31.80 / X3.80 | PS_POR_B · 503 | 出 · 核心上拉 3.3 | U87.27 → D10 阴极，阳极接 RSTn | UETH.12 / 板内 PHY
PS_UART0_TX | J32.86 / X4.86 | PS_MIO43 · 501 | 出 · 1.8 → 3.3 | UTX.4 → 1 | UBR.25 / JUSB.2/3 数据桥
PS_UART0_RX | J32.92 / X4.92 | PS_MIO42 · 501 | 入 · 1.8 ← 3.3 | UTX.5 ← 8 | UBR.26 / JUSB.2/3 数据桥
SD_D0 | J32.73 / X4.73 | PS_MIO46 · 501 | 双向 · 1.8 ↔ 3.3 | USD.6↔18 | JTF.7 / 卡座 D0
SD_D1 | J32.61 / X4.61 | PS_MIO47 · 501 | 双向 · 1.8 ↔ 3.3 | USD.7↔16 | JTF.8 / 卡座 D1
SD_D2 | J32.63 / X4.63 | PS_MIO48 · 501 | 双向 · 1.8 ↔ 3.3 | USD.1↔23 | JTF.1 / 卡座 D2
SD_D3 | J32.79 / X4.79 | PS_MIO49 · 501 | 双向 · 1.8 ↔ 3.3 | USD.3↔22 | JTF.2 / 卡座 D3
SD_CMD | J32.75 / X4.75 | PS_MIO50 · 501 | 双向 · 1.8 ↔ 3.3 | USD.4↔20 | JTF.3 / 卡座 CMD
SD_CLK | J32.88 / X4.88 | PS_MIO51 · 501 | 出 · 1.8 → 3.3 | USD.9→19 | JTF.5 / 卡座 CLK
SD_CD | J32.57 / X4.57 | PS_MIO45 · 501 | 入 · 1.8 | R28 330Ω、R29 10k 上拉 | JTF.9 / 卡座 CD

## 04 · MAC 到板载 PHY

功能网 | 核心针 / 新座针 | 核心网 · Bank | 方向 · 电平 V | 连接或转换脚 | 新板端点 → 外设端子
---|---|---|---|---|---
PHY1_TXD0 | J32.50 / X4.50 | PS_MIO65 · 502 | 出 · 1.8 | 直连 | UETH.18 / PHY TXD0
PHY1_TXD1 | J32.52 / X4.52 | PS_MIO66 · 502 | 出 · 1.8 | 直连 | UETH.17 / PHY TXD1
PHY1_TXD2 | J32.56 / X4.56 | PS_MIO67 · 502 | 出 · 1.8 | 直连 | UETH.16 / PHY TXD2
PHY1_TXD3 | J32.58 / X4.58 | PS_MIO68 · 502 | 出 · 1.8 | 直连 | UETH.15 / PHY TXD3
PHY1_TXCK | J32.62 / X4.62 | PS_MIO64 · 502 | 出 · 1.8 | 直连 | UETH.20 / PHY TXCK
PHY1_TXCTL | J32.64 / X4.64 | PS_MIO69 · 502 | 出 · 1.8 | 直连 | UETH.19 / PHY TXCTL
PHY1_RXD0 | J32.76 / X4.76 | PS_MIO71 · 502 | 入 · 1.8 | 串阻 | UETH.25 / PHY RXD0
PHY1_RXD1 | J32.74 / X4.74 | PS_MIO72 · 502 | 入 · 1.8 | R34 串联至 RX1_TXDLY | UETH.24 / PHY RXD1
PHY1_RXD2 | J32.70 / X4.70 | PS_MIO73 · 502 | 入 · 1.8 | 串阻 | UETH.23 / PHY RXD2
PHY1_RXD3 | J32.68 / X4.68 | PS_MIO74 · 502 | 入 · 1.8 | 串阻 | UETH.22 / PHY RXD3
PHY1_RXCK | J32.82 / X4.82 | PS_MIO70 · 502 | 入 · 1.8 | 串阻 | UETH.27 / PHY RXCK
PHY1_RXCTL | J32.80 / X4.80 | PS_MIO75 · 502 | 入 · 1.8 | 串阻 | UETH.26 / PHY RXCTL
PHY1_MDC | J32.37 / X4.37 | PS_MIO76 · 502 | 出 · 1.8 | 直连 | UETH.13 / PHY MDC
PHY1_MDIO | J32.33 / X4.33 | PS_MIO77 · 502 | 双向 · 1.8 | R44 上拉至 PHY_IO18 | UETH.14 / PHY MDIO
