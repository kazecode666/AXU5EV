# R7 · UETH、Y1、L6 选型与焊盘依据

以下均为设计选择。用户板未开盖识别丝印，不能由 R6 物料名推回实装后缀。资料包括本地 AXU5EVB-E 底板图第 7 页与同名 Allegro 板、[DS009-JL2121(D) v1.09 Preliminary 资料页](https://pdf.elecfans.com/p/10990261.html)。该版封面为 2021 年 11 月，修订表 v1.09 为 2021-12-30，以下按 PDF 物理页序。原版手册仍须向厂商核终版。

## UETH

保留 **JL2121-N040I**，工业级 −40 至 +85°C，带开关稳压器。DS009 p13、30–32、51 的图 17 和表 23 区分后缀。JL2121D-N040I 改用线性稳压，虽可减少开关干扰，但图 18 的 0.9 V 分支、外围和热耗不同。N040C 仅 0 至 70°C。R7 使用非 D 版，不因底板 U5 图形内另有 RTL8211F 字样而视作可混装。ENB_LDO 控制 I/O 供电选择，不能据此取消 30 脚开关输出电感。

- DS009 p50 图 26 给出 QFN40，D/E 为 5.00 ±0.10 mm，脚距 0.40，端子宽 0.15–0.25、长 0.35–0.45。露铜底盘 D2 范围 3.20–3.80、E2 范围 3.30–3.50，41 接地。该图给的是器件外形。焊盘依据另取自 2022 年 B-E 板 U5。
- 原板 SHA256 前缀 `9eb02b98`，只读解析 v16.6 记录 U5（偏移 `0x18a40`），用第 41 脚归心，消去放置角 180°，逐脚比对顶视方向。依 [Allegro PADSTACK 槽定义](https://docs.kicad.org/doxygen/structALLEGRO_1_1BLK__0x1C__PADSTACK.html) 和 [形状码](https://docs.kicad.org/doxygen/structALLEGRO_1_1PADSTACK__COMPONENT.html) 复读文件。该文件有 11 个固定槽，每层再有 3 槽。顶层铜盘取从零起第 13 槽（11+2），第 1 槽为阻焊，第 6 槽为锡膏。通用预览的外框大于铜盘，不能直接转成焊盘。
- 1–40 的栈 `O0_2X0_8` 在 `0x2a318`，铜为 0.1999 × 0.8001 mm 长圆，41 的 `R3_4X3_4` 在 `0x2a13c`，铜为 3.4000 mm 方盘。原阻焊开窗约 0.30 × 0.90 和 3.50 方。采用 0.20 × 0.80 和 3.40 方铜盘，外围各排中线距中心 2.50，排内从 −1.80 到 +1.80，顶视 1 自左上向下，11 自左下向右，21 自右下向上，31 自右上向左。41 个中心与原板偏差均小于 0.001 mm。相邻外盘名义净距 0.20，外盘至中心盘 0.40。钢网分窗、散热过孔和阻焊桥须另审，不按预览生成生产资料。

## Y1

ALINX U5.36/.37 分别到 Y1.1/.3，2 和 4 接地，原 3225 铜盘 55 × 47 mil。DS009 p14–15、32–33 要求 25 MHz，推荐并联负载 20 pF。主选 [Aker C3E-25.000-20-1015-X-R](https://www.digikey.com/en/products/detail/aker-technology-corp/C3E-25-000-20-1015-X-R/14548518) 基频无源晶体，20 pF，−40 至 +85°C，初差 ±10 ppm，温漂 ±15 ppm。按 [Aker C3E 原厂规格 p1–2](https://aker-usa.com/files/content/products/crystals/C3E-General-Specification.pdf)，25 MHz ESR 上限 40 Ω，驱动功率上限 100 µW，年老化 ±3 ppm。五年线性预留 15 ppm 后，初差、温漂、老化合计 40 ppm，按 ±50 ppm 目标约留 10 ppm 给负载拉偏及其它误差。须确认订货批次的五年保证，并在样板上核实驱动功率和频差。

备选 [YXC YSX321SL](https://file.idcicp.net/mall/yangxin/3/20250508/YXC-YSX321SL-680225.pdf) 系列 [XL2ED8K5SI-111YXC-25M](https://www.digikey.com/en/products/detail/yxc/XL2ED8K5SI-111YXC-25M/24769622)，同为 20 pF，系列驱动上限 200 µW、25 MHz ESR 上限 50 Ω。按初差 ±10 ppm、温漂 ±20 ppm 和相同老化预算计算，只余约 5 ppm。该具体订货号的温区、温漂和老化仍待书面核实。[25M20P2/XT324-10/10](https://www.digikey.com/en/products/detail/yic/25M20P2-XT324-10-10/13980911) 温档仅 −20 至 +70°C，本次不取。

顶视 1 左下、3 右上，焊盘 1.40 × 1.20，中心 (±1.10, ±0.85) mm，与原板相符。按 CL ≈ C39 × C40 / (C39 + C40) + C杂散，假设等效杂散 3.5 pF，原 18 pF 对应约 12.5 pF。改用两只 [GRM1885C1H330FA01D](https://www.mouser.com/en/ProductDetail/Murata-Electronics/GRM1885C1H330FA01D?qs=ECEo0ueu72kvzV2E3JDz6g%3D%3D) 33 pF、±1%、C0G、50 V、0603 作试算初值。实装后需测杂散、冷启与负阻裕量、驱动功率、频差及抖动，必要时配调。若改有源时钟须改成驱动 XI、XO 悬空，并另核幅度和上电时序。

## L6

原厂 L3 为 2.2 µH，库名 LVS303010，实际盘距 3.00 mm，单盘 1.016 × 3.0226。R7 保留电感量，改选屏蔽 [Coilcraft XGL4020-222MEC](https://www.coilcraft.com/en-us/products/power/shielded-inductors/molded-inductor/xgl/xgl4020/xgl4020-222/)，牺牲面积换取低直流压降。按 [原厂 1529 p1、3](https://www.coilcraft.com/getmedia/76c9c081-4945-4c85-9129-9356e1ad6734/xgl4020.pdf#page=3)，4.0 ±0.3 mm 方，高 2.10 mm 上限，推荐两盘各 0.98 × 3.40 mm，中心 (±1.185, 0)。右侧短线标记端接 REG_OUT，另一端到 PHY_DVDDL。此盘距不得套用原板 L3。

| 同系列候选，25°C | DCR 上限 | 降感 10% / 20% 的电流 | 0.50 A 假设下的压降 / 铜耗 |
|---|---|---|---|
| XGL4020-222MEC，2.2 µH ±20% | 21.5 mΩ | 2.7 / 4.4 A | 10.75 mV / 5.38 mW |
| XGL4020-472MEC，4.7 µH ±20% | 47.3 mΩ | 1.9 / 3.0 A | 23.65 mV / 11.83 mW |

DS009 p31 图 17 允许两种电感量，2.2 µH 沿用底板工作点，4.7 µH 在相同频率和占空比下纹波较小但压降上升。p14 所列 DVDDL 最低 0.85 V，较 0.9 V 标称只有 50 mV，须把稳压误差、纹波、压降和负载阶跃合并检查。0.50 A 是示例，p30 的 3.3 V 供电能力要求不能当作 0.9 V 峰流。仍需核开关频率、负载、温升和低 DCR 下的闭环稳定性。按图 17 优先在 L6 后用 4.7 µF 与 100 nF，磁珠后 AVDDL 的 3、8、38 脚各配 100 nF。原板 L3 后用 22 µF，磁珠后也为三只 100 nF。R6 磁珠后增加的 22 µF 缺少同版依据，避免在未知阻尼下增大启动负载。后续落实 p46 的 REG_OUT 短宽约束（小于 200 mil）并实测 0.9 V 纹波和起停。
