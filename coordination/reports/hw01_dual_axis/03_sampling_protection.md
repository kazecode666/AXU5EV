# HW-01 · 采样与保护矩阵

[评审包目录](README.md) · [功能逐针表](07_function_pins.md)

## 新板驱动单元 · 每轴单独一组

[逐针展开见 S07](07_function_pins.md)。下图 x=A、B，对应 JA、JB 两个 2×13 PWM 口，同号直通各自 MBDL4。A 沿用转接板 T 连接，B 全部拟接。K18 的 45/46 均为 3.3 V。采用 TI SN74LXC8T245 的 PW 脚序（数据手册 p3），不能套用 RJW。A/B 轴名与转换器 A/B 电压侧分别理解。

```text
X2 PWM 六线 → Ux1.3…8  → .21…16 → Jx.1…6 → PWM1…6
X2 REL/EN/F → Ux2.3…5  → .21…19 → Jx.7…9 → RELCON/ENCON/F_Reset
X2 QEP ABZ  ← 33Ω×3 ← Ux3.3…5 ← .21…19 ← Jx.21…23 ← QEPA/B/Z
X2 ERRI/U   ← 33Ω×2 ← Ux3.6/7 ← .18/17 ← Jx.19/20 ← ERRI/U
+3V3 → Ux1/2/3 各 .1，Ux1/2 各 .2 DIR     DGND → Ux3.2 DIR
+5V  → Ux1/2/3 各 .23/.24                 DGND → 各 .11/.12/.13
PWM_EN  ─ 10k ─ Qx1.B   Qx1.C ─ PWM_OE_N  ─ Ux1.22
CTRL_EN ─ 10k ─ Qx2.B   Qx2.C ─ CTRL_OE_N ─ Ux2.22 与 Ux3.22
每轴各自 Q.B ─ 1k ─ DGND，Q.E → DGND，Q.C ─ 4.7k ─ +3V3
JA.25/26 ─ DGND     JB.25/26 … 拟接 DGND    Jx.10…18、24 空置
```

上图 QEP 三线按 A、B、Z 顺序。两轴 OE 网均冠轴名前缀，不互连。RELCON、ENCON 各侧保留 10k 下拉，F_Reset 空闲高沿用驱动端上拉。Ux1 未用通道 7–8、Ux2 通道 4–8、Ux3 通道 6–8 不引出。按 T，关 Ux1 不切 Ux3，CTRL_EN 低时不能由 ERRI/ERRU 读出故障状态。未新增逻辑。

## 新板采样单元 · JAD 与两套线束

```text
+5V → JAD.2 → AN706 J9.2       DGND → JAD.1/37/38 → J9 同号
X3 → JAD.3…8、10 → J9 同号    OS、CONVSTAB、RD、RESET、CS
X3 ← JAD.9、12、15…30 ← J9    BUSY、FIRSTDATA、DB0…15
JAin.1/2/3/5 → AN706 CH1/2/3/5    JBin.1/2/3/5 → CH6/7/8/4
JAin.25/26 … 返回点 A 待证         JBin.25/26 … 返回点 B 待证
```

JAD 为模块 2×20 座，11/13/14/31–36 空置，39/40 与 +3V3 间暂不装连接件，参考模块由 5 V 在板产生 VDRIVE，实际版本待核。[引脚资料](../../../hardware/axu5ev/an706/README.md)中完整 40 针表用于补足英文表缺页。JAin、JBin 是 ADC 线束端标记，同号接驱动 ADC 座，不另设模拟并地。仅接 1/2/3/5，4 和 6–24 不接。CH 表示模块输入标识，未给出返回端子的物理针号。

| AN706 | 线束 / 驱动 ADC 端 | 参考端（待证） | 单位 | 增益及偏置依据 |
|---|---|---|---|---|
| CH1 | JAin.1 / IA | A ADC.25/26 | A | A-I，独立 U 零偏 |
| CH2 | JAin.2 / IB | A ADC.25/26 | A | A-I，独立 V 零偏 |
| CH3 | JAin.3 / IC | A ADC.25/26 | A | A-I，独立 W 零偏 |
| CH4 | JBin.5 / VDC1 | B ADC.25/26 | V | B-V，不能用旧 Idc 系数 |
| CH5 | JAin.5 / VDC1 | A ADC.25/26 | V | A-V，独立母线零偏 |
| CH6 | JBin.1 / IA | B ADC.25/26 | A | B-I，U 待标定 |
| CH7 | JBin.2 / IB | B ADC.25/26 | A | B-I，V 待标定 |
| CH8 | JBin.3 / IC | B ADC.25/26 | A | B-I，W 待标定 |

物理量 = (原码 − 本路零偏) × 本路增益。[A 轴名义推导](../../../verification/experiment/an706_board_feedback/20261208/nominal_gains.md)与[历史记录](../../../verification/experiment/issue93/README.md)给出 A-I 约 +0.00346791 A/count、A-V 约 +0.00305176 V/count。两者不是本板标定结果。B-I、B-V 缺 B 板独立传感器、调理增益和偏置数据，不复制 A 轴实测或旧 CH4 值。两套 PWM 口的数字地接法不能证明 ADC 参考地兼容。

以下为原接口图及上轮条件，原 J2 指各轴 PWM 口。


## 双轴模拟反馈与返回端

实线表示本轮通道分配或资料明示的数字地连接，虚线表示待确认返回路径或 B 轴拟接数字地。A、B 指两块驱动板。ADC 和 PWM 为驱动板上两个不同的 26 针口。

