# AX-03C T10 · AD7606 采样预处理

基线为 `kazecode666/AXU5EV` 的 `main` 提交 `93562f86e64a73504d207c733e21a5d5c2bf831b`，包含 PR #90。旧 AN9238 模型来自 `c84ba4111abd5756ac4a2f9e9908a159539bcad7`。 [Issue #91](https://github.com/kazecode666/AXU5EV/issues/91) · [PR #90](https://github.com/kazecode666/AXU5EV/pull/90)

## 模型和布局

AD7606 顶层保留 `AN706_Sampling`、`Encoder`、`Angle_Selection`、`FOC`、`Duty_Compare` 五个区域。旧模型保留 `Current_Sampling` 的原始两相通道、零偏和 C 相重构。公共子系统共 31 份 SLX 系统 XML 与基线逐字节相同。R1 从 PR #90 基线重建，按 AN706 实际端口坐标对齐根层输入输出。 [AD7606 模型](../../../simulation/experiment/pl/AXU5EV_Experiment_PL_HDL.slx) · [AN9238 模型及入口](../../../simulation/experiment/pl/legacy/README.md) · [结构检查](model_structure.json)

| 区域 | 可在模型中编辑的运算与状态 | 截图 |
| --- | --- | --- |
| 顶层 | AD7606 与公共控制的独立生成边界 | [拆分前](images/before_top.png) · [拆分后 AD7606](images/after_top.png) · [历史 AN9238](images/legacy_top.png) |
| 预处理 | 左至右排列采样、校准、换算、测量与资格，沿用原浅紫色功能区 | [旧 AN706](images/before_preprocess.png) · [新 AN706](images/after_preprocess.png) · [排版参照 Current_Processing](images/legacy_current_processing.png) |
| 五通道 | CH1 Ia、CH2 Ib、CH3 Ic、CH4 Idc、CH5 Vdc 各有并行换算路径，共享拍使能，帧编号、时间戳和配置版本在独立区通过同样的三级寄存 | [五通道](images/after_lanes.png) · [CH1](images/after_channel.png) · [舍入](images/after_rounding.png) |
| 零偏 | 命令优先级、三相合格帧计数和累加、活动增益/零偏/版本/使能寄存。第 1024 帧原子更新 CH1–3 | [校准总览](images/after_calibration.png) · [命令](images/after_calibration_commands.png) · [三相累计](images/after_calibration_mean.png) · [活动系数](images/after_calibration_coefficients.png) |
| 控制资格 | 满幅和电流范围检查、三相有效、有符号乘积非负、同帧 Vdc 测量与 12–60 V 包络。Idc 资格独立 | [FOC 资格](images/after_qualification.png) |

`AN706_Preprocess` 中剩余 MATLAB Function 为 **0**。单通道先将 `s16` 原码左移 16 位，与 `s32` Q16 零偏求 `s33` 差，再乘同拍锁存的 `s32` Q24 增益得到 `s64` 乘积。算术右移与低位切片实现 ties-to-even。处理结果经过第三级寄存。限幅后保留三相各自的测量值，`s64` Q24 的三相和供诊断。CH6–8 的采集由原 AD7606 RTL 提供。

AD7606 顶层其余 MATLAB Function 为编码角的 `Serial_Modulo_State`、`Shift_Q52_to_Q32` 和比较值的 `Duty_Scale_Core`，三个脚本逐字节等于基线。 [完整模块路径](model_structure.json)

## 数值及逐拍

使用 MATLAB R2026b Update 1 和 Vivado/XSim 2026.1。原 T3 夹具比较 4,350 拍、1,049 帧及 156,600 个输出字。T10 扩展至 5,420 拍、2,085 帧及 195,120 个输出字。20 个端口均为 **0 差异**，包含 invalid 帧和无 strobe 期间的保持值。延迟为 **3 个 50 MHz 时钟（60 ns）**。XSim 另检查同步复位清除结果和校准状态。 [逐端口统计](numeric.json) · [原 T3 回放](t3_replay_xsim.json) · [扩展 XSim 回放](extended_xsim.json)

独立参考保留整数除法及有符号余数的就近偶数算法。扩展夹具覆盖连续 strobe、许可撤回、拒绝配置与启校同拍、清除/中止/配置/启校同拍、标定中接受配置、标定后重新启校及第 1023、1024、1025 帧。旧夹具保留负增益、正负半 LSB、满幅、宽差值和饱和、0 V 与负 Vdc、12/60 V 边界、Idc 单独失效及 C 相独立扰动。 [旧模型输出](baseline_model_outputs.hex.gz) · [逐拍输入](baseline_stimulus.hex.gz) · [旧模型统计](baseline_numeric.json)

