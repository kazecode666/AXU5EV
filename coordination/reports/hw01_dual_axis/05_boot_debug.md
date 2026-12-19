# S05 · 启动与调试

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
