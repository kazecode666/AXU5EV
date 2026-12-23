# R7 · 驱动、反馈、采样与基础接口的改图决定

[原厂整板](17_R7_board.md) · [电源压力工况](19_R7_power.md) · [PHY 订货与封装](24_R7_phy.md)。以下均为改图前判据，底板尚未做带载、热插拔、时序或上电试验。

## 两轴控制口

本地《J16-MBDL4 V0.3》单页 A3、`hardware/v0.1/pcba/assembly_top.png`、`pin_connections.csv` 及 `docs/writing/interface_board_static_test_record.md`（2026-11-20），对读《YXPHM-MBDL4驱动板原理图.pdf》p1、《YXPHM-MDBL4电机驱动板硬件说明书.pdf》pp.10–12、15 图 3-6。J16 记录来自用户万用表与 VIO，MBDL4、母线和电机未接。C10.1/C11.1 早期读数 3.285/5.01 V，J2.1 空载高 5.092 V，禁止后 0.002 V。ENCON 5.093 V、F_Reset 5.095 V。QEPA 外激时 R30 两端约 3.306 V，VIO 高低可切换。不同步测点不相减。其余四个反馈高态、驱动真实负载和 B 轴无等价实测。保留 A 的 J16 映射、两使能、三组方向与外形，B 路镜像电气定义，软件未分配。

### 为什么暂不换更强的 5 V 级

