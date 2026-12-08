# AN706 五路名义换算

本页给出待验证的名义值，来源标识为 `NOMINAL_NOT_MEASURED`。实际参数必须由独立参考确认后才可用现有 Studio 的实测参数流程提交。

## 证据链

- **连接和前端**。本机厂商图 `references/local_only/hardware/YXPHM-MBDL4驱动板原理图.pdf` 第 1 页，标题栏 `motor_driver_60V-V1.1.SchDoc`，以及本地 `YXPHM-MDBL4电机驱动板硬件说明书.pdf` PDF 第 11、16–17 页（图 3-8–3-10，书页 11–12）。四路 3.3 V CC6903SO-30A 为 U4/U5/U8/U9，分别输出 AI0_P2/P3/P4/P1。传感器后为 1 kΩ/10 nF，U14/U18 TL072 用 0 Ω 反馈作同相跟随，各输出再经 510 Ω/10 nF。VDC1 经 DCIN1+ / MOT_GND 的 150 kΩ 串联支路、VDCIN1± 和 U1 TL072 差分电路，反馈 R10、接地臂 R14 均为 15 kΩ。图上未给出取值的 R86 跨接和 1 kΩ 支路需按实装核对，计算采用手册给定的名义 20 倍。厂商原件仅留本地。[本仓库接线合同](../../../../hardware/axu5ev/an706/README.md)
- **传感器与 ADC**。CC6903SO-30A 额定 ±30 A，3.3 V 下典型斜率 +44 mV/A（按 IP+ → IP−），理想零点 (V_{CC}/2)。AD7606 的 ±5 V 选择与本轮现场配置一致，16 位二补码，`LSB = 10/65536 V`，码范围 −32768…32767 对应 −5…+4.9998474 V。[CrossChip 数据手册 Rev 0.4](https://beewebsite.oss-cn-chengdu.aliyuncs.com/crosschip/cp/DS-CC6903.pdf) · [ADI AD7606 Rev G](https://www.analog.com/media/en/technical-documentation/data-sheets/AD7606_7606-6_7606-4.pdf) · [ALINX AN706 手册](https://www.alinx.com/public/upload/file/AN706_UG.pdf)
- **旧 F28335 物理量路径**。本机 `D:/Project/3Close_Loop_Sensor/PMSLM_Close_Loop_MBDL4_ert_rtw/PMSLM_Close_Loop_MBDL4.c` 第 1839–1840 行将 ADCRESULT 右移 4 位取 12 位无符号码，第 1859、1881 行做 `(raw−auto_offset)*ADC_Gain`。同目录 `PMSLM_Close_Loop_MBDL4_data.c` 第 24–32 行给 A/B 正增益 0.01664 A/count，初值 2253 见 `PMSLM_Init_Params_MBDL4.m` 第 29–32 行。Ic 由 `-(Ia+Ib)` 得到，不能用于证明 CH3 实物符号。F28335 名义 0–3 V、12 位，按 44 mV/A 得 `(3/4096)/0.044 = 0.0166459517045 A/count`。将旧 0.01664 乘以两 ADC 的 V/count 之比得 0.00346666666667 A/count，与下表物理推导的一致性约 0.036%。[仓库保留的 MBDL4 参数](../../../../references/legacy/mil/PMSLM_Init_Params_MBDL4.m) · [TI F28335 数据手册](https://www.ti.com/lit/ds/symlink/tms320f28335.pdf)
- **旧 DSP 标幺路径**。本机 `D:/Project/YAXU-PMSM-24-CLOSE/YAXU-PMSM-24-CLOSE/main.c` 第 321–327 行给出 A1/B1/A3/A7 通道，第 697–698、922–925 行用 (N\times0.00024414) 归一化后减跟踪零偏，A/B 再乘 (2\times0.909)。设置头第 82 行的 9.9 是峰值相电流基值，折算仅约 5.9994 A/V，和本 MBDL4 的 22.7273 A/V 不一致，按历史独立口径保留。第 559/824 行的 Vdc 为 `N·0.00024414·0.909`，`28335-drive/v4.0/volt_calc.h` 第 9 行明确标幺，无法单凭该常数得到实物 Vdc 斜率。未找到该旧程序中可追溯的 Idc 物理换算，CH4 取图纸/手册。旧 AN9238 的码制、输入满量程及 Q24 保持独立。

## 五路候选

统一计算 (y=(N-b)g)，电流瞬时值用 A（相电流 Apeak 口径，无 RMS 系数），电压用 V。表中正号以图示电流方向定义，实物导线方向和控制器方向待验证。

| AN706 | MBDL4 端子 / 正方向 | 名义有符号增益 | 增益 Q24 整数 |
| --- | --- | ---: | ---: |
| CH1 Ia | 1 · CH1_IA_ADC，U4 OA → MOT1_DRV1 | +0.00346790660511364 Apeak/count | 58182 |
| CH2 Ib | 2 · CH1_IB_ADC，U5 OB → MOT1_DRV2 | +0.00346790660511364 Apeak/count | 58182 |
| CH3 Ic | 3 · CH1_IC_ADC，U8 OC → MOT1_DRV3 | +0.00346790660511364 Apeak/count | 58182 |
| CH4 Idc | 4 · IDC1_ADC，U9 DCIN1 → DCIN1+ | +0.00346790660511364 A/count | 58182 |
| CH5 Vdc | 5 · VDC1，DCIN1+ 相对 MOT_GND 增大 | +0.0030517578125 V/count | 51200 |

电流增益 (= (10/65536)/0.044=625/180224)，Vdc 增益 (=20(10/65536)=25/8192)。前端电流可用范围取传感器名义 ±30 A（输出约 0.33–2.97 V），不能从 ADC 的 ±5 V 扩展物理量程。Vdc 端全幅数学上约 100 V，仅表示换算上限；驱动板手册另列 60 V 过压门槛，现场许可和保护以板卡合同为准。用现有 AN706 数值路径，差值乘 Q24 增益按 Q16 位移舍入，电流为有符号 Q24，Vdc 为非负有效电压路径；欠零或超范围依据现有资格位，不能用 0 冒充有效反馈。 [T3 数值合同](../../../../coordination/reports/ax03c_an706_t3.md)

Studio 的 AN706 定点输入采用近偶舍入，偏置 Q16、增益 Q24，均受有符号 int32 边界约束，CH5 增益须为正。电流 Q24 误差 +1.08372e−8 A/count，Vdc Q24 精确；通用取整界分别为半个 Q24 LSB（2.98023e−8 物理单位/count）、半个 Q16 LSB（7.62939e−6 count）。理论 1.65 V 对应 10813.44 count、Q16 708669604，实际 Q16 量化误差 +2.44140625e−6 count。理想 VDC1 零点对应 0 count，仅为电路参考；本轮约 0.558 V 尚待解释，未录入实测零偏。独立验证通过后，Studio 输入带符号的小数 A/count 或 V/count 及实测偏置 count，确认预览整数、活动启用位和版本。 [精确分数及整数](nominal_gains.json) · [离线脚本](nominal_gains.py)

## 后续获准后的无功率核对

1. 沿用 AN706 R01 和已核对的隔离接线。先用独立可追溯参考逐路确认通道、斜率和方向，记录参考点、接线、原码和资格位。给低压 ADC 端施加参考，只能验证 ADC 输入路径；要测电流或 VDC1 的物理增益，参考须覆盖相应传感器和调理链。未实测的电流通道保持停用，名义增益仅留作对照。
2. 单独判定 CH5。母线物理隔离期间曾观察到约 3656.4 count（ADC 名义约 0.558 V）。若用理论零偏 0 再按 20 倍换算，会显示约 11.16 V；这个换算值没有独立物理证据。先保持 CH5 停用，同时核对模拟参考地、VDC1 前端零点及独立低压参考。理论 0 count 和本次 3656.4 count 都不能直接作为正式零偏。确认实际零点及正斜率后，按实测填入 CH5 的偏置 count 和正 V/count；条件不足时继续记录带符号原码及 ADC 端名义电压，并保持物理 Vdc 无效。
3. 在现有 APPLY 中只启用已经独立验证的通道。核对请求回执、活动启用位、偏置、版本和各自有效性。CH5 通过后，分别查看采集 Vdc 与 FOC 使用 Vdc 的资格，FOC 资格仍按原合同判定。只有实际三相零流、功率级物理隔离、三相实测参数已应用时，才执行 1024 点自动零偏。保存前后偏置、五路波形与统计、I_sum、Idc 及 Vdc 资格，结束后按 STOP 核对。
4. 若 CH5 未验证，可并行准备独立 QEP 无功率排查。现场另行授权并完成 QEP 电平、接线和隔离核对后方可操作；CH5 仍保持停用。本轮后续范围限于无功率反馈。 [已审阅的现场指南](../../../../firmware/r5/motor_control/FIRST_BOARD_AN706_ZH.md)
