# HW-01 R6 · 原理图复核

[七页原图](HW01_R6.pdf) · [06 / H1 对照](README.md) · [S07](07_function_pins.md) · [默认装配](16_R6_assembly.md) · [R5 基线](14_R5_review.md)

**R5 → R6 无连接变化，原生 ERC 仍未通过。** 以 `d6c674f` 为基准，检查原 ZIP 中 10 份文件与本地 R5 逐字节一致。沿用 R6 草稿的双排符号、H1 图形、样式和器件分组。试导出的原生网表发现 C72.1、C73.1 落到独立网 `$6N34`，而离线工具按交点判为 V5。已将 JAD.2、C72.1、C73.1 重接为同一条有分支的 V5 导线，核实两电容 .2 均到 DGND。

使用本机 easyeda-eprj3 和 easyeda-api，嘉立创 EDA 专业版 4.1.128 经 CLI 逐页保存、关闭、重开七页，再导出 JLCEDA 网表、原生 ERC、默认 BOM 和 PDF。本地工作区根目录留有 `Carrier_R6.net.json`、`Carrier_R6.erc.json`、`Carrier_R6.bom.csv`、`auditR6.json`、`verify6.py`。下文 K、D 后的数字分别指本地核心板、原底板原理图页码。

|复核项|核对结果|
|---|---|
|电气与封装|229 件、1,306 脚、210 网、1,012 个有网端点。针号、脚名、网名、287 个 NC 和 7 个未定义脚逐项一致。220 件已绑定封装的针号和有编号焊盘对应。|
|属性变化|R83 独立绑定 0R，R25 仍为 10k。R84–95 共用独立 10k 1% 器件，Tolerance 为 1%。BAT、R82 改为不入 BOM。JAD 改公排针候选封装及说明。C72、C73、R82 的内部 Channel ID 随重排改变，Unique ID 保持。|
|01–04|02 补 V1V8 至 X4.100/102/104、UTX、USD、R29 及 L4，保留测点和 P18 精度。03 保留钳位、BAT 互斥和 1.89 V 上限。X3.75 的 MR 与 X3.80 的 PS_POR_B 独立。04 保持 R44 上拉 MDIO、R34 串 RXD1。|
|逐针与板外|S07 的 91 行核心网及 25 条采样信号的箭头与 X3 针号核对一致。06、H1、S07 的 8 路通道、J10 信号与相邻返回一一对应。H1 有 68 个图示针位、12 个待核返回，底板电气引脚和网络均为 0。|
|检查边界|原生 ERC 与 R5 逐项相同，9 个 MISSFOOTPRINT 和 1 组 CHECKFLOATPIN。离线检查把 287 NC 和 7 TBD 全报为悬空，另提示 VBUS 缺电源旗标。JUSB.1、C74.1、C75.1、UBR.7/8 同网，与 R5 一致。未创建 PCB。|

## 图面与缩印

按 J16-MBDL4 V0.3 的 `hardware/v0.1/review/schematic_A3.pdf` 同比例检查 [05](R6_05.png)，保留 R5 主体、白底和左右双轴。原生导线、器件与电源地、引脚、节点、网标与位号值、不接叉分别以 `#008800`、`#A00000`、`#880000`、`#CC0000`、`#0000FF`、`#33CC33` 为基准，功能标题黑色加粗。

原生彩色导出选 `Follow the Zoom Change`。默认设置下引脚和 NC 叉为零宽线，调整后约 0.72 pt，导线约 1.08 pt。客户端自动将 BAT、R82 灰显，保留极细灰色斜纹。PDF 颜色量化后，绿色、深红、引脚分量读回约为 `#008700`、`#A10000`、`#870000`。保留客户端节点大小及线端显示。未重涂 PDF。

Poppler 与 PyMuPDF 复读整页、同尺度局部、A3 缩印，未见文字压线或引脚断开。01 和 05 密集处宜放大核针。格式检查 0 错误、0 警告。版面检查 58/100，0 错误、218 警告，其中 178 处偏离工具的 10 mil 网格，40 处按 A4 边界检查，实际为 A2/A3。

## 06 · JAD 配对与供电

