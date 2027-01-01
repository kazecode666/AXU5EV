# HW-01 R2 · 逐端点差异、封装与原生 ERC

[图页](HW01_Schematic.pdf) · [电气复核](10_R2_review.md) · [针号与线束](07_function_pins.md) · [初版快照](https://github.com/kazecode666/AXU5EV/tree/0cbdb72345c9e0e57fe21dcada0fda2a71eef3d0/coordination/reports/hw01_dual_axis)

## 核验范围

沿用初版 14 个页标识与保留实例的 ID。嘉立创 EDA 专业版 4.1.99 逐页打开，取 sch_Drc.check、JLCEDA 网表及整册原生 PDF。白底版仅去掉导出器底层等距灰网格、加页签，正文仍为原图矢量。核查全部图页及密集区，对内框内词框做相交筛查（面积大于较小框 14% 时复看）。未见超阈值文字冲突。图框外区号不参与。图符均用逻辑视图。

| 原生结果 | 初版 | R2 |
|---|---:|---:|
| 位号 / 非空网络 | 224 / 218 | 215 / 210 |
| 全部针脚 / 有网端点 | 1346 / 980 | 1280 / 984 |
| 原生明确不接 / 无网待证 | 337 / 29 | 279 / 17 |
| 绑有候选封装 / MISSFOOTPRINT | 163 / 61 | 200 / **15** |
| CHECKFLOATPIN | 1 组 29 脚 | **1 组 17 脚** |

**ERC 未通过。** 本地 Carrier_R2.erc.json 保留 15 条 fatalError 和 1 组 warn。比较两个客户端网表，以位号.针号为键，值分别为实际网名、原生 NO_CONNECT 或 OPEN。同时比较每网端点集合、重新读取封装记录并核对全部 200 组引脚与焊盘号码。独立离线复算 210 个网络，离线检查仍有例外。其未分辨的 296 个空网脚已逐个对照 279 个原生 NC 与 17 个 OPEN。VBUS 为 JUSB.1 到 UBR.7/8 的命名网，离线工具提示缺电源旗标，未人为添加。X1 的 40 个已接脚均为地，80 个留空有对应 NC。无 PCB 文档，不作板级一致性判断。

## 端点差异全表

1268 个共有键中 1221 个完全相同，47 个变化。另有 78 个旧键退出、12 个新键加入。表内范围按端点逐一展开，未列的公共端点均不变。以下 NC 指原生不接标记，OPEN 指没有短接、没有 NC。

| 页 | 旧端点 → 新端点 | 数目及依据 |
|---|---|---|
| 03A / 04A | D2…D10 各自 .1 与 .2 所在网对调 | 18 个变化。旧符号 1A/2K，BAT54H、BAS16H 为 1K/2A，电流方向不变。D2/4/6/8 从 DGND 到 TCK/TDO/TMS/TDI，D3/5/7/9 从对应信号到 V3V3。D10 从 PHY_RSTN 到 PS_POR_B |
| 03A | SW1.1 仍 MODE3，SW1.2 从 SEL0 改 MODE2。旧 SW2/3/4.1 分别改为 SW1.2/3/4，旧 SW1/2/3/4.2 分别改为 SW1.8/7/6/5 | 变化 1、退出 6、新增 6。原逻辑接点合成欧姆龙四位实体，MODE3…0 与 SEL0…3 配对不变 |
| 03A / 03B | 新 R83.1 VBAT_IN、.2 DGND。新 JUSB.6…9 DGND | 新增 6。未用 RTC 供电脚接地，Mini-B 按原厂 J13 壳脚 |
| 04B | R50.1 LED1_SEL0 → LED2_SEL1，JNET.14 LED2_SEL1 → LED1_SEL0。JNET.17/18 DGND → NC | 变化 4。D7 原图和板文件 J6/R96/R112 双证，.15/.16 仍接地 |
| 05 / 06 | R62.1、R65.1、R77.1、R80.1 从对应 BASE 移至 A_PWM_EN、A_CTRL_EN、B_PWM_EN、B_CTRL_EN | 变化 4。按单轴 R27/R29 放回 10 kΩ 之前，仍用 1 kΩ |
| 05 / 06 | UA1、UB1 的 9/10，UA2、UB2 的 6…10，UA3、UB3 的 14…16 从 NC 改 DGND | 变化 20。仅固定方向的未用输入接地，相应输出仍 NC |
| 00 → 02 | TP1…5 保留原网，TP11/12 仍 DGND。TP6、13、14、15 退出 DGND | 退出 4。入口与稳压区各一处地焊盘，物理可达性待布局 |
| 08 | WA、WB 各 26 脚和 J10 共 16 脚改为图形接线页 | 退出 68。16 个信号端点见[八路线表](07_function_pins.md)，40 个原 NC 和 12 个待核返回均移出底板，不进入 BOM 或 PCB |

R3 从 75 kΩ 改 73.2 kΩ，R4 仍 10 kΩ，两者指定 0.1%。D1、D2–10、SW1、QA1/2、QB1/2 的候选料号见下。其余变化为封装、标注、测点位置和图面整理。本地 verify_R2.py 按以上变更从旧网表独立构造预期值，与新网表做全键相等检查。endpoints_R2.csv 和 footprints_R2.csv 保留完整明细。

## 绑定依据与安装面

所有新绑定仅用于原理图评审。尺寸单位 mm，均按器件安装面。以下几何只定义候选焊盘，阻焊、开窗、热焊盘分窗、工艺公差和高度仍需制作前复核。

| 页 / 对象 | 候选与核对 |
|---|---|
| 02、03、04、07 共 23 颗 MLCC | [Murata 焊盘尺寸表](https://www.murata.com/-/media/webrenewal/support/faqs/products/capacitor/ceramiccapacitor/cncap.ashx?la=en-us#page=20)。C4/7–9/12/15–17/20/23/24/45/47/49/51 用 3216，间隙 2.4，单盘 0.9×1.4。C26–30/38/41/72 用 2012，间隙 1.2，单盘 0.7×1.1。均无极性，输入 22 µF 按 ≥25 V 筛，低压按 ≥10 V 筛，尚需逐料验证 DC bias 后容量和容差 |
| 02 L1、L2、L3 | [CMLE051E A8 p1](https://www.cyntec.com/upfile/products/download/CMLE051E-000%20%28A8%29.pdf) 2R2MS，A/B/C 为 2.50/2.20/5.99。[CMLB041B A3 p1](https://www.cyntec.com/upfile/products/download/CMLB041B-000%20%28A3%29.pdf) 4R7MS 为 2.50/2.20/5.20。1 为 SW，2 为输出 |
| 02 D1 | [Vishay SSC54 pp.1–4](https://www.vishay.com/docs/88885/ssc53l.pdf)。SMC 1A/2K，条纹朝 F1，盘 1.8×3.3，内隙 4.60。40 V / 5 A 受引线温度限制 |
| 03A D2…9、04A D10 | [BAT54H](https://assets.nexperia.com/documents/data-sheet/BAT54H.pdf) 与 [BAS16H](https://assets.nexperia.com/documents/data-sheet/BAS16H.pdf) 各自表 2，条纹均为 1K。[SOD123F 图 2](https://assets.nexperia.com/documents/package-information/SOD123F.pdf#page=3) 两盘 1.1 方，中心距 2.8。JTAG 钳位负载、掉电注入仍须随调试器核对 |
| 03A SW1、JT | [A6E-4101-N p2](https://omronfs.omron.com/en_US/ecb/products/pdf/en-a6en.pdf#page=2) 顶视 ON 在上，面向字码左起位 1，孔 1.00±0.05，节距 2.54，排距 7.62。远排按 DIP 环编号 8…5，是本图编号约定。JT 按 [TSW 双排](https://suddendocs.samtec.com/prints/tsw-xxx-xx-x-x-xx-xxx-footprint.pdf) 2×5 直针，孔 1.02，无键，不能据图认定防反 |
| 03B UBR | [CP2102-GM 图 4、表 11](https://www.silabs.com/documents/public/data-sheets/CP2102-9.pdf#page=14)。1 起逆时针，0.50 节距，中心跨距 4.80，盘 0.25×0.90，中心 3.25 方，图内 EP 约定 29 接地 |
| 03B UTX、USD | [TXS0102 DCU0008A](https://www.ti.com/lit/ds/symlink/txs0102.pdf) 3.10 跨距，盘 0.85×0.30，无 EP。[TXS02612 RTW0024B](https://www.ti.com/lit/ds/symlink/txs02612.pdf) 3.80 跨距，盘 0.60×0.24，EP25 为 2.45 方接地。两者均 0.50 节距 |
| 05 / 06 | 从本地 J16-MBDL4 总图只读提取同料嵌入封装。JA/JB 用 BOOMELE C9040，对应 J2，1/2 在同一端，旋转至 1 左上时奇数左列，孔位节距 2.54。六颗 [SN74LXC8T245PW](https://www.ti.com/lit/ds/symlink/sn74lxc8t245.pdf) 用 C4363995 的 PW24，0.65 节距。[MMBT3904LT1G](https://www.onsemi.com/download/data-sheet/pdf/mmbt3904lt1-d.pdf) CASE 318，1B/2E/3C，同排 1.90、跨排 2.00，盘 1.00×0.65 |
| 07 JAD | [SSW-D 双排](https://suddendocs.samtec.com/prints/ssw-d.pdf) 2×20，孔 1.04，节距 2.54。与 JA/JB 一并替换初版沿单列连续编号的候选盘序，改为同排 1/2、3/4…，实际插头性别与高度须对样件复核 |

## 原生 ERC 剩余对象

| 页 | MISSFOOTPRINT | 局部缺口 |
|---|---|---|
| 01A–D | X1、X2、X3、X4 | 已取得原板 XY、转角、定位特征位置。带柱订制图的开孔尺寸及公差未闭合，不绑无柱版本 |
| 02 | JIN、F1、C1 | AJ243-3-3C 插头、额定及热条件，保险丝系列/熔断曲线，47 µF 耐压、纹波、ESR、外形与极性尚待定 |
| 03A | KEY、BAT | 四脚轻触的常通对和高度，电池座方向及外形。BAT 默认不装 |
| 03B | JUSB、JTF | 原厂壳脚已追到，尚缺 Mini-B 的定位与出线图、TF 同后缀的插卡方向及 CD 常态 |
| 04A | UETH、Y1 | N040I 封装 EP 底图，25 MHz 晶体 CL、ESR、壳脚及封装尺寸 |
| 04B | L6、JNET | JL2121 的 0.9 V 开关设计要求及 HR911130A 本体、CT、灯与屏蔽图 |

CHECKFLOATPIN 仅 X3.32/34/79/81/82/85/86/87/88 和 X4.7/9/31/39/49/93/97/98。K19 未定义，原板 J3/J4 也读到空网，仍保留 OPEN。板外待证项另见 08，数量减少不代表回流已查清。
