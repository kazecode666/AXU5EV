# HW-01 · 原生原理图复核记录

> 初版历史记录，以下 ERC、预算和 PDF 属于 [0cbdb72](https://github.com/kazecode666/AXU5EV/tree/0cbdb72345c9e0e57fe21dcada0fda2a71eef3d0/coordination/reports/hw01_dual_axis)。现行 [R2 图](HW01_Schematic.pdf) · [电气复核](10_R2_review.md) · [差异与 ERC](11_R2_checks.md)。

[14 页客户端导出](https://github.com/kazecode666/AXU5EV/blob/0cbdb72345c9e0e57fe21dcada0fda2a71eef3d0/coordination/reports/hw01_dual_axis/HW01_Schematic.pdf) · [页码索引](README.md) · [接口与线束](07_function_pins.md) · [取舍](08_decisions.md)

## 检查结论

嘉立创 EDA 专业版 4.1.99 实际打开 14 页，原生 `sch_Drc.check`、JLCEDA 网表导出、整册 PDF 均已完成。**ERC 未通过**。本机 `D:\Project\PCB\ACU5EV-DualAxis` 下 Carrier 为交付工程，Carrier.erc.json、Carrier.net.json 为原生输出，verify.py 为逐针核对。没有 PCB 文档。未授权修改的项目均不作为输出目录。

| 检查 | 结果与处置 |
|---|---|
| 工程与符号 | 项目格式验证 0 错误、0 警告。嵌入符号和已选候选封装，采用逻辑参考位号。符号内数字依引脚定义，图符上下顺序不代表物理朝向 |
| 网表 | 224 个有位号对象，218 个具名网络，980 个有网端点与设计输入一致。独立复核也得到相同端点组。91 路功能、20 个电源、154 个地、198 个明确不用、17 个未定义共 480。实际核到 X1–4、转换脚、JA/JB、JAD、UETH 及外部八路。核对没有替代器件额定或回流证据 |
| 原生 MISSFOOTPRINT | **61 条 fatalError**。J10、WA、WB 为外部线束符号，不应装上底板；余 58 处尚未绑定。未用虚构封装消错，已绑的 163 处也只到候选级 |
| 原生 CHECKFLOATPIN | **1 组警告，29 个针脚**。X3.32/34/79/81/82/85–88，X4.7/9/31/39/49/93/97/98 未定义。模块 J10.2–16 偶数脚及 WA/WB.25/26 对应 12 个待证返回。全部保留开路，不能作为接线指令 |
| NC 与离线工具差异 | 离线工具列出 366 个无网脚，逐项对照 337 个客户端 NO_CONNECT 属性与空网，剩 29 个如上。X1 已用 40 脚全是 DGND，符合逐针表。VBUS 离线工具报缺独立电源旗标，实际为 JUSB.1 直接到 UBR.7/8 的局部线，不跨页；USB_3V3、DC_IN 同为局部直接连接。未全局屏蔽规则 |

**未绑定清单**（按 EDA 位号）。X1–X4；电源与无源 C1/4/7/8/9/12/15/16/17/20/23/24/26/27/28/29/30/38/41/45/47/49/51/72、D1–10、F1、JIN、L1/2/3/6；启动调试 SW1–4、BAT、KEY、UBR、JUSB、UTX、USD、JTF；网络 UETH、Y1、JNET；板外 J10、WA、WB。大电容的耐压与直流偏压、功率件损耗、具体连接器外形及键向尚缺，不能用同针数直接替代。

## 01 与 02 · 机械、定额及并联回流

- K18–19 与 D2–3 同号配合。[Panasonic 头](https://industry.panasonic.com/global/en/products/control/connector/base-fpc/number/axk6a2337yg)和[座](https://industry.panasonic.com/global/en/products/control/connector/base-fpc/number/axk5a2137yg)均有定位柱，120 位、0.5 mm、配合高度 3.0 mm。只读 B-E Allegro 文件能检出 AXK6A2337YG 库标识，未取得可核对的同孔基准坐标和旋转。核心 80×60 mm、孔距 70×50 mm、孔径 3.175 mm 不能推出四座 XY。需带公差孔位、定位柱与推荐焊盘、双面器件净空及固定件叠高图。121/122 不入网，旧叠图距离不作坐标。
- JIN.3 为正，JIN.1/2 回 DGND。D19 两只 B340A 并联改为单只足额 D1 候选，后接 F1。下表是**敏感性算例**，并非实测或工作额定。核心单独用 14/26 W 持续/峰值包络，底板 V5 计 AN706 0.12/0.26 A、驱动逻辑 0.04/0.13 A、P65 0.025/0.09 A。V3V3 暂分配 0.36/0.94 A 给 PHY、卡与转换器，V1V8 0.085/0.265 A 给 66、PHY IO 和电平转换。两轴高压及驱动自身供电不计入，风扇未装。USB 桥取 VBUS。低压 PHY 和 P65 不二次累加。

| 算例 | 持续 | 峰值 |
|---|---:|---:|
| 入口与压降假设 | 12.0 − 0.40 V | 11.4 − 0.60 V（输入 −5%） |
| 核心输入电流 | 1.207 A | 2.407 A |
| 三路输出功率合计 / 假设效率 | 2.266 W / 87% | 5.979 W / 80% |
| 底板输入电流 | 0.225 A | 0.692 A |
| 入口总电流 | 1.43 A | 3.10 A |
| 对 3 A 名义输入的差额 | +1.57 A | −0.10 A |

仅提示上轮 2.58 A 算例不能证明 3 A 足够。负偏差时 10.8 V 能否满足核心最低输入仍未知。若按 D1 压降 0.45 V 估，峰时约 1.40 W；其余 0.15 V 留连接器、线束、保险及铜损。V12 输入可见 47+3×22≈113 µF，若在 1 ms 上升 12 V，仅这部分理想充电平均约 1.36 A，未含核心和后级，不能直接叠作稳态。14 个并联正端承受核心支路，均分峰值 0.172 A/脚；X4.105/106 等邻近地与其他地脚共同回流，不能把 154 个地脚等分当降额证据。需触点并载曲线、压降、上电波形、F1 时间电流和实耗。若暂用 S02 容量比较，5/3.3/1.8/1.2 V 峰值余量分别 0.52/0.56/0.235/0.06 A，不代表热设计合格。

P5/P33 用 D19 ETA8156FT2G，P18 用 ETA1471FT2G，六脚参考符号分别按 D19 U2/U4/U3，BST、FB 前馈、输入输出滤波逐路独立。分压名义 5.10、3.318、1.797 V；V5 的 5.10 V 与模块容差须核。P65 取 [SPX3819 固定版](https://www.maxlinear.com/ds/spx3819.pdf) 1.2 V，4 为可选 BYP，当前明确不装旁路，与可调版 ADJ 区别。按 5.1 V 输入，90 mA 时约 0.351 W，缺铜面积与热阻。手册 §3.18 的 65/66 默认 1.2/1.8 V 与本稿一致，实装读数未知。K20 与 [DS925](https://docs.amd.com/r/en-US/ds925-zynq-ultrascale-plus/PL-Power-On/Off-Power-Supply-Sequencing) 推荐辅助轨先于 VCCO，掉电反向；等推荐电压可同时爬升须满足数据手册条件。65 独立、66 与 IO 同轨，均缺相对 VCCAUX 的实际证据。EN 上拉不等于就绪。

## 03–08 · 器件和实物边界

- 03 按 D4/11/12。调试默认建议 0000，TF 仅 0101，1110 不支持。BAT 限选装，未装时 X3.73 仅留本地电容，核心空置限制待核。KEY 只拉 MR，PS_POR_B 经 D10 至 PHY。UBR 按 [CP2102-GM QFN28](https://www.silabs.com/documents/public/data-sheets/CP2102-9.pdf#page=12) .4/5 D+/D−、.6 VDD、.7/8 REGIN/VBUS、.25/26 RX/TX；UTX 按 [TXS0102 DCU](https://www.ti.com/lit/ds/symlink/txs0102.pdf) .3/6 1.8 V，.7 3.3 V。USD 按 [TXS02612 RTW](https://www.ti.com/lit/ds/symlink/txs02612.pdf) .5、.17/21 分域，.24 低。EP 在图中单列为 29/25，需对供应商焊盘号。开关 SW1–4 是四个逻辑触点，合并实体拨码时须核脚序。
- 04 按 D7、ALINX §3.5、[JL2121-N040I 资料 DS009 v1.09 预备版](https://pdf.elecfans.com/p/10990261.html)第 3 章。32 ENB_LDO 管 **IO 内部稳压**，R47 上拉，.28 从 V1V8 经磁珠供电；.29 是 3.3 V 输入，.30 REG_OUT 经 L6 至 PHY_DVDDL，再滤至 PHY_AVDDL，0.9 V 开关支路与禁用 IO LDO 可以并存。原图 R111 接地，对应本稿 R49 下拉 SEL0；R48 上拉 SEL1。不是两根都上拉。R50/51 与灯负载对采样电平的影响未签核。B-E 文件可见 JL2121D-N040I 库名和 JL2121-N040I 字样，不能凭库名定实装。需后缀正式资料、复位采样阈值、电感与低压轨稳定性、HR911130A CT/屏蔽与 LED 脚序。未使用 RTL8211F 或 PL 口的独立电路。
- [只读 R5 配置](../../../firmware/r5/ethernet/jl2121.inc) 只接受地址 1，保留绑带延时。新板拟沿用 PHY 收发各 2 ns，不叠加 PS 延时。这不能证明其他映像、实物绑带或实际总时序。核 Y1 负载及 D10/RC 释放窗口。
- 05/06 采用 [SN74LXC8T245PW](https://www.ti.com/lit/ds/symlink/sn74lxc8t245.pdf) TSSOP24，.1=3.3 V，.23/.24=5 V，.11–13 地，每片各供电脚 100 nF。1、2 号转换器 DIR 高，3 号低。Q 的 B/E/C 为候选 1/2/3，待按实物料号复核。停 PWM 仅撤销第一组，CTRL_EN 高且两侧有电时可保留反馈，CTRL_EN 低则反馈无效。板上 Jx.25/26 已布入逻辑网，JB 到 B 驱动线束仍属拟接。
- 07/08 按[逐针表及返回候选](07_function_pins.md)。模块 JAD.39/40 与原板不同，R82 标 DNP，默认不装不等于已证明可工作。需目标模块版本、稳压输出与 D3V3 连通关系。J10 返回端与两驱动参考关系是两轴共享采样的共同缺项，其余如 B 轴标定只影响对应通道。