原 AN9238 数值回归通过 49 个电流向量和 46 个编码角向量。新生成的 legacy 电流 RTL 使用原 PR45 测试平台完成 25 项 XSim 检查，含两路独立标定、1024 帧边界和 C 相重构。 [AN9238 数值回归](legacy_numeric.json) · [legacy XSim](legacy_rtl_execution.txt)

## 集成回归

AD7606 引脚模型、AXI、FOC 与 PWM 联合 XSim 通过 **2,041,152 项检查**，覆盖 82 槽、53 个有效反馈、29 个无效反馈、3 次 FOC 捕获、2 次 PWM 采用及 20 个撤回场景。采样最晚在 P271 发布，P274 出现预处理结果，P300 IRQ、P334 会合、P351 冻结、P667 FOC 结果，P2500 内部 PWM 采用、P2504 回传，P4984 最晚 COMMIT。 [联合回归](chain_xsim.json) · [节点记录](chain_timing.csv)

整链零偏校准以 5,000 拍为一个槽，通过 **25,669,535 项检查**，1024 个合格帧完成标定，共经过 1,026 槽。 [标定回归](calibration_xsim.json) · [标定节点记录](calibration_timing.csv.gz)

两个板级工程的综合清单共有 53 个相同源文件，其中包括原 AD7606 采集和 observer。T3 的预处理采用 7 个源文件，T10 采用 21 个。 [综合清单核对](synthesis_manifest.json)

## FPGA 资源与时序

| 预处理 OOC 综合 | T3 | T10 | 变化 |
| --- | ---: | ---: | ---: |
| CLB LUT | 1,298 | 1,263 | −35 |
| CLB 寄存器 | 1,386 | 1,368 | −18 |
| DSP48E2 | 20 | 20 | 0 |
| BRAM Tile | 0 | 0 | 0 |

两套预处理采用同一器件、20 ns 时钟和 OOC 综合设置。T10 的单独 OOC 流程在综合后停止，以释放内存给板级综合布线。 [T3 综合资源](baseline_ooc_synth_utilization.rpt) · [T10 综合资源](candidate_ooc_synth_utilization.rpt)

两套整板综合均生成顶层 checkpoint。T10 observer 子任务在临时约束导出时记录 `Common 17-1257`，子任务继续完成并生成 checkpoint。整板布线使用同一组板级 XDC。 [综合结果与诊断](board_synthesis.json)

| 整板布线后 | T3 | T10 | 变化 |
| --- | ---: | ---: | ---: |
| CLB LUT | 78,884 | 78,891 | +7 |
| CLB 寄存器 | 95,193 | 95,175 | −18 |
| DSP48E2 | 453 | 453 | 0 |
| BRAM Tile | 44.5 | 44.5 | 0 |
| WNS（ns） | +0.770 | +1.219 | +0.449 |
| WHS（ns） | +0.010 | +0.010 | 0 |
| WPWS（ns） | +4.000 | +4.000 | 0 |
| 预处理乘积寄存端点最小 setup slack（ns） | +12.727 | +11.854 | −0.873 |
| setup、hold、脉宽失败端点及布线错误 | 0 | 0 | 0 |

两套板级实现及 STA 均 **PASS**。全板 WNS 改善 0.449 ns，预处理乘积寄存端点的 setup slack 减少 0.873 ns，仍有 11.854 ns 裕量。两套 CDC 检查均有 17 条 Info 和 4 条调试 hub 的 `CDC-15` Warning。两版均通过外部硬禁止审计，六路 PWM、PWM_EN、RELCON 和 ENCON 的 OBUF 输入接 GND，驱动复位输出接 VCC。 [STA 摘要](vivado/board_sta.json) · [T3 报告](vivado/t3_timing_summary.rpt.gz) · [T10 报告](vivado/t10_timing_summary.rpt.gz) · [T10 硬禁止](vivado/t10_power_hard_inhibit.txt)

## PR #92 · R2 连线整理

[迁移脚本](../../../simulation/experiment/scripts/ax03c_build_an706_blocks.m) 调用[分区排版脚本](../../../simulation/experiment/scripts/ax03c_layout_an706.m)。跨区域和多路分发使用局部方括号标签。比较器、逻辑门与寄存器按实际端口对齐，未使用的通道就近终接。共享输入及引出的监测端口在各页下方。查看[五路并行](images/after_lanes.png)、[CH5 电压](images/after_voltage.png)、[三相测量](images/after_phase.png)、[母线](images/after_bus.png)和[控制资格](images/after_qualification.png)。

