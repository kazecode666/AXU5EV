# Issue #93 · 六路 PWM 与电机控制预演

基线 kazecode666/AXU5EV，PR #92 合并提交 2fac2876d85d9fccbea6f57565bd4de9dab543b0。两套工程分别编译，没有在线切换模式的命令。历史 R01、R02、R03 继续用原文件。

## 选择工程

- 裸板波形检查只用 [PWM_TEST 中文操作说明](../../../hardware/axu5ev/pwm_test/README.md)。直接测控制器 J16，使用独立时钟与 VIO。无需 Vitis、ELF、ADC 校准、编码器或 Studio。
- T11_MOTOR 是电机控制软件预演版。用 T10 AD7606 五通道、编码器、真实反馈检查、FOC、SVPWM、PWM、R5F 和 Studio。六路外部 PWM、PWM_EN、ENCON、RELCON 保持低，F_Reset 保持高。CTRL_EN 供共享反馈缓冲使用，驱动控制线必须物理隔离。不能用本包带电机。本轮没有可上功率的映像。
- 两套工程的下载、仪器操作、实测波形、驱动板响应、带电对齐和运动全部 NOT_RUN。无自动连接、下载、复位或上电脚本。

## 电机控制预演

1. 后续独立评审后，由操作者核对 manifest.json 及配套文件。在已有 Studio 环境从仓库根目录运行 python -m scripts.motor_control_studio。连接后应显示「T11 电机控制预演 · 外部输出已关闭」，应用 0x41585208，profile 3，ADC schema 2。原观测固件不会出现使能预演入口。
2. 沿用现有编码器反馈、三相名义增益与真实零流下的 1024 点校准。Ia/Ib/Ic 依次对应 CH1/2/3，默认正向，可逐相调整。CH4/5 默认不勾选，分别填写确认过的偏置 count 和增益 A/count 或 V/count。偏置 Q16、增益 Q24；核对活动掩码、各路版本、偏置、原码、换算值和有效位。增益是编辑草稿，硬件未回读活动增益。启用 23 表示三相与 Vdc，31 表示全部。CH4 只观测，CH5 必须同帧且在 12–60 V 内。没有真实 Vdc 时停在监测，禁止填常量代替采样。
3. 选择模式、提交给定并确认版本，待真实位置、速度、电流、电压、故障信号和帧更新都正常后，清故障并手动 ARM。依次使用「继电器预演」「使能预演」「开始对齐」或对应模式的「START 启动」。每步检查回执及下一帧状态。诊断 words[26] 的位 24、25、26 表示内部继电器、使能、PWM 请求，非物理触点状态。顺序应为 0、1、3、7（右移 24 后取低四位）。跳步不启动，不假定接触器动作时间。切换模式先 STOP。对齐沿用五态和手动 Start。
4. STOP 撤销控制并要求重新确认。ERRI、ERRU 低有效，异步禁止，解除故障不会自动启动。失帧、超时、失锁、配置变更、复位及限位沿用原保护。Studio 每秒读取状态；累计 25000 个控制中断没有新状态请求则 R5 停止，PL 自身仍监测 R5 提交。AN706 拒绝 F_Reset，界面禁用驱动复位。原 DSP 的 RELCON、ENCON 手动高有效，故障撤销，两者均区别于驱动复位的低脉冲和回高沿。见 [DSP 接口](../../../references/legacy/PMLSM_Hardware_Interface_Map.md) 和 [驱动板说明](../../../firmware/r5/motor_control/FIRST_BOARD_AN706_UNIFIED_ZH.md)。

## 参数核对