- **针序**　按底板 D18 J15 和 J16-MBDL4 V0.3 的 J1 画奇左偶右。原板 J15 元件面 1 左下、2 左上，奇数向右。将其顺时针转 90° 后，40 个焊盘中心与 R6 候选逐一吻合。此方向俯视底板，1 在左上，有方盘和丝印三角。保持 1/2 端在上，仰视 J9 插孔则 1 在右上，按方框同号相接。[AN706 第 3 页](https://www.alinx.com/public/upload/file/AN706_UG.pdf#page=3) 及本地英文手册第 3 页注明母座朝下，已撤换 R5 的 [SSW 母座](https://www.samtec.com/products/ssw-120-02-g-d)。
- **公排针待选**　以 [TSW-120-07-G-D 尺寸图第 1、2、6 页](https://suddendocs.samtec.com/prints/tsw-xxx-xx-xxx-x-xx-xxx-mkt.pdf) 作几何参照。双向节距 2.54 mm，首末排距 48.26 mm，本体约 50.8 × 5.08 mm，方针 0.64 mm，露针 5.84 ± 0.20 mm。[推荐孔](https://suddendocs.samtec.com/prints/tsw-xxx-xx-x-x-xx-xxx-footprint.pdf) Ø1.02 mm，R6 盘宽暂取 1.75 mm。原板 S68D35 / C68D35 盘宽 1.727 mm、孔 Ø0.889 mm，未照搬。须核 J9 实装规格、有效插入深度、叠高、焊尾、成孔公差和模块净空，暂不定采购料号。
- **40 针**　按[手册第 7–8 页](https://www.alinx.com/public/upload/file/AN706_UG.pdf#page=7)、[在线接口表](https://docs.alinx.com/wiki/AN/AN706/AN706-User-Manual.html)及[原板针表](../../../hardware/axu5ev/an706/J15_MAP.csv)核对。中文手册实验段另称 34 针，本地英文版接口表止于 26 脚。完整针序按 40 针表和 J9 参考图交叉确认。25 条数字线中 7 出、18 入，方向以核心为准。11、13、14、31–36 在原板接 PL，但模块未用，JAD 保持 NC。1、37、38 接 DGND，2 接 V5。原板 39/40 接 +3.3 V，JAD 仅经 R82 选装至 V3V3。[2015 参考图](https://coulston.github.io/Advanced-Digital-Design/techDocs/AN706%20Schematic.pdf) 中 J9.2 供 U1.3，1117 的 .2/.4 输出 VDRIVE 至 U3.23、J14.1，J9.39/40 另标 D3V3。目标版次及两脚各自到稳压输出和 VDRIVE 的通断、回灌未证，R82 仍不贴。

## H1 · 板外核线

研旭硬件说明书图 2-3、表 2-2 及 ADC 座原图确定 WA、WB 的针序。按本地 ALINX《ZYNQ MPSoC 开发平台 FPGA 教程》V1.02 第 187 页照片，俯视模块，CH1 在上时 J10 左列靠板边、右列靠板心。J10.7 / 8 是 B 轴 Vdc 与相邻返回，.9 / 10 是 A 轴 Vdc 与相邻返回。两轴 ADC.4 和 .6 均不接。

2015 参考图中 J10 的 8 个偶数端均接模块模拟地。外部按 12 个独立端点待核，另含 WA、WB 各自的 25、26。未确定与 PWM 地、功率负端及另一轴的关系，不推断共地或隔离。B 轴拟接，禁止据图制束。

## 05 · 两轴 PWM 输入电流余量待证

按研旭驱动板原理图第 1 页及硬件说明书图 3-6，PWM1–6 各串 300 Ω（R6/7/19/20/31/32），每个输入二极管两端并 1 kΩ（R8/9/23/24/33/34）。六路共用 CATH，经 Q7 回流。PWM_EN 低时 U1 输出高阻，端子各有 10 kΩ 下拉。CTRL_EN 低时 U2/U3 禁用，ERR、QEP 回读无效。高阻时端电压仍受驱动板 R97、D15 和 Q7 影响。

[CA-IS3211 v1.09 §6.3、6.9](https://e.chipanalog.com/Public/Uploads/uploadfile/files/20250123/CAIS3211datasheetVersion1.09en20250122.pdf#page=6) 推荐导通 IF 为 7–16 mA。IFLH 的最小、典型、最大值为 1.5/2.8/4 mA（Cg = 1 nF，VOUT > 5 V），只描述翻转，不能代替推荐导通电流。[§6.9](https://e.chipanalog.com/Public/Uploads/uploadfile/files/20250123/CAIS3211datasheetVersion1.09en20250122.pdf#page=9) 的 VF 1.8/2.1/2.4 V 在 **IF = 10 mA** 测得。

令 ΔV 为 U1 带载 VOH 减去 CATH 电位和信号线压降，两电位均以底板 DGND 为参考。稳态 IF = (ΔV − VF) / 300 Ω − VF / 1 kΩ。[TI §6.5 与图 6-1](https://www.ti.com/lit/ds/symlink/sn74lxc8t245.pdf#page=16) 的 5 V、25 °C、约 9–10 mA 典型曲线读得 VOH 约 4.91 V。假设 CATH 为 0.20 V、忽略线损，暂取 VF 2.10 V，得 IF 6.60 mA。串阻流过 8.70 mA，10 kΩ 另取 0.49 mA，U1 合计约 9.19 mA。

按[图 6-5](https://e.chipanalog.com/Public/Uploads/uploadfile/files/20250123/CAIS3211datasheetVersion1.09en20250122.pdf#page=10) 在 7 mA 处估读 VF 约 2.06 V，达到 7 mA 需 ΔV 约 4.78 V，例中仅 4.71 V。若以 VF 2.40 V、串阻 +5%、并阻 −5% 做敏感性分析，需约 5.40 V。两例均非实测或全温保证。TI 的 VOH 下限 3.8 V 适用双电源均 4.5 V、IOH = −32 mA 的测试点。待实测多路带载 VOH、线损、Q7 压降、IF、C51 瞬态及脉宽。研旭驱动板未改。

## 04 磁口、复位与 R5 遗留项

- [HR911130A Rev B 第 1、3、4 页](https://hrdzen.oss-cn-beijing.aliyuncs.com/202601/1ba07be89265140.pdf) 与原板 J6 一致。MDI0–3 正负依次至 JNET.2/3、4/7、5/6、8/9。10 为内部 4×75 Ω 经 1 nF/2 kV 引出，15/16 为屏蔽脚，均保留 DGND。两个 Ø3.25 mm 定位孔不编号。工作温度 0–70 °C，待核实际插座、面板与屏蔽回流。
- [AXU5EVB-E §3.5 表 3-5-1](https://docs.alinx.com/wiki/AMD-Dev-Board/MPSoC/AXU5EVB-E/AXU5EVB-E-User-Manual.html) 与原板 U5 值为 JL2121-N040I，库名含 JL2121D-N040I。D7 的 U5 还混标 RTL8211F。UETH.22/27/26 依次拉高、低、低，地址 001，.24/25 上拉，收发各 2 ns 为参考意图。[现有驱动](../../../firmware/r5/ethernet/jl2121.inc) 使用地址 1，保留绑带延时，家族 ID 不能锁定后缀。需核 .32–34 在灯负载下的外供 1.8 V 选择。
- R46 100 kΩ、C41 10 µF 的名义时间常数为 1 s。若 PHY_IO18 阶跃、电容从零充电、D10 截止且忽略漏电，UETH.12 到电源的 70% 约需 1.20 s。70% 仅为计算示例，实际释放门限、最小低脉宽和绑带采样窗待核。需对照 X3.80、D10 两端、电源和 25 MHz 起振检查冷启和热复位。

**R5 九件缺封装仍待选**　按原板图页和板文件复查，详见 [R5](14_R5_review.md)。

|对象|仍缺的证据|
|---|---|
|F1、C1|D19 的 1812/3 A 缺熔断曲线、分断能力与热降额。原板入口 C1 是 10 µF/25 V，本图 47 µF 须另核耐压、ESR、纹波、极性和尺寸。|
|KEY、BAT|D4 KEY2 的 1/2 接地、3/4 MR，须核常通对和高度。原板 BT1 有三个焊盘，1/2 均为 VBAT_IN，3 为地。本图 BAT.1 为 VBAT_IN、.2 为地，不能按号套用。保留电池座位置需求，待定电池、座型和极性。|
|JUSB、JTF|D11 J13.6–9 和 D12 J17.10–13 为壳脚，J17.9 为 CD。仍缺座型、定位尺寸、出线及插卡方向和 CD 常态。|
|UETH、L6、Y1|待核后缀、QFN40 散热盘和 .30 经 L6 至 .21 的稳压要求。原板 L3 与候选推荐盘距不同，须核 2.2 µH 料号及饱和电流。Y1 的 1/3 接晶体、2/4 地，25 MHz 3225 尚缺负载电容、ESR 与壳脚确认。|

**X3.79/81/82/85/86/87/88**　核心板 K19 J31、底板 D3 J3 同号均空脚，无不接叉。原板 J3 空网，[核心手册表 1.10.3](https://docs.alinx.com/wiki/AMD-SOM/MPSoC/ACU5EV-1/ACU5EV-SoM-User-Manual.html) 未列信号。保留七个 TBD，等目标版次明确。

实测、上电、制束、PCB 布局布线与投板均为 `NOT_RUN`。未改固件、XDC、单轴工程或 #99。
