# S05 · R11 启动、复位和调试

[底板 03 页](HW01_R11.pdf#page=3) · [S07 逐针表](07_function_pins.md) · [Type-C 选型和单边供电](21_R7_usb.md) · [卡座与检测](23_R7_card.md)

## 启动选择与下载口

SW1 是一只四位拨码开关，位 1/2/3/4 对应 MODE3/2/1/0，分别到 X4.21/19/15/13。每路 OFF 时由 R17/19/21/23 的 4.7 kΩ 上拉 V2V5，ON 时经 220 Ω 到地。按 [ALINX 中文手册 p49 表 3-17-1](https://alinx.com/public/upload/file/AXU5EVB-E_UG.pdf#page=49)和 [AMD UG1085](https://docs.amd.com/r/en-US/ug1085-zynq-ultrascale-trm/Boot-Modes)核读位序。拨码不承担电源开关功能，介质与实机启动均待验。

| 位 1/2/3/4 | MODE[3:0] | 用途 |
|---|---|---|
| ON ON ON ON | 0000 | 默认调试建议，JTAG |
| ON ON OFF ON | 0010 | 核心板 QSPI32 |
| ON OFF ON OFF | 0101 | TF，SD1 2.0 |
| ON OFF OFF ON | 0110 | 核心板 eMMC |
| OFF OFF OFF ON | 1110 | SD1 LS 3.0 编码，本板不支持 |

[Bank 503 分源核算](52_R11_ports.md)按 ±80 µA 假设，MODE 开路 2.080–2.920 V、闭合最高约 0.135 V。MODE 在 PS_POR_B 释放时采样，拨码须断电预置并保持。P25 与核心电源稳定至 POR 上升暂留至少 10 µs，专用脚建立保持仍待确认。US25 不控制 POR，启动后不可把闭合位驱高。

JT 沿用 D4 的 J8 功能，插合面 1 左上、2 右上。保留 UJT 为 Nexperia 74LVC125APW,118，供电 V2V5。UISO.3→4 将 POR_BUF 反相送四个 OE，R237 上拉，POR_BUF 高时开放。启用时保持 TCK 低，首测按 250 kHz 起评，须另核往返延迟与同向偏斜。

| 信号 | R11 路径 | 偏置 |
|---|---|---|
| TCK | JT.1 → UJT.2→3 → X2.4 | R13 下拉 |
| TMS、TDI | JT.5/.9 → UJT.5→6、.9→8 → X2.10/.2 | R15/16 经 JT_PULL 和 D3 取 V2V5 |
| TDO | X2.8 → UJT.12→11 → R296 → JT.3 | R14 在 UJT 输入侧下拉，探头不得驱动 |
| 参考与地 | JT.4/.6 为 **JT_REF**，V2V5 经 R297 和 D10 单向送出，.2/.10 地，.7/.8 空 | 仅接兼容的高阻检测端，禁止探头反向供电 |

D2/4/6/8 改 TPD1E05U06 对地保护，移除 D5/7/9，D3 改供上拉。UJT 的零供电 IOFF 不覆盖中间电压、POR 滞后或 MODE 上拉。核心先掉时四个 MODE 对零电位的电流上界合计约 2.20 mA，尚无允许注入依据。实物顺序、探头独立供电和过冲均待核。禁止热插及单侧供电调试，Type-C 只提供串口。

R298 为 V2V5 本地负载。历史 HS1 日志不能证明探头只取高阻参考，禁止直接接入。详见[电流与时序](52_R11_ports.md)。

## KEY、POR 与备电脚

- KEY 选镀金 B3F-1002-G。KEY.3/4 接 MR，KEY.1/2 接 MR_SW，经 R140 100 Ω 到 DGND。R25 保留 10 kΩ 上拉到 V3V3，MR 另经 R139 95.3 kΩ、0.1% 下拉。X3.75 经 J31.75 至核心 U87.13 CTL1。核心 K21 另有 R371 和 C706，静态电平与按键电流见[复位核算](22_R7_interfaces.md)。
- U87.27 GPO3 经 R385 上拉至核心 3V3_LDO，PS_POR_B 到 X3.80，再经 [UBF.1→6](38_R9_fan.md) 给出 POR_BUF，送风扇控制、UISO 的 JTAG 使能及 UIO，UIO 还要求 VCCO_OK 有效，由 07 页 UIO.7 输出 IO_RUN 供 UART、[PHY](06_ps_gem3.md) 及[双轴联锁](54_R11_control.md)。MR 与 PS_POR_B 分网，均不代替电源时序监控。
- X3.73 经 J31.73 直达 K2 U3.Y18。按 [AMD UG1075 表 1-4](https://docs.amd.com/api/khub/documents/k38T6kZ59QxjypJdQzD_KQ/content#page=25) 未使用的 VCC_PSBATT 直接接 DGND。取消 BAT、C29、R83，断电不保留计时。

## UART0 与 USB 2.0 设备端

原厂 D11 的 J13、U34、U33 分别改为 JUSB 型号 USB4105-GF-A、UBR 型号 CP2102N-A02-GQFN28 和 UTX 型号 TXU0202DCUR。QFN28 无独立 VIO，保留固定方向转换，核心 Bank 501 仍为 1.8 V。较小的独立 VIO 方案及其单边失电限制见[比较](21_R7_usb.md)。

| 通路 | R11 接法 |
|---|---|
| 正反插 | A6/B6 共接 DP → UBR.4，A7/B7 共接 DM → UBR.5。A5/B5 分别经 R130/R131 各 5.1 kΩ 下拉。A8、B8 不接 |
| 供电与保护 | A4/B9、B4/A9 两组共用焊盘接 VBUS，A1/B12、B1/A12 及壳脚 S1–4 接 DGND。D30–34 依次保护 VBUS、DP、DM、CC1、CC2 |
| 桥片 | VBUS 经 UUSB 产生独立 USB_3V3，供 UBR.6/.7 与 UTX.7。R132/R133 分压给 UBR.8 检测，R26 上拉 UBR.9。不得与底板 V5 或 V3V3 并源 |
| PS 发送 | X4.86 MIO43 → UTX.5 → UTX.8 → UBR.25 RXD |
| PS 接收 | UBR.26 TXD → UTX.1 → UTX.4 → R136 330 Ω → X4.92 MIO42 |
| 使能 | UTX.3 取 V1V8。IO_RUN 经 R137 10 kΩ 至 UTX.6，R138 100 kΩ 下拉 |

仅接 USB 时底板 12 V 不得被反向供电。仅接底板时桥侧断电，须检查串口空闲电平与注入电流。两侧独立上下电、热插拔、复位、ESD 和实际串口通信均待验证。无 PD、USB 3.x 或新增 FPGA 接口。

## TF 卡

保留原厂 D12 的 SD1 与卡检引脚。沿用 [TXS0206AYFPR](39_R9_io.md)，USD.A2 接 V1V8，B3 接 V3V3，E3 由 USTF、UBTF 控制，R163 失能下拉。无 SEL、无第二卡口。R27 改下拉 SD_CLK，R164 下拉 TF_CLK。R30/R31 各 47.5 kΩ 至 V3V3，分别上拉 TF_D3 和 TF_CMD。JTF 采用 DM3AT-SF-PEJM5，按 14 个电气焊盘建模，卡 VDD 接 .4，地接 .6，壳脚 .11–14 接地。

卡检不用数据线。JTF.9 经 R28 至 X4.57，R29 由 V1V8 上拉。无卡时 .9 与 .10 开路，有卡触发时 .10 接地拉低 .9。触发早于机械锁止，必须另核防抖、插卡空间与上电顺序。数据、命令和时钟各脚见 [S07](07_function_pins.md)。

## 首次读卡和调试边界

[TF 工艺与首读条件](54_R11_control.md)沿用双轨延时使能。TXS0206A 的 0.4 mm 球距和五处内圈扇出须由板厂确认填孔、对位、净距、良率及整板成本，再定普通六层或 HDI。改用 TXS02612 还须保证 A 与 SEL 先有效，再给 B、卡及上拉供电，同时核掉电放电和首次枚举。当前保留 TXS0206A，实物启动、读卡和调试均为 `NOT_RUN`。