| 项目 | 当前实机源码 | 依据和待确认内容 |
|---|---|---|
| AQM30-B2 并联 | Rs 1.45 Ω，Ld=Lq 11.8 mH，电周期 30 mm | [实机参数源](../../../simulation/experiment/parameters/axu5ev_experiment_parameters.m)，48 V 仅为名义值 |
| 电流 PI | Kp 59，KiTs 0.725，Q40 整数 64871186038784、797145930138 | [d 轴](../../../generated/experiment/ax05a_03/pl/AXU5EV_Experiment_FOC/AX04_FOC_Id.sv)、[q 轴](../../../generated/experiment/ax04_01/pl/AXU5EV_Experiment_FOC/AX04_FOC_Iq.sv)。[PR #81](https://github.com/kazecode666/AXU5EV/pull/81) 纯仿真 Kp 25.65217、KiTs 0.3152174，假设质量 1.9 kg，未改实机默认值。本次保留实机定点数 |
| 速度、位置 | 速度 Kp 0.03，KiTs 0.00005，位置 Kp 5。周期 100 µs、1 ms、10 ms | [生成 C](../../../generated/experiment/ax04b_r1_01/r5/AXU5EV_Motor_Control_System.c)，实际移动质量待称量 |
| 编码器 | 默认 +1，0.001 mm/count，30000 count/电周期，50 帧测速 | 核对实际位移方向和电角度偏置，限位沿用 ±110 mm 向外限制和 ±120 mm 故障，物理余量待确认 |
| 对齐 | 固定角 0，Id 目标 0.50 A，升 10000、保持 30000、降 2000 拍 | Id/Iq 请求上限 0.50/0.30 A，速度积分 ±0.20 A。实际电流方向及对齐结果待实测 |
| CH1–4 | 名义 +0.00346790660511364 A/count，Q24 58182 | CH4 为 IDC1_ADC。零流读数需独立确认，不能套用三相零偏 |
| CH5 | VDC1 名义 +0.0030517578125 V/count，Q24 51200 | [五路推导](../an706_board_feedback/20261208/nominal_gains.md)。历史约 0.558 V 待解释，零点和斜率需与独立参考比较 |

## 离线复跑

在仓库根目录用 PowerShell 和新的输出路径运行。Vivado/Vitis 2026.1。构建不操作硬件。

~~~powershell
& ./verification/experiment/issue93/sim.ps1 D:/Project/AXU5EV/.runtime/t11_verify/scope
$env:MC_AN706_PREPROCESS_LIST=(Resolve-Path verification/experiment/issue91/an706_candidate_sources.list).Path
& ./scripts/motor_control_run_rtl.ps1 -Suite an706-t11 -RunDir D:/Project/AXU5EV/.runtime/t11_verify/chain
$gcc='C:/ProgramData/MATLAB/SupportPackages/R2026b/3P.instrset/mingw_w64.instrset/bin/gcc.exe'
python tests/test_motor_control_ethernet.py --cc $gcc --output D:/Project/AXU5EV/.runtime/t11_verify/host -v
$env:QT_QPA_PLATFORM='windows'
& D:/Project/AXU5EV/.runtime/studio/venv/Scripts/python.exe tests/test_motor_control_studio.py --output D:/Project/AXU5EV/.runtime/t11_verify/qt --candidate-root D:/Project/AXU5EV -v
& ./verification/experiment/issue93/motor.ps1 D:/Project/AXU5EV/.runtime/t11_verify/T11_MOTOR D:/Project/AXU5EV/.runtime/ax03b2/vendor_ps/design_1.bd
& ./verification/experiment/issue93/firmware.ps1 D:/Project/AXU5EV/.runtime/t11_verify/T11_MOTOR
python verification/experiment/issue93/package.py motor D:/Project/AXU5EV/.runtime/t11_verify/T11_MOTOR D:/Project/AXU5EV/.runtime/t11_verify/motor_bundle
python verification/experiment/issue93/package.py scope D:/Project/AXU5EV/.runtime/t11_93/new_scope D:/Project/AXU5EV/.runtime/t11_verify/scope_bundle
~~~

继承 [PR #90 载波验证](../issue89/r1/pwm_summary.json)。新增顶层仿真仅替换时钟与 VIO IP，缩短看门狗计数，检查端口输出、死区和停波。联合仿真用模型 ADC，检查同步提交、内部 PWM、故障撤销、STOP 和外部禁止。主机回环链接生成 C，不能代替实机 IRQ 时延或运动试验。
