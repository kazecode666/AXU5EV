# AX-03C · AN706 与 AXU5EVB-E J15 接口审核

## 结论

采用 ALINX 配套 AN706 直接接入 AXU5EVB-E J15 的方案。J15 的 40 个位置与板卡管脚表逐针核对，CSV、XDC 和 ALINX AD7606 示例的 25 个信号分配一致。实物连接与供电纳入常规上板前检查，当前阶段为离线验证。

- [独立 J15 针脚表](J15_MAP.csv) · [管脚 XDC](an706_j15.xdc) · [时序 XDC](an706_timing.xdc)
- [AXU5EVB-E 板卡资料索引](../ALINX_BOARD_FACTS.md) · [旧 J15 封装脚交叉表](../AX03B2_J15_MAP.csv)
- ALINX 中文手册 PDF pp.7–8 给出 40 针表。仓库本地 `资料/AN706__User_Manual.pdf` pp.9–10 的针脚表止于 26，且连接示例写 34 针。核对 DB12–DB15 和电源脚时采用完整中文表及 2015 参考原理图。 [ALINX 中文手册](https://www.alinx.com/public/upload/file/AN706_UG.pdf) · [AN706 2015 参考原理图](https://coulston.github.io/Advanced-Digital-Design/techDocs/AN706%20Schematic.pdf)
- FPGA 侧来源为 `资料/AXU5EVB-E开发板用户手册.pdf` p.42、底板原理图 PDF p.18、核心板原理图 PDF p.4，以及 `资料/course_s2/25_ad7606_dma_dp` 内厂商的 `ad7606.xdc`。Bank 43/44 的 VCCO 为 3.3 V。CSV 中的空白针脚保留封装脚记录，XDC 只约束有定义的数字端口。
- 参考图中 CONVSTA/B 同网，PAR/SER/BYTE_SEL 与 RANGE 的装配候选选择并行与 ±5 V。REF SELECT 上拉对应片内基准，以装配和 ADI 真值表判定。AD7606 的 `VDRIVE` 由板载 1117-3.3 输出，J9.39/40 标为 `D3V3`。参考页上两网分开，且 3.3 V 测试针接 `VDRIVE`。参考图没有可用修订号，无法将该电源关系直接签核到手上的 AN706。 [ADI Rev. G](https://www.analog.com/media/en/technical-documentation/data-sheets/ad7606_7606-6_7606-4.pdf) · [AN706 2015 参考原理图](https://coulston.github.io/Advanced-Digital-Design/techDocs/AN706%20Schematic.pdf)

## 常规上板前检查

以下步骤供另行授权的现场验收使用。

1. 断电核对模块型号、J15/J9 的 1 脚及插接方向，按板卡标识核对 5 V、3.3 V 和 GND。检查电源脚无短路、无外部电源反灌，模拟参考地按接线合同确认。
2. 首次启动使用 AN706 专用候选，J16 空置且功率级断电。切换 AN9238 与 AN706 时断电并换用匹配的启动映像。板级采集验收时核对实际 VDRIVE、波形及数字输入电平。

## 模拟侧接线合同

MBDL4 本地来源为 `资料/28335、驱动板原理图/YXPHM-MBDL4驱动板原理图.pdf`（单页，ADC 接口、电流采集、母线电压采集）及 `YXPHM-MDBL4电机驱动板硬件说明书.pdf`（PDF pp.11、16–17）。

| AN706 通道 | MBDL4 ADC 端子 | 用途与资格 |
| --- | --- | --- |
| CH1 | 1 · CH1_IA_ADC | Ia 独立标定及控制资格 |
| CH2 | 2 · CH1_IB_ADC | Ib 独立标定及控制资格 |
| CH3 | 3 · CH1_IC_ADC | Ic 独立标定及控制资格 |
| CH4 | 4 · IDC1_ADC | Idc 观测、记录及 Studio 反馈，独立标定资格 |
| CH5 | 5 · VDC1 | 已调理母线电压，独立测量资格与控制资格 |
| CH6–8 | 预留 | 无 TEMP 输入，读回原始 word，业务有效位恒清零 |
| 模拟参考 | 25/26 · GND | 现场核对 MBDL4 模拟 GND、AN706 的 AGND/SMA 屏蔽及其它域的关系 |

原理图示四路电流均用 CC6903SO-30A，传感器后有 1 kΩ/10 nF，再经 TL072 跟随及 510 Ω/10 nF 输出网络。两组独立 RC 名义时间常数为 10 µs 和 5.1 µs，实际还有器件、反馈接法和负载影响。电流名义 1.65 V 零流、44 mV/A，实际器件版本、安装方向、输出饱和、每路斜率、极性和噪声需实测。

VDC1 由分压和 TL072 差分电路输出，手册 nominal `DCIN = 20 × VDC1`，48 V 对应 2.4 V。核对实际装配、地差、差分输入及前端过驱动后的输出范围，额定 ±5 V 是 AN706 输入量程。接线仅使用 ADC 低压信号端及核对后的参考地，禁止把母线高压端或 MOT_GND 接入 ADC。差分放大电路资料不构成隔离证明。AD7606 要求未用模拟输入接 AGND，CH6–8 按实物接口识别后处置。 [ADI Rev. G § Conversion Control](https://www.analog.com/media/en/technical-documentation/data-sheets/ad7606_7606-6_7606-4.pdf)

数字和模拟现场验收均为 `NOT_RUN`。 [验证与集成时序方案](../../../coordination/reports/ax03c_an706_t1_t2.md)