- U1 每路经排线、驱动 R6/7/19/20/31/32 的 300 Ω 到 CA-IS3211 输入，R8/9/23/24/33/34 各 1 kΩ 跨二极管。六路 CATH 共用 Q7（标 J3Y），另有 R97 5.1k、D15、C51 0.1 µF、R99 NC。Q7 由 EN 和故障链决定，不能视作理想地。采用 [CA-IS3211 v1.09 §6.3、6.9、9.3](https://e.chipanalog.com/Public/Uploads/uploadfile/files/20250123/CAIS3211datasheetVersion1.09en20250122.pdf#page=19) 的推荐 7–16 mA，跨温应低于 16 mA。IFLH 1.5/2.8/4 mA 只用于翻转。厂商单串阻算例没有研旭的并联分流。
- 以底板 DGND 为参考，ΔV=VOH−I线×R线−VCATH，VCATH 含 Q7 和共用返回压降。IF=(ΔV−VF)/Rs−VF/Rp，I线=IF+VF/Rp，I输出=I线+VOH/10k。VF 的 1.8、2.1、2.4 V 是 10 mA 数据，7 mA 处图 6-5 约 2.06 V。固定 VF 算例只作灵敏度比较。
- [SN74LXC8T245PW §6.5、6.10、图 6-1](https://www.ti.com/lit/ds/symlink/sn74lxc8t245.pdf) 约 9 mA、5 V、25°C 读 VOH≈4.91 V。原 4.91−0.20、VF=2.10、忽略线损得到 6.60 mA，输出实际供 9.19 mA。4.5 V、−32 mA 测试点只保证 3.8 V，不用典型图作多路同时驱动下界。

|示例 / 约束|结果|意义|
|---|---|---|
|每根去线 0.5 Ω，公共回线合成 0.25 Ω，Q7 暂取 0.20 V，VOH=4.91 V，VF=2.10 V|按 n 路同时高，I线=(4.91−0.2−2.1)/(300+0.5+0.25n)。n=1/3/6 得 IF≈6.58/6.56/6.54 mA|六路只作压力算例。约 52 mA 汇流且另有指示支路，Q7 饱和压降可能继续上升|
|同一 VOH、VF=2.06 V，三路|IF≈6.74 mA。7 mA 需要 ΔV≥4.778 V|线短仍不能证明导通|
|VF=2.40、Rs=315、Rp=950|要到 7 mA 需 ΔV≥5.401 V|即便 5.25 V 零损也不足。阻差假设 ±5%，需要目标驱动和温度证据|
|VF=1.80、Rs=285、Rp=1050，ΔV=5.25|IF≈10.39 mA|当前主要是下限风险。若另加电压，须同时控制上限、断线和反偏|
|假定把高侧输出电阻降为零，仍取 5.0 V、0.20 V、VF=2.10 V|IF≤6.90 mA|单纯增强 5 V 缓冲不能闭合最差工况|

**比较**　保留每轴 1 片 PWM 八路 LXC 和 2 片控制/回读 LXC。备选 [UCC27524AD 双通道](https://www.ti.com/lit/ds/symlink/ucc27524a.pdf) 每轴需三片，独立 EN、4.5 V 起供、TTL 输入，能降低源阻，但禁用主动低、EN 有内拉，边沿和上电故障模型都会变化。若另设约 6 V 专轨，最差下角仍需验证总压降小于约 0.60 V，且高角须满足 ΔV < 1.8 + 285×(0.016+1.8/1050) ≈ 6.85 V。该区间还需扣除电源公差、线缆振铃及实装 VF 散布，不能把 6 V 送到 LXC 的 5.5 V 端或 REL/EN。新增供电、阻尼、上电钳位与板间高态兼容尚未经证实。本版保留兼容链路用于低压评审，**不放行功率 PWM**。若负载实测不能在全工况达到推荐范围，重开专用电流输出或专轨缓冲设计，不改研旭板。

### 禁用和时序

1. 高阻配置期靠两组 NPN 基极下拉和 4.7 kΩ 关断 OE，PWM 端 R84–95 各 10 kΩ。Q7 关断时六路齐接、忽略 D15 压降，R97 抬高后端电位约 5×10/(6×5.1+1.3+10)=1.19 V，不能当作确定的逻辑零。掉电、半插及只连一路须另测。R92/R94 下拉 REL/EN，F_Reset 由驱动 R106 上拉。禁止在复位输出低时随意撤去 CTRL_EN，释放会形成清锁存边沿。
2. 首次使能条件为两侧电源稳定、PWM 六路预置低、REL/EN 低、F_Reset 高，先开控制组并确认反馈有效，再另行授权控制或 PWM。CTRL_EN 低时 U2/U3 同时高阻，ERRI/U 低有效及 QEP 均无效，不能用默认值判无故障。PWM_EN 独立，禁用 PWM 不等于停机或切断功率。失电时验证 OE、反灌和第一/最后脉冲。
3. LXC 3.3→5 V 的 A→B 工作到 85°C 时最大 6.5 ns，到 125°C 为 7.5 ns，B→A 对应 8.5/9 ns。CA-IS3211 规定条件下 tPLH、tPHL 均 40–105 ns，脉宽失真≤35 ns、器件差≤25 ns，测试 IF=10 mA、15 V、1 nF、20 kHz/50%。两级仅作预算相加上限 112.5 ns，未含线缆、负载、功率管和实际 IF，不能据此签核死区。按不同器件独立极端，示例 1 µs 命令死区扣 65+7.5 ns 仅余 927.5 ns，再扣线差及关断尾流。脉宽按同器件失真与 LXC 单边差估最多缩短 42.5 ns，再扣线与过阈时间。需扫最短脉冲、首次使能、C51 充放电及两轴同时翻转，捕获 VOH、CATH、Rs 两端和实际输出波形。测量 IF 要扣除并阻电流。

## 采样与返回边界

JAD.2 供 V5，1/37/38 为 DGND。按 [AN706 说明](https://docs.alinx.com/wiki/AN/AN706/AN706-User-Manual.html)、[2015 参考图](https://coulston.github.io/Advanced-Digital-Design/techDocs/AN706%20Schematic.pdf) 及 [A 轴无功率采样记录](../../../verification/experiment/an706_board_feedback/20261208/README.md) 区分历史与新线束。参考图 J9.2 经磁珠至 AVCC 也供 1117 输入，输出到 VDRIVE 和 U3.23，J9.39/.40 标 D3V3。两脚与稳压输出、J14 和 VDRIVE 逐点通断及单边掉电倒流未知，R82 保持 DNP，不靠并接两个 3.3 V 源解决。即便断开 R82，数字输入保护结构仍可能反向供电。配合基准见[装配图](18_R7_fit.md)。

- [AD7606 Rev G pp.4–5](https://www.analog.com/media/en/technical-documentation/data-sheets/ad7606_7606-6_7606-4.pdf#page=5) AVCC 4.75–5.25 V。取 VDRIVE 假定 3.3±5%，模块输入高门限最大 2.426 V、低门限最小 0.941 V。对照 [DS925 HD LVCMOS33](https://docs.amd.com/r/en-US/ds925-zynq-ultrascale-plus/PL-I/O-Levels)，按核心 VCCO 最低 3.0 V、VOH≥VCCO−0.4、VOL≤0.4，静态余量约 0.174/0.541 V。反向按 100 µA 的 VOH≥VDRIVE−0.2、VOL≤0.2 对 2.0/0.8 门限为 0.935/0.60 V。此为阈值预算。另需核 VDRIVE 高角相对 PL 输入允许上限、模块实际输出、无电时钳位电流和同时翻转的地弹。禁止以 5 V 数字口代入。
- 7 出为 OS[2:0]、CONVST、RESET、CS 和 RD，18 入为 DB[15:0]、BUSY 和 FIRST。保留原有效 25 线，不把闲脚再接到两轴。旧单轴 CH4 曾接 Idc，新定义为 B.Vdc，两轴均不接 ADC.4。
- IU/IV/IW/Vdc 顺序，WA.1/2/3/5 → J10.1/3/5/9，WB.1/2/3/5 → J10.11/13/15/7。八个相邻返回为 A .2/.4/.6/.10、B .12/.14/.16/.8。参考图同一模拟地，L2 又关联数字地。WA.25/.26、WB.25/.26 各自标 GND。共 12 个端点要逐端核到各自 PWM.25/.26、功率负端、另一轴、J9 地及仪器屏蔽。历史换跳线和公共地后改善不能证明具体回路。禁止把返回线画成已证实星点或隔离，禁止据此制束。

## PS GEM3

以 [ALINX §3.5](https://docs.alinx.com/wiki/AMD-Dev-Board/MPSoC/AXU5EVB-E/AXU5EVB-E-User-Manual.html)、D7 与 [JLsemi DS009 v1.09 Preliminary](https://pdf.elecfans.com/p/10990261.html) 表 1、7、10、16、23，图 2、3、17、18 交叉核定设计候选 **JL2121-N040I**。目标实物仍须查顶标。普通版 REG_OUT 为 Buck，D 后缀为 LDO，不能凭相近库名、管脚或 ID 替代。保留 D7 的 2.49 kΩ 1% 对地偏置，EP41 接地。[软件](../../../firmware/r5/ethernet/jl2121.inc)固定地址 1、掩码 0xfffffff0 比较 0x937c4030、保留绑带延迟，不能区分全部后缀。

|电路|R7 决定|
|---|---|
|RGMII 与时延|.22 上拉、.27/.26 下拉至 001，.24/.25 上拉，各加 2 ns。保持 PHY 单侧延时，PS 端不得再叠加。125 MHz 双沿间隔 4 ns，仍需时钟偏差、输入建立保持和互连实长预算。表 7 与 LED 表内拉描述有异，拨值以外阻和锁存复核|
|供电|.32 外拉高关闭 IO LDO，.28 由 L4 供 PHY_IO18。按表 7，外供时 V_SEL 被忽略，仍保留 .34 高/.33 低，不能据 10 判断实际 IO 电压。UETH.29 的储能 C47 移到 V3V3，.28 C45、.21 C49、C47 均按图 17 取 4.7 µF。.30 经 L6 至 .21，L7 再到 .3/8/38，C51–53 各 100 nF。L5 后 .11/.40 分别 100 nF，.21 及 .29 近脚旁路，实测 0.9 V、磁珠压降、启动及环路|
|复位|D7 D9 / R6 D10 加 100k 与 10µF，热复位放电冲击核心 GPO3，且二极管正向压降叠加 VOL。改用 [TPS3808G01DBVR](https://www.ti.com/lit/ds/symlink/tps3808.pdf) 独立开漏，6 接 V3V3 加 100 nF，2 地，3 接整形后的 POR_BUF，5 监测 PHY_IO18 经 2.94k/1k（0.1%、25 ppm/K）分压，4 悬空，1 接 PHY_RSTN，R46 10k 上拉至 PHY_IO18，撤 D10 与 C41。省去大电容和另一个开漏逻辑门|
|时序边界|名义门限 0.405×3.94=1.596 V。计 ±2%、65 K、±25 nA、迟滞 3%，上行约至 1.683 V。G18 最迟可能要 1.74 V，低角可能不释放。所选门限仅启动计时。两输入有效后延迟 12–28 ms，若其余电源或时钟比计时起点迟超 2 ms 就不能保证 10 ms，须量 0.9 V、IO、晶体及 .12；热复位低至少 1 ms，SMI 在释放后再留 10 ms。现有驱动上来即访问 PHY，须验首次访问时刻。V3V3 过早失电时开漏也会失效，需复查棕断。|
|磁口|[HR911130A Rev B 图纸](https://hrdzen.oss-cn-beijing.aliyuncs.com/202601/1ba07be89265140.pdf) 及 BRD J6。四对正负 2/3、4/7、5/6、8/9。1 中心抽头网络，10 内部端接引出，15/16 屏蔽到 DGND，11→12 经 R50 到 .34，.33→14→13 经 R51 到地。上电实测 .32–34 与两灯负载、复位采样和 1.8 V，不能仅凭默认 LED 模式推断锁存。磁口 0–70°C 限制整机，不从工业级 PHY 外推|

## 备电、复位与指示

K19 J31.73 同名 VBAT_IN 直达 K2 U3 Y18，图中没有串联切换或充电器。按 [AMD UG1075 表 1-4，p25](https://docs.amd.com/api/khub/documents/k38T6kZ59QxjypJdQzD_KQ/content#page=25) 不用 VCC_PSBATT 接地，去除 BAT、C29、R83，直接并入 DGND。MR 是 J31.75 经 R25 上拉到 V3V3、KEY 对地，独立于该脚。备电取消后不保断电计时。

新增 [Würth 150060VS75000 绿灯](https://www.we-online.com/components/products/datasheet/150060VS75000.pdf) 与 1.5 kΩ 串联，从 V3V3 到地。按 VF≈2.0 V 估约 0.87 mA，低电流可见性和极性待装配试核。卡座、USB 及风扇方案分别见 [TF](23_R7_card.md)、[Type-C](21_R7_usb.md)、[散热](20_R7_fan.md)。
