# R7 · PS 调试口选型与单边供电

## 保留的功能

原厂《AXU5EVB-E开发板用户手册》p7、39 及《安装串口驱动》p1 给出 Mini-USB、CP210x 串口驱动及线缆用法。《AXU5EVB-E开发板原理图》D11 上半页 J13 → U34 CP2102-GM → U33 TXS0102DCU → D3 J32.86/.92 对应核心图 K19、K3 的 PS UART0。U34 取总线电，R56 上拉复位，C55/C57 旁路。U33 取底板 3.3/1.8 V，C169/C168 旁路。下半页 PL 串口独立，可裁去。R6 网表 JUSB、UBR、UTX 与这条 PS 链路一致，C74/C75 补 REGIN 输入旁路。保留先插调试线枚举，再开 12 V 观察启动日志的能力。不连 DTR/RTS 到复位，不变更 MIO、JTAG 或软件。

| 候选 | 核查与取舍 |
|---|---|
| 复用 [CP2102-GM，QFN28](https://www.silabs.com/documents/public/data-sheets/CP2102-9.pdf#page=9) + [TXS0102DCUR，VSSOP8](https://www.ti.com/lit/ds/symlink/txs0102.pdf) | 可复用原板电路和封装。TXS 自动双向对两条固定方向的 UART 无额外收益。仅底板供电时 B 侧仍带电且有内部上拉，桥片断电注入存疑。改为 B 取桥侧电源还需处理 VCCA ≤ VCCB 条件和斜坡。GM 表 6 与 N 表 3.6 内部稳压输入工作上限均 5.25 V。|
| [CP2102N-A02-GQFN24，4×4 mm](https://www.silabs.com/documents/public/data-sheets/cp2102n-datasheet.pdf#page=30) 直连 | N 系列仅此封装有独立 VIO（5 脚）。表 3.1 要求 1.71 V ≤ VIO ≤ VDD，VIO 不到 1 V 时 GPIO 未定义。VDD 取 USB、VIO 取底板 1.8 V 时两种单边供电都不能保证正常。双轨都取底板则要保证上下电顺序，USB 先接也不能先开串口。放弃直接跨域。|
| 选 [CP2102N-A02-GQFN28](https://www.silabs.com/documents/public/data-sheets/cp2102n-datasheet.pdf#page=2) + [TXU0202DCUR](https://www.ti.com/lit/ds/symlink/txu0202.pdf#page=4) | QFN28 5×5 mm，VIO 内接 VDD。沿用桥片主要脚序，仍有 CP210x VCP。新增 USB 专用 LDO，改固定方向、具有断电高阻功能的转换器，保留单端上电便利。代价是增加器件、静耗及电源检查，需换桥片焊盘和 UTX 符号。QFN20 同样没有独立 VIO，又要更换全部引脚设计。|

[Silicon Labs Rev 1.5 表 4.5](https://www.silabs.com/documents/public/data-sheets/cp2102n-datasheet.pdf#page=26) 默认 VID/PID 为 10C4/EA60，配置 0x80，Max Power 0x32 即 100 mA，序号按芯片唯一 ID。COM 号、器件描述、多板识别及主机侧驱动需复测。只用两根 UART 数据线，禁用硬件流控。可核采购项包括 [卷带 QFN28R](https://www.digikey.com/en/products/detail/silicon-labs/CP2102N-A02-GQFN28R/9863483)、[TXU0202DCUR](https://www.digikey.com/en/products/detail/texas-instruments/TXU0202DCUR/16677096)、[TPS70933DBVR](https://www.lcsc.com/product-detail/C89347.html) 和 [TI TPD1E05U06DPYR](https://www.lcsc.com/product-detail/C436349.html)。不以网页库存保证交期，不按同名跨厂替代。

## JUSB、板边与静电

选 [GCT USB4105-GF-A](https://www.digikey.com/en/products/detail/gct/USB4105-GF-A/11198441)。按 [原厂 USB4105 B4，2023-12-18，图纸第 1 张](https://gct.co/files/drawings/usb4105.pdf) 使用标准 0.95 ±0.15 mm 壳脚，不能直接换 -060 或 -120。16 触点的四对电源/地各自共焊尾，12 个 SMT 盘，另有 4 个壳脚和 2 个定位孔。以下均为元件面俯视、插口朝下、板边中心为原点，向右为 +x，向板内为 +y，单位 mm。推荐图公差 ±0.05。

| x 从左到右 | 焊尾和去向 | y 及形状 |
|---|---|---|
| −3.20、−2.40 | A1/B12 地、A4/B9 VBUS | 7.355，0.60×1.15 |
| −1.75、−1.25、−0.75、−0.25 | B8 SBU2 空、A5 CC1、B7 DM、A6 DP | 7.355，0.30×1.15 |
| +0.25、+0.75、+1.25、+1.75 | A7 DM、B6 DP、B5 CC2、A8 SBU1 空 | 同上 |
| +2.40、+3.20 | B4/A9 VBUS、B1/A12 地 | 7.355，0.60×1.15 |
| ±4.32 | 后壳脚接 DGND | 6.78，镀槽 0.60×1.70，盘 1.00×2.10 |
| ±4.32 | 前壳脚接 DGND | 2.60，镀槽 0.60×1.40，盘 1.00×1.80 |
| ±2.89 | 塑料柱孔 | 6.28，Ø0.65 无镀 |

尾盘中心由 2.60 + 4.18 + 1.15/2 推得。壳口与板边齐，外壳宽 8.94、深 7.35、高 3.31，插接中心高 1.73。配合图给出插头高最大 6.5、肩至壳口最小 1.85。按居中插头估算，板外下方需让出至少 1.52，上方至少 4.98，另加装配公差。面板厚度、内缩量和护套尺寸需拿目标线缆复核，不能凭 1.85 直接定板边开孔。校核插入力 5–20 N 时壳脚焊接及附近支撑。

按 [Microchip AN1914 p2–4 图 1–3](https://ww1.microchip.com/downloads/aemDocuments/documents/OTH/ApplicationNotes/ApplicationNotes/00001914B.pdf#page=3)，CC1、CC2 各自 5.10 kΩ ±1% 到 DGND。A 面或 B 面有效 CC 对应线上 Rd，各方向 D+ 都进 UBR.4，D− 都进 UBR.5。双面同名数据脚贴座合并，后段走一对连续参考面的 90 Ω 差分路径，勿拉长支线。无 PD、USB 3.x、主机及充电用途。外壳四脚就近接地，放电电流避开采样回线。电脑与控制板有导电地连接。

DP、DM、CC1、CC2、VBUS 各一只 [TI TPD1E05U06DPYR，表 4-1、§5.4、DPY0002A](https://www.ti.com/lit/ds/symlink/tpd1e05u06.pdf)，1 阴极接被保护网，2 阳极接 DGND，贴座先经过箝位点，地回路最短。盘 0.30×0.50，中心距 0.70，1 在左。反向工作电压 5.5 V，典型 0.42 pF，2.5 V 时漏电最大 10 nA。器件 IEC 额定不能代替整机放电、引线残压或持续过压试验。

## 桥侧电源和 VBUS 检测

[USB Type-C R2.0 §4.4.2](https://www.usb.org/sites/default/files/USB%20Type-C%20Spec%20R2.0%20-%20August%202019.pdf#page=141) 指出轻载 VBUS 可达 5.5 V。选 [TPS70933DBVR，表 5-1、§6.5、§8](https://www.ti.com/lit/ds/symlink/tps709.pdf) 单独产生 USB_3V3，具反向电流保护。DBV0005A 跨距 2.60、节距 0.95、盘 1.10×0.60。顶视左列 1 IN 取 VBUS、2 地、3 EN 按厂商允许悬空自启，右下 4 NC，右上 5 OUT。避免 EN 直接承受热插拔尖峰。C74/C75 输入 1 µF + 100 nF。

- [CP2102N 图 2.3、2.5，表 3.1、3.6、3.7、3.10](https://www.silabs.com/documents/public/data-sheets/cp2102n-datasheet.pdf#page=6) 组合用法为 USB 取电，外置稳压。UBR.6 VDD 与 .7 VREGIN 都接 USB_3V3，每脚就近 4.7 µF + 100 nF。R26 改 1 kΩ 至同轨给 .9 RSTb 上拉，上电或失电复位时芯片主动拉低，低态支路约 3.5 mA 以内。C32 改接 USB_3V3，C33 仍接 V1V8。输出合计名义 9.7 µF，外置 LDO 要求有效 1.5–47 µF、ESR 0–0.2 Ω。按实料核偏压、温度、老化和安装电感。V5、V3V3 均不得与 USB 两条电源并联。
- 计算窗口取座端 4.30–5.50 V、调试支路暂按 50 mA、−40 至 85 °C。典型双向 115200 时桥片 9.5 mA，另计 USB 上拉最大 230 µA、转换器、分压、复位及上拉。50 mA 是留量估算。LDO 在 50 mA 压差最大 0.65 V。按 3.3 V ±1% 再叠加线、负载调整 10、50 mV 得 3.207–3.393 V，低端输入差仍 0.907 V。最大约 (5.50−3.207)×0.05 = 0.115 W，另加地电流。手册负载调整是在 4.8 V 测得，组合值是预算，需复测低线、低温、挂起及插拔。
- UBR.8 取 VBUS 经 22.1 kΩ 上臂、47.5 kΩ 下臂至地分压。按各 ±1% 加温漂 100 ppm/K × 65 K 合并 ±1.65%，空载 2.904–3.793 V。靠近判高门槛、输入低于 VIO 时计 1.1 µA 漏电仍 ≥2.887 V，较 VIO−0.6 最坏 2.793 V 余约 94 mV。高于 VIO 时输入漏电模型变为 0–150 µA，不能把此值外推至门槛以下。稳态高端低于 VIO+2.5 或 5.8 V 极限。VBUS 未供电按 0 V 时低态漏电约 17 mV 量级，热拔后需计输入电容残压。上电 VIO 仍为零时分压瞬值可能超过 2.5 V，手册 §2.3 专门说明该例外依靠分压限流，上臂短路电流上界约 253 µA。需测启动和反复插拔。
- 座端只直挂 1.1 µF，LDO 后的 9.7 µF 仍需计入充电。按两组均 +10% 初始容差，电容充电量估算 1.10×(1.1×5.5+9.7×3.393) ≈ 42.9 µC，低于 [USB-IF 全速测试 p32 的 50 µC 参照](https://usb.org/sites/default/files/USB-IFTestProc1_3.pdf#page=32)。未计额外正温差、负载瞬态和输入振铃。按 [现行 USB-IF inrush 方法](https://compliance.usb.org/index.asp?UpdateFile=Electrical) 仍需实测插入后至少 100 ms、至少 1 MS/s，按超过 100 mA 的分段最大电荷判定。不能据电容名义值声称合规。

## 引脚、复位和断电隔离

[桥片表 5.1、图 6.2](https://www.silabs.com/documents/public/data-sheets/cp2102n-datasheet.pdf#page=27) 顶视左上起逆时针，EP 地在库中记 29，与 .3 同地。中心跨距 4.80、节距 0.50、盘 0.30×0.95，内端半圆，EP 3.35 方左上 C0.35，不能沿用 GM 的 3.25 方盘。UBR.10 NC，未用的握手、挂起、充电及 GPIO 不引出。UTX 用 [DCU0008A](https://www.ti.com/lit/ds/symlink/txu0202.pdf) 机械尺寸，跨距 3.10、节距 0.50、盘 0.85×0.30。两芯片方向与功能脚均按新手册复查。

| 方向 | 电气路径 | 空闲与限制 |
|---|---|---|
| PS 发 | X4.86 MIO43 → UTX.5 A1 → .8 B1Y → UART_FROM_PS → UBR.25 | 桥 RX 用 68 kΩ 上拉 USB_3V3。低态计外拉 51 µA 加桥弱上拉最大 30 µA，低于 TXU 0.1 mA 测试点。VOH ≥ VCCO−0.1、VOL ≤0.1 对应桥门限 VIO−0.6 和 0.6 V。|
| PS 收 | UBR.26 → UART_TO_PS → UTX.1 B2 → .4 A2Y → UART_RX_18 → 330 Ω → X4.92 MIO42 | 桥 TX 用 10 kΩ 上拉 USB_3V3，低态增加约 0.35 mA，掉线或桥侧暂为高阻时随本域。330 Ω 用于限制 PS 接收端异常钳位及边沿，按 1.89 V 和负偏 1.65% 最多约 5.83 mA，未含过冲。|
| 转换器 | UTX.2 地、.3 V1V8、.7 USB_3V3、.6 OE 经 10 kΩ 接 POR_BUF、100 kΩ 下拉 | OE 由核心复位释放，桥片 URST 保持独立。UTX 允许 OE 取高侧电平，推荐输入最高 5.5 V。|

[DS925 PS MIO](https://docs.amd.com/r/en-US/ds925-zynq-ultrascale-plus/PS-I/O-Levels) 与 [上拉表](https://docs.amd.com/r/en-US/ds925-zynq-ultrascale-plus/DC-Characteristics-Over-Recommended-Operating-Conditions) 给出 1.8 V 域复位默认上拉，VIN=0 时 15–65 µA。原厂 course_s2/01_ps_hello 的 design_1_zynq_ultra_ps_e_0_0.xci 设 MIO42/43 为 in/out、pullup。既有 t11_93_drive/MBDL4_CONTROL 与 an706_control/R03_UNIFIED 的 psu_init.tcl 对 BANK1_CTRL4/5 均写 0x03FFFFFF。保持该配置，PS 侧不再由独立底板 1.8 V 外拉，避免单边反供。TXU 输入典型 5 MΩ 下拉，须确认实际启动链未清除 PS 内拉。

- MIO42 以总负载 100 µA 为核算点，330 Ω 压降约 34 mV。V1V8 与 VCCO_PSIO1 各按 1.8 V ±5%，接收高 ≥1.576、低 ≤0.134 V，门限最严 1.229/0.598 V。[DS925 工作条件](https://docs.amd.com/r/en-US/ds925-zynq-ultrascale-plus/Recommended-Operating-Conditions) PS 输入上界 VCCO_PSIO+0.2，双轨反向偏差只剩 20 mV，须核过冲和掉电，不借 10 mA 单脚限值允许持续注入。
- 反向 MIO43 在 12 mA 测试点 VOL 可至 0.45 V、VOH 最低 1.26 V。TXU §7.5 在 1.65 V 测试点 VT− 最低 0.35、VT+ 最高 1.13 V。实际静载主要是 µA 级输入，手册测试点不同，尤其低态不能据此证明全角点正裕量。需核真实两轨、温度、地差及边沿。桥 TX 在低驱动档 4.75/6.5 mA 下高 ≥VIO−0.7、低 ≤0.6 V，TXU 的 3.0 V 参考点上升最高 1.92、下降最低 0.89 V。中间电压仍需核样。
- K21 U87.27 由 R385 10 kΩ 上拉到 3V3_LDO。[TPS650864 §6.13、p37](https://www.ti.com/lit/ds/symlink/tps650864.pdf#page=17) 的 GPO3 为开漏，低态最大 0.4 V（<2 mA）。用 [SN74LVC2G17DBVR p5](https://www.ti.com/lit/ds/symlink/sn74lvc2g17.pdf#page=5) 整形，核心侧新增一个施密特输入及 100 kΩ 下拉，典型 4 pF、漏电按 5 µA，关电按 10 µA。按源 3.135 V、R385 +5%、其余漏电再留 10 µA，PS_POR_B 高按 (3.135−0.210)×98.35/(98.35+10.5) ≈ 2.643 V 估算，低态上拉电流约 0.36 mA 以内。施密特在 3 V 测试点 VT+ 最大 2.0、VT− 最小 0.8 V。
- 整形后 POR_BUF 同供风扇门、PHY 监控器 MR和 OE。10 kΩ/100 kΩ 以 ±1.65%、OE 吸收 2 µA 计，分支 ≤34.1 µA，高态另留门输入及监控器电流 5 µA，低态监控器 MR 内部上拉按 3.6 V/70 kΩ 另计约 52 µA，低于缓冲器 100 µA 的测试点。V3V3 ≥3.135 V 时得到 OE 高 ≥2.732 V、低 ≤0.093 V（低态反向漏电按 0.1 µA）。对比 TXU §7.5 和 §9.3.2 低轨参考，1.65/2.3 V 时 VT+ 最大 1.13/1.56、VT− 最小 0.35/0.56 V。实测须覆盖缓冲电源起落、POR 阈值和时延。电源间的时序不能仅由 OE 推断。

| 场景 | 预期与待测 |
|---|---|
| 仅 USB | 桥与 UTX B 上电，A 失电。桥 RX 本地上拉，USB 可枚举，UTX 不应强驱 PS。查底板残压、MIO 注入、D± 及 UART 空闲。|
| 仅底板 | 桥与 B 失电，即使 POR_BUF 高也应高阻。未再从板上 3.3 V 拉桥侧信号。查 USB_3V3、VBUS 残压和 PS RX。|
| 两者都有 | POR_BUF 低时 UTX 禁用，高时按固定方向传送。插 USB 不应复位核心。核正反插、枚举/挂起/恢复、复位首字符、错误帧。|
| 双断或任意掉电 | [TXU §7.5、§9.3.4–6、§11](https://www.ti.com/lit/ds/symlink/txu0202.pdf#page=21) 允许任一侧先起。另一侧在工作范围时，任一侧低于 100 mV 或断开保证输出高阻。0 V 时 Ioff 按每脚 ±2.5 µA，浮空测试有额外输入条件。电容放电斜坡、接地弹跳和两个 PS 电源错序仍需测。|

上述为原理图设计与器件计算，未连硬件、下载、热插拔或做整机验证。