从 T3 重建后，[结构检查](check_models.py) 将每个 From 还原到同层 Goto 的源端，比较 R1 的计算块、参数和 823 个目标端口，全部一致。53 个系统无块重叠、无悬空线。Simulink 重放 5,420 拍，2,085 帧、195,120 个输出字无差异，延迟仍为 3 拍。新生成 RTL 的 [XSim 结果](layout_xsim.json) 同样通过 195,120 次比较和 8 帧 FOC 联查。

HDL Coder 生成 20 个模块和 1 个包，0 错误，82 条警告均涉及非 ASCII 注解，保留中文分区。与已布线候选相比，三相、母线及 1024 帧均值共增加 13 个相同输入切片的别名。核对位宽与源索引并消除此类别名、忽略生成注释及独立声明和连续赋值顺序后，21 份 SV 一致。在仓库根目录运行 `python verification/experiment/issue91/check_layout_rtl.py <本次生成的AXU5EV_Experiment_AN706_HDL目录>` 复核。保留原候选清单，R2 未重跑整板布线、全量回归或实机。下方 R1 记录对应历史提交，图片链接展示当前版。

## PR #92 · R1 复核

评审版 `b5c17880` 根层有 109 个线对象，其中 32 条只有几何坐标，没有源和目标。迁移脚本在移除旧块前，从源端逐条删除仅连接 Current 模块的线。MATLAB 重新加载迁移结果，实测 77 条线，缺源和缺目标均为 0。结构检查逐条比对 T3 剔除 Current 后的 SID 和端口号，39 入、38 出及五个子系统全部一对一连接，无分支。53 个系统的块矩形重叠和无端点连线均为 0。

拉开[帧元数据三级寄存](images/after_metadata.png)的局部标签，调整[活动系数](images/after_calibration_coefficients.png)的版本反馈和通道使能，缩小[三相测量](images/after_phase.png)、[直流母线](images/after_bus.png)和校准中的终结器。与评审版相比，52 份非根层系统 XML 中 46 份逐字节相同，6 份涉及排版。排除坐标、折点、视图和层次显示顺序后逐块比较参数，并按线源汇总所有目标端口，52 份一致。公共控制的 31 份 XML 均逐字节相同。

整顶层 `SimulationCommand=update` **FAIL**。评审版与修订版均在 Encoder/Encoder_Angle/Electric_Angle_Core/Serial_Modulo_State（SID 474）的 config_version 端口报维度推断错误。保留既有独立边界配置，未修改公共编码器。清理顶层后五个独立边界 HDL Coder **PASS**，57 份 SV 与上轮默认生成结果一致。内部排版调整后再次生成 AN706 **PASS**（0 错误、43 警告、1 消息），21 份 SV 与提交的 T10 候选一致。比较按相对路径匹配文件，忽略 `// File Name:` 注释、换行格式及行尾和文件末尾空白。R1 的全量数值回归、XSim、整板布线及实机均为 **NOT_RUN**，下文保留原 T10 验证数据。

## R1 迁移复现

从仓库根目录执行下列命令，用二进制方式导出 PR #90 的 T3 模型。示例使用新的本地目录，不覆盖现役模型。重复运行时请换一个空目录。

```powershell
python -c "import pathlib,subprocess; d=pathlib.Path('.runtime/r1_replay'); (d/'images').mkdir(parents=True); (d/'T3.slx').write_bytes(subprocess.check_output(['git','show','93562f86e64a73504d207c733e21a5d5c2bf831b:simulation/experiment/pl/AXU5EV_Experiment_PL_HDL.slx']))"
```

在未加载同名模型的 MATLAB R2026b 会话中，从仓库根目录运行。目标文件与现役模型同名，截图输出到 `.runtime/r1_replay/images`。

```matlab
addpath(fullfile(pwd,'simulation','experiment','scripts'));
work = fullfile(pwd,'.runtime','r1_replay');
target = fullfile(work,'AXU5EV_Experiment_PL_HDL.slx');
ax03c_build_an706_blocks(fullfile(work,'T3.slx'),target,fullfile(work,'images'));
```

Vivado 默认 [sources.list](../../../hardware/axu5ev/motor_control/sources.list) 仍引用冻结 T3。验证 T10 需显式设置 `MC_AN706_PREPROCESS_LIST=verification/experiment/issue91/an706_candidate_sources.list`。R01/R02/R03 保持原配套源。

## 复跑

在 MATLAB 中，从仓库根目录执行。用 `git show 93562f86e64a73504d207c733e21a5d5c2bf831b:simulation/experiment/pl/AXU5EV_Experiment_PL_HDL.slx` 的二进制输出保存旧模型副本，例如使用 Python `subprocess.check_output`。将其路径赋给 `oldModel`，并为 `work` 指定新的本地目录。

