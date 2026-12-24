# S03 · R9 两轴控制与共用采样

[底板 05 页](HW01_R9.pdf#page=5) · [底板 06 页](HW01_R9.pdf#page=6) · [H1 板外核线图](HW01_R9_H1.pdf) · [S07 逐针表](07_function_pins.md) · [负载与电平依据](40_R9_domains.md)

**PWM 口与 ADC 口同为 26 针，禁止混插。** JA、JB 是底板控制口，05 的插合视图缺口向左、1 脚在左上，装配俯视逆时针转 90° 后缺口向南、1 脚在左下，红边对 1。WA、WB 指板外两块 MBDL4 的 ADC 口。A 轴沿用 J16 V0.3 的针序，B 轴拟接。板外返回待核，禁止据此制束。

## 05 · 每轴三片转换器

下表 x 取 A 或 B。采用 [SN74LXC8T245PW](https://www.ti.com/lit/ds/symlink/sn74lxc8t245.pdf) 的 TSSOP24 脚序，.1 接 V3V3，.23/.24 接 V5，.11–13 接 DGND。Ux1、Ux2 的 DIR 为高，Ux3 为低。两轴共用电源与复位许可，各自独立记录使能沿。

| 板端 Jx | 方向与转换路径 | 条件 |
|---|---|---|
| 1–6 | X2 → Ux1.3–8 → .21–16 → UH、UL、VH、VL、WH、WL | 控制已开放且 PWM 获得授权才开 Ux1。每路 5 V 端下拉 10 kΩ，A 用 R84–89，B 用 R90–95 |
| 7–9 | X2 → Ux2.3–5 → .21–19 → RELCON、ENCON、F_RESET | 控制组授权后同时开放 Ux2、Ux3。REL 和 EN 两侧均有下拉，F_RESET 依靠驱动端上拉 |
| 19、20 | ERRI、ERRU → Ux3.18、17 → .6、7 → 各经 33 Ω 至 X2 | 低有效，反馈禁用或掉电时判未知 |
| 21–23 | QEP A、B、Z → Ux3.21–19 → .3–5 → 各经 33 Ω 至 X2 | 与故障输入共用反馈使能 |
| 25、26 | 板端均接 DGND | 仅作控制参考。10–18 和 24 不接 |

PWM_EN 和 CTRL_EN 分别在 **X2 侧**由 1 kΩ 下拉，再经 10 kΩ 串阻驱动 NPN 基极。A 的下拉为 R62/R65，B 为 R77/R80。发射极接地，各集电极经 4.7 kΩ 上拉至 V3V3。集电极改作低有效请求。07 的 UINV 整形、UFA/UFB 记录授权，UOE 直接驱动六片 .22。欠压或 POR 撤销 DRV_READY，先关闭控制，再清 PWM。恢复时抛弃旧帧和旧状态，公共许可、偏置自检与 ADC 重置验帧通过后，先给本轴 CTRL_EN 新沿。确认本轴 CTRL_FB_N 由高变低且反馈重新有效，再给 PWM_EN 新沿。详见[联锁](36_R9_grant.md)。首次开放控制组前要求供电稳定、PWM 和 REL/EN 预置低、F_RESET 高，避免释放复位时误清故障。CTRL_EN 低时不能从 ERR 或 QEP 推断设备状态。

[驱动电流核算](40_R9_domains.md)计入了 MBDL4 的共用 Q7/CATH、300 Ω 串阻、1 kΩ 并联分流与底板下拉。三路同时高的算例从 R8 的约 6.74 mA 升至标称 7.07 mA，低角降至 6.65 mA，仍低于 [CA-IS3211 推荐范围](https://e.chipanalog.com/Public/Uploads/uploadfile/files/20250123/CAIS3211datasheetVersion1.09en20250122.pdf#page=6) 7–16 mA。J16 的空载结果不能证明多路同时驱动裕量。既有数字仿真中出现 20 ns 窄脉冲。须核实际线损、VOH、脉宽和延迟，**本版不放行功率 PWM**。V5 升至 5.10 V 后还要核驱动板自身逻辑供电、HC 输入上限、F_RESET 上拉反灌与失电次序。

## 06 · 单片 AN706 的数字口

JAD 选 Samtec TSW-120-07-G-D。与 J9 同号配合，06 标准针序转 180° 后 1 在右下，J10 朝左。JAD.2 供 [V5 设定 5.10 V](35_R9_power.md)，.1/37/38 为 DGND。X3 经 .3–8、.10 送 7 路控制，经 .9、.12、.15–30 读 18 路状态与数据。DB0–15 由八通道共用。其余 .11/13/14/31–36 不接，.39/40 同接 D3V3_MOD。**R82 保持 DNP**，须核目标模块的 1117、J14、VDRIVE、J9.39/40 和单边掉电反灌。参见[模块资料](../../../hardware/axu5ev/an706/README.md)、[原 J15 映射](../../../hardware/axu5ev/an706/J15_MAP.csv)及[插深和支撑约束](37_R9_fit.md)。

## H1 · 八路模拟反馈

仅取调理后信号，两轴 ADC.4 的 Idc 均不接。按《YXPHM-MDBL4 电机驱动板硬件说明书》PDF p10–12、驱动板原理图 p1 和 [AN706 参考图](https://coulston.github.io/Advanced-Digital-Design/techDocs/AN706%20Schematic.pdf)列出待核端子。表内每行各列按 IU、IV、IW、Vdc 的顺序对应。

| 轴 | ADC 信号脚 | AN706 通道 | J10 信号脚 | J10 相邻返回待核 | 驱动返回待核 |
|---|---|---|---|---|---|
| A | WA.1/2/3/5 | CH1/2/3/5 | 1/3/5/9 | 2/4/6/10 | WA.25/26 |
| B 拟接 | WB.1/2/3/5 | CH6/7/8/4 | 11/13/15/7 | 12/14/16/8 | WB.25/26 |

八个 J10 偶数端和两轴四个 ADC 返回脚共 12 个端点。需逐端核对到 J9 地、两轴 PWM.25/26、驱动功率负端以及仪器屏蔽的实际连接，检查地电位差、共模范围和故障电流。不能预设共地或隔离。[AD7606 数据手册](https://www.analog.com/media/en/technical-documentation/data-sheets/AD7606_7606-6_7606-4.pdf#page=15)与数字针序均不能替代通断记录。

各通道按本路原码减独立零偏后乘增益。[A 轴名义推导](../../../verification/experiment/an706_board_feedback/20261208/nominal_gains.md)与[历史记录](../../../verification/experiment/issue93/README.md)只作来源，双轴实际量程、极性及增益仍需分别标定。CH4 现为 B 轴母线反馈，使用 V/count，禁止沿用旧 Idc 的 A/count。

## 保护验收边界

以下是后续控制验收条件，R9 在 R8 两级授权上增加三路状态回读，现有 RTL 尚不识别这些脚，其余保护功能实现和实测均未在本轮开展。

- 共用采样出现 BUSY 超时、首字错位、八字不全或帧过期时，两轴均应撤销运行许可并锁存。需验证采样逻辑停滞时仍有独立关断能力。
- 单独撤销 PWM_EN 可保留 Ux3 回读，但 CTRL 组授权有效也会开放 Ux2。需同时保证 REL/EN 无效和 F_RESET 空闲高。禁用 PWM 不能保证机械停止。
- 本地故障至少撤销本轴许可，是否联停另轴待定。清锁存、驱动复位和重新启动须分离，采样恢复或旧启动命令不能自行出波。
