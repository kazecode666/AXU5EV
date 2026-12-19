# S05 · 启动与调试

**R2 装配**　[电源组合、拨码和 VTref](10_R2_review.md)。SW1 是单件四位，默认调试 0000。BAT 不装时 R83 0 Ω 接地，选装电池前必须移除 R83。

[评审包目录](README.md) · [功能逐针表](07_function_pins.md)

## 新板接线选项

沿用下图各引脚编号。新板别名为 JT=J8、SW=SW1、KEY=KEY2、BAT=BT1、UTX=U33、UBR=U34、JUSB=J13、USD=U21、JTF=J17。K2 的 JTAG、PS_MODE、PS_POR_B 属 503，K3 的 UART0 与 SD1 属 501。JTAG 按 D4 3.3 V 直连，JT 顶视插合面以 1 在左上、2 在右上，奇偶两列向下至 9/10，首脚加标记。线缆键向与 VTref 待核，不向目标板送电。

| SW 位 1/2/3/4 = MODE3/2/1/0 | 电平 | 新板用途 |
|---|---|---|
| ON ON ON ON | 0000 | 建议交付默认 JTAG |
| ON ON OFF ON | 0010 | 保留 QSPI32 选择 |
| ON OFF ON OFF | 0101 | TF 按 SD1 2.0 |
| ON OFF OFF ON | 0110 | 核心板 eMMC 选择 |
| OFF OFF OFF ON | 1110 | 仅列 SoC SD1 LS 3.0 编码，本稿不支持 |

据 ALINX p49 表 3-17-1 与 [AMD UG1085 Boot Modes](https://docs.amd.com/r/en-US/ug1085-zynq-ultrascale-trm/Boot-Modes)。ON 拉低，OFF 上拉。1110 需 SD 3.0 合规电平转换器，不能据拨位推断 USD 支持。UART0 使用 MIO42/43，TF 只布 45–51，不分配扩展功能。实际启动兼容性仍须核目标 MIO 配置。

```text
+3V3 ─ 4×4.7k ─ PS_MODE[3:0] ─ SW 各触点 ─ 4×220Ω ─ DGND
+3V3 ─ 4×10k  ─ JT.1/3/5/9 （每线各自钳位至 +3V3 与 DGND）
+3V3 ─ 10k ─ MR ─ KEY.3/4 ↔ KEY.1/2 ─ DGND
BAT.+ ─ VBAT_IN ─ X3.73     BAT.− ─ DGND （默认不装）
R83  0 Ω    VBAT_IN ─ DGND （与 BAT 互斥）
JUSB.1 → UBR.8/.7   JUSB.2/.3 ↔ UBR.5/.4   JUSB.5 → DGND
UBR.6 VDD ─ 上拉 ─ UBR.9 RST    UBR.3 → DGND   UTX.2 → DGND
USD.24 SEL ─ 下拉 ─ DGND   USD.2/11/25 → DGND   B1 信号空置
JTF.9 ─ R94 330Ω ─ SD_CD ─ R93 10k ─ +1V8   JTF.6/壳 → DGND
```

取值按 D4/11/12 参考。检测触点按接地闭合时低有效设计，座型常开/常闭待核。USB 的 VBUS 只供桥片，TXS0102 的两侧电源来自 S02。


[S04 核心板边界](04_connector_zones.md) · [S06 PHY 复位](06_ps_gem3.md)。K、D 用 PDF 页序。以下 J8、J13、J17、U33 等为原厂追溯位号。器件和阻容值均为参考，新板选型、取值待定。

## JTAG、启动选择与复位 · K2/18/19/21，D2–4

```mermaid
flowchart LR
  J["底板 J8 · 1 / 5 / 9"] -->|FPGA_TCK、FPGA_TMS、FPGA_TDI| K["核心 J30 · 4 / 10 / 2"]
  O["核心 J30.8 · FPGA_TDO"] --> T["J8.3"]
  V["底板 +3.3V"] -->|四路上拉| M["PS_MODE0、1、2、3"]
  M --> X["核心 J32.13 / 15 / 19 / 21"]
  M --- SW["SW1 四位独立开关"] --- Z["各经串阻至 GND"]
  V -->|R5| MR["MR · J31.75"]
  MR --- B["KEY2 至 GND"]
  MR --> U["核心 U87.13 CTL1"]
  G["核心 U87.27 GPO3"] --> P["PS_POR_B · J31.80"]
  P --> F["S06 · D9 至 PHY 复位网络"]
  BT["BT1 · 备份电源选装待定"] --> VB["VBAT_IN · J31.73"]
```

- D4 的 J8.4/6 接 +3.3V，2/10 接 GND，7/8 空置。四根信号各上拉至 +3.3V，D15–D18 为钳位器件位号。沿用直连拓扑，无 UART 式转换。调试器参考电压与新板座方向待定。
- D4 的 PS_MODE 各位上拉，开关闭合经串阻拉低。按 MODE[3:0]，0000 为 JTAG，0101 为 SD1 (2.0)，1110 为 SD1 LS (3.0)。默认拨位与介质配置待定。此处独立于 1.8 V MIO。
- K21 的 MR 另有 R371 至 3V3_LDO、C706 至地。PS_POR_B 由 R385 上拉至 3V3_LDO，同时到核心 PS（K2）。两个网不短接。D19 通往电源使能的 NC 位未按实连画入。

## PS UART0 与 TF · K19、D3/11/12

```mermaid
flowchart LR
  TX["J32.86 · PS_MIO43 · PS_UART0_TX"] --> A["U33 A2 → B2"] --> RXD["U34.25 RXD"]
  TXD["U34.26 TXD"] --> B["U33 B1 → A1"] --> RX["J32.92 · PS_MIO42 · PS_UART0_RX"]
  CP["U34 CP2102 · D− / D+"] <--> USB["J13.2 / 3 · Mini USB"]
  SD["核心 SD_D0…3、SD_CMD"] <--> L["U21 A ↔ B0"] <--> C["J17 DAT0…3、CMD"]
  CLK["J32.88 · SD_CLK"] --> H["U21 CLKA → CLKB0"] --> CK["J17.5"]
  CD["J17.9 CD"] -->|R94| DET["J32.57 · SD_CD · R93 上拉至 1.8 V"]
```

D11 上半页 U33 为 TXS0102，VCCA 与 OE 接 1.8 V，VCCB 接 3.3 V。J13.1 VBUS 到 U34 VBUS/REGIN。仅取 PS UART。D12 上半页 U21 为 TXS02612，VCCA 接 1.8 V，VCCB0 接 3.3 V，SEL 经 R108 下拉选 B0。J17.4 为 3.3 V，.6 为地。CD 不走 U21。

| 核心针 | MIO | 跨页网 | U21 A → B0 对应脚（数据和命令双向） | J17 |
|---|---|---|---|---|
| J32.73 | 46 | SD_D0 | 6 ↔ 18 | 7 |
| J32.61 | 47 | SD_D1 | 7 ↔ 16 | 8 |
| J32.63 | 48 | SD_D2 | 1 ↔ 23 | 1 |
| J32.79 | 49 | SD_D3 | 3 ↔ 22 | 2 |
| J32.75 | 50 | SD_CMD | 4 ↔ 20 | 3 |
| J32.88 | 51 | SD_CLK | 9 → 19 | 5 |
| J32.57 | 45 | SD_CD | 旁路，输入 | 9 |

待定项包括 USB 桥与连接器型号、卡座检测极性、卡侧上拉装配和转换器具体封装。原厂位号不能直接作为新板 BOM。