```matlab
addpath('simulation','simulation/experiment/scripts', ...
    'simulation/tests/experiment','simulation/tests/digital_chain')
ax03c_validate_an706(fullfile(work,'baseline'),oldModel,'',true);
ax03c_validate_an706(fullfile(work,'numeric'),'',fullfile(work,'baseline'),true);
axu5ev_experiment_generate_pl(fullfile(work,'hdl_an706'),fullfile(work,'rtl_an706'),'an706');
axu5ev_experiment_generate_pl(fullfile(work,'hdl_default'),fullfile(work,'rtl_default'));
axu5ev_experiment('generate_pl_legacy',fullfile(work,'hdl_legacy'),fullfile(work,'rtl_legacy'));
ax04_validate_experiment_pl(fullfile(work,'legacy_numeric'),'copy');
```

默认生成 AD7606 与四个公共边界。已有 `an706`、`foc`、`control_angle` 选项可用。独立 AN706 候选含 20 个模块及 1 个包，生成器产出的 `generated_sources.list` 可同时传给 XSim 集成回归和 Vivado。候选沿用生产预处理模块名、包类型、端口名、顺序、维数和位宽。 [生成摘要](an706_generation.json) · [提交的候选清单](an706_candidate_sources.list) · [候选 RTL](../../../generated/experiment/ax03c_t10_01/pl/AXU5EV_Experiment_AN706_HDL)

默认入口生成 55 个模块及 2 个包。显式 legacy 入口生成 51 个模块及 1 个包。四个公共边界的 36 份 SV 在排除输出路径注释后逐字节相同。默认入口和显式 `an706` 的 21 份源文件也通过同一比较。 [默认入口记录](default_generation.json) · [旧入口记录](legacy_generation.json)

最终排版模型已重新跑完 5,420 拍，并重新生成预处理的 21 份 SV。排除输出路径注释后，全部与 Vivado 使用的候选源逐字节一致。提交的候选 SV 统一了换行和行尾空白，并通过同一套扩展 XSim 回放。 [最终模型及生成记录](an706_generation.json) · [归档候选 XSim](extended_xsim.json)

`checkhdl` 对 T10 预处理返回 0 个错误、0 个警告和 43 条 `AnnotationTextI18N` 消息。HDL Coder 在生成报告中把相同的中文 Area 注释诊断显示为警告。Vivado 2026.1 实际编译并回放了候选输出。

```powershell
python verification/experiment/issue91/check_models.py
$rtl = 'generated/experiment/ax03c_t10_01/pl/AXU5EV_Experiment_AN706_HDL'
python scripts/ax03c_validate_an706_rtl.py --generated-dir $rtl `
  --numeric-dir (Join-Path $work 'numeric') --run-dir (Join-Path $work 'xsim')
$env:MC_AN706_PREPROCESS_LIST = 'verification/experiment/issue91/an706_candidate_sources.list'
.\scripts\motor_control_run_rtl.ps1 -Suite an706-chain -RunDir (Join-Path $work 'chain')
.\scripts\motor_control_run_rtl.ps1 -Suite an706-calibration -RunDir (Join-Path $work 'calibration')
$env:MC_AX04B = 'AN706'
$env:MC_AUTO = $env:MC_ENCODER = $env:MC_PWM = $env:MC_AX05A = '1'
& E:/AMDDesignTools/2026.1/Vivado/bin/vivado.bat -mode batch `
  -source hardware/axu5ev/motor_control/build.tcl `
  -tclargs (Join-Path $work 'board_route') an706_route .runtime/ax03b2/vendor_ps/design_1.bd
```

基线板级构建使用未设置 `MC_AN706_PREPROCESS_LIST` 的新 shell。OOC 比较对两套预处理 RTL 分别运行 [route_preprocess.tcl](route_preprocess.tcl)，目标为 `xczu5ev-sfvc784-2-i`，时钟为 20 ns。

旧电流 XSim 从空工作目录用 `xvlog -sv -d AX04B_EXPERIMENT` 编译 legacy 生成目录中的 `AXU5EV_Experiment_Current_HDL/*.sv`，以及 [原端口适配器](../../../hardware/axu5ev/motor_control/rtl/adc/ax03b1_current_adapter.sv) 和 [原测试平台](../../ax03b1/current_tb.sv)。使用 `xelab ax03b1_current_tb -s legacy_current` 后执行 `xsim legacy_current -runall`。

板级验证止于布线后的 STA 与审计。位流导出、动态 SDF、板卡连线、JTAG、功率及物理实验为 **NOT_RUN**。冻结的 R01/R02/R03 候选保留原配套 HDL 与运行记录。
