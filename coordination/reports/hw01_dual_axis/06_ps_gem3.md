# S06 · PS GEM3 单千兆口

**R2 实际网表**　UETH.33 → JNET.14，JNET.13 经 R51 接地。UETH.34 经 R50 至 JNET.12，JNET.11 接 3V3。JNET.15/16 地、17/18 NC。[原板追溯](10_R2_review.md)。

[评审包目录](README.md) · [功能逐针表](07_function_pins.md)

本页 D9、R25、R97、R111 等均依 D7 参考位号；[原生图 04](HW01_Schematic.pdf#page=9) 对应 D10、R47、R48、R49。低压支路和软件复核见 [S09](10_R2_review.md)。

## 新板单口实施稿

UETH=下图 U5、JNET=J6，沿用 D7 图符脚序作候选，跨页使用 PHY1 前缀。PS Bank 502 与 PHY IODVDD 同为 1.8 V，不加转换。根据 [ALINX §3.5](https://docs.alinx.com/wiki/AMD-Dev-Board/MPSoC/AXU5EVB-E/AXU5EVB-E-User-Manual.html)（本地 PDF p37–38），原厂为 JL2121-N040I、地址 001、TX/RX 各 2 ns。新板优先相同后缀和地址，暂由 PHY 单侧提供双向延时，PS 不重复插入，实际绑带、PHY 寄存器默认值与走线时序仍待资料确认。

```text
+1V8 → L12 → PHY1_IODVDD → R34 1.5k → MDIO
                         → R35 100k → RSTn ─ C36 10µF → DGND
PS_POR_B ← D9 阴极 | 阳极 ─ RSTn
+3V3 → UETH.29、L13 输入、R25/R97 上端；R111 下拉至地
UETH.36 ─ Y1 25 MHz ─ UETH.37   两端各经负载电容至 DGND
UETH.39 ─ R27 → DGND   UETH.31 ─ R24 → +3V3（不占 PS 输入）
UETH.33/.34 → JNET 指示灯支路    UETH.35 CLKOUT 空置
```

D7 元件数值仅作追溯。供电依赖为 3.3 V 数字和模拟输入、1.8 V IO、REGOUT 经 L3 后的内核和滤波模拟轨。复位节点同时受 PS_POR_B 与 IO 域 RC 影响，不把 RC 常数当作实际复位时间。新板须以 PHY 门限、晶振稳定时间和各轨有效窗口核释放条件。JNET 保留四对磁性隔离及指示灯，中心抽头、屏蔽端与指示灯具体针脚随磁口型号定，不能把 D7 的插座脚号套给其他型号。


[S04 核心板边界](04_connector_zones.md) · [S05 复位](05_boot_debug.md) · [电源树](02_power_tree.md)。K19、D3、D7 均用 PDF 页序。D7 是 PS Ethernet1，未取 D8 的 PL 口。D7 U5 图符同时写 RTL8211F 和 JL2121，[板卡记录](../../../hardware/axu5ev/ALINX_BOARD_FACTS.md)确认现板 JL2121。下列管脚和绑带按 D7 图符追溯，新板 JL2121 具体后缀、封装及阻容值待定。

## 数据、管理和网口

```mermaid
flowchart LR
  K["J32 · PS GEM3 · 1.8 V"] -->|PHY1_TXCK、TXCTL、TXD0…3| P["U5 · RGMII · IODVDD 1.8 V"]
  P -->|RXC、RXCTL、RXD0…3| R["R30、R31、RN1 串联"] --> K
  K -->|PHY1_MDC| P
  K <-->|PHY1_MDIO| P
  P <-->|PHY1_MDI0…3 差分对| J["J6 · 带磁性器件 RJ45"]
  P -->|PHY1_LED1、PHY1_LED2 经串阻| J
```

| J32 针号 | PS_MIO | 底板跨页网 | D7 U5 脚 | 方向，以 PS 为准 |
|---|---|---|---|---|
| 50/52/56/58 | 65/66/67/68 | PHY1_TXD0/1/2/3 | 18/17/16/15 | 出 |
| 62/64 | 64/69 | PHY1_TXCK、PHY1_TXCTL | 20/19 | 出 |
| 76/74/70/68 | 71/72/73/74 | PHY1_RXD0/1/2/3 | 25/24/23/22 | 入 |
| 82/80 | 70/75 | PHY1_RXCK、PHY1_RXCTL | 27/26 | 入 |
| 37 | 76 | PHY1_MDC | 13 | 出 |
| 33 | 77 | PHY1_MDIO | 14 | 双向，R34 上拉至 PHY1_IODVDD |

D7 的 MDI0/1/2/3 正负端依次从 U5 的 1/2、4/5、6/7、9/10 到 J6 的 P2/P3、P4/P5、P6/P7、P8/P9。磁性器件、LED 极性及插座脚序须随最终座型核对。

## 时钟、复位、供电与绑带

```mermaid
flowchart LR
  Y["Y1 · 25 MHz · C24/C25 至地"] --- X["U5.36 XI / .37 XO"]
  POR["S05 · J31.80 PS_POR_B"] --- D["D9 · 阴极朝 PS_POR_B"] --- N["U5.12 RSTn"]
  A["底板 +1.8 V"] -->|L12| IO["PHY1_IODVDD · U5.28"]
  IO -->|R35| N
  N --- C["C36 至地"]
  B["底板 +3.3 V"] -->|L13| AV["PHY1_AVDD33 · U5.11/40"]
  B --> V["U5.29 DVDD33"]
  O["U5.30 PHY1_REGOUT"] -->|L3| DV["PHY1_DVDDL · U5.21"]
  DV -->|L11| AL["PHY1_AVDDL · U5.3/8/38"]
```

D7 的 GPHY1_CLK 通过 R26（NC）候选接入，初绘仅用 Y1。U5.39 PHY1_RSET 经 R27 至地，.41 EPAD 接地。低压轨输出和负载待定，勿从 VCCO_65 推定。PS_POR_B 经二极管耦合，不把两侧画为同网。

| D7 复用脚 | 原厂连接 | 初绘边界 |
|---|---|---|
| 22 RXD3_ADR0、27 RXC_ADR1、26 RXCTL_ADR2 | R109 上拉到 IODVDD，R99、R100 分别下拉 | ADR[2:0] = 001 |
| 24 RXD1_TXDLY、25 RXD0_RXDLY | R105、R102 上拉，R104、R101 标 NC | 具体延时及 PS 侧配置待定 |
| 32 LED0/ENB_LDO、33 LED1/V_SEL0、34 LED2/V_SEL1 | R25、R97 至 +3.3 V，R111 至地，后两路兼接 J6 LED | D7 文字标禁用内部 LDO、V_SEL=10、RGMII 1.8 V。不能仅按上拉数量解码，需核 JL2121 绑带真值表和 LED 负载 |

待补 JL2121 对应版本的引脚、稳压拓扑、复位时序、晶体负载和绑带资料。原厂参考网络不等于新板定值。