```mermaid
flowchart LR
  A["A · ADC 1/2/3、5"] -->|IA / IB / IC、VDC1| CA["AN706 CH1/2/3、CH5"]
  B["B · ADC 1/2/3、5"] -->|IA / IB / IC、VDC1| CB["AN706 CH6/7/8、CH4"]
  RA["A · ADC 25/26 GND"] -.- R["AN706 模拟输入返回端 / AGND 待核"]
  RB["B · ADC 25/26 GND"] -.- R
  DA["A · PWM 25/26 GND"] --- D["底板数字控制地"]
  DB["B · PWM 25/26 GND"] -. 拟接 .-> D
  D -.- R
```

《YXPHM-MDBL4 电机驱动板硬件说明书》PDF p10–12 图 3-1-2、表 2-1/2-2 与《YXPHM-MBDL4 驱动板原理图》p1 ADC/PWM 口均标 GND。每块驱动内部两口按同名网理解，图中分列是为追踪线束，不能推定隔离。ADC.4 为 IDC1_ADC，两轴均不接。B 的 ADC.5 跨接 CH4，不能按同号直连。AN706 手册 p4、9–10 的模块结构和数字口 GND 不足以给出模拟返回接点。

**待补**　两轴实际线束的针序与返回端、AN706 模拟端子到 AGND 和数字地的连接图、驱动 GND 与功率负端的关系。未确认前，虚线不作为短接指令。

## 现有转接板接口

```mermaid
flowchart LR
  P["PWM_EN · J30.68 / .73"] --> Q["Q1 → U1 /OE"] --> W["PWM 口 1–6"]
  C["CTRL_EN · J30.70 / .75"] --> S["Q2 · OE_CTRL_N"]
  S --> T["U2 · REL / EN / F_Reset"]
  S --> U["U3 · 输入缓冲"]
  E["PWM 口 19 / 20 · ERRI / ERRU"] --> U
  U --> F["A · J30.62 / .64 或 B · J30.67 / .69"]
```

依据转接板 T 的 PWM_EN_A、CTRL_EN_A、ERRI、ERRU 行及 J16 v0.4。器件位号来自 A 轴，斜线分列 A/B 的控制针，B 轴按候选复制，未证明实装。单独关闭 U1 不改变 U3 的使能。CTRL_EN 低时 U2/U3 同时关闭，不能据上拉判断故障。仍缺两轴关 PWM 时 CTRL_EN、U3 供电与输出有效性的记录。下方保留上轮评审条件，本轮只画现有接口。

## 原有资料与追溯

按本次双轴定义，单片 AN706 共用 CONVST、BUSY、FIRST、DB[15:0]，见[接口主表](01_connector_map.md) J31、K19、D18。通道分工为设计输入，数字总线不能证明模拟线序。

通道 | 新板目标网 | 量纲 | 转接要求
---|---|---|---
CH1/2/3 | A_IU / A_IV / A_IW | A | A 三相，逐根核相序与返回端
CH5 | A_VDC | V | A 母线反馈，独立换算
CH6/7/8 | B_IU / B_IV / B_IW | A | B 三相，逐根核相序与返回端
CH4 | B_VDC | V | 取消 A_Idc 接入，禁止沿用 A/count，独立 V/count 与零偏

两路 Vdc 均指调理后的反馈。模拟口针号、极性及标定值待证。下表为冻结验收条件，未执行实验。T 同[电源树](02_power_tree.md)，B 轴仅候选。

问题 | 设计处理 | 冻结证据要求 | 追溯
---|---|---|---
两驱动参考地 | 分别画 A/B 模拟返回、数字控制地与 AN706 AGND。先查两驱动内部隔离与已有地连接，不直接并接未知参考 | 给出两条反馈回流路径及地电位差、共模范围与故障电流依据。不能证明共参考则先隔离调理 | T GND、各 J2.25/26，CH1–8，[AD7606 数据手册 p15](https://www.analog.com/media/en/technical-documentation/data-sheets/AD7606_7606-6_7606-4.pdf#page=15)
共享采样失效 | BUSY 超时、首字错位、八字不全或帧过期均撤销公共许可并锁存，分送两轴末级禁止。上电默认无许可 | 核对独立超时路径在采样逻辑停滞时仍能拉低两路 PWM_EN，禁止旧帧续用。超时和最迟关断时间待证 | adc_busy_i、adc_first_i、adc_rd_n_o、J30.68/73
停 PWM 后读故障 | 两轴 PWM_EN 低关 U1，先令 REL/EN 无效，F_Reset 空闲高，保持 CTRL_EN 高使 U3 可读。U2 同时有效，须保证控制输出安全 | 分别核查关断后两轴 ERRI/ERRU 低有效仍可达。CTRL_EN 低或反馈侧掉电判未知并禁启，上拉高不能判正常 | T U1/U2/U3、OE_CTRL_N，J30.70/75，A .62/.64，B .67/.69
清故障不自启 | 公共采样失效清除两轴运行授权；单轴本地故障至少清除本轴授权，另一轴按后续确认的联停策略处理。清锁存与驱动复位、运行命令分开，恢复后停在禁止态 | 持续高启动、旧命令、恢复采样及单独清故障均不得出波。反馈有效无故障且新帧合格后，各轴须重新收到独立启动沿 | A/B_F_Reset、A/B_PWM_EN、A/B_ENCON、A/B_RELCON

公共采样失效必须双停；单轴本地故障必须停止本轴，是否联停另一轴待定。以上是设计与验收要求，不是现板保护已实现或已验证的结论。
