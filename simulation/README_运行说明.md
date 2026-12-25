# Simulink 双入口

| 工作 | 模型与参数 | 操作 |
|---|---|---|
| R5F + PL 纯仿真 | [Hybrid 闭环](closed_loop/AXU5EV_Hybrid_ClosedLoop.slx) 和 [仿真参数](closed_loop/parameters/init_AXU5EV.m) | 运行 [START_SIMULATION.m](START_SIMULATION.m) |
| MBDL4_CONTROL 正式代码生成 | [R5F 主模型](experiment/AXU5EV_Motor_Control_System.slx)、[PL 电流环](MotorControl/Motor_PL.slx) 和 [实机参数](MotorControl/init_params.m) | 按 [构建说明](MotorControl/README.md) 使用 [generate_motor](MotorControl/generate_motor.m)，会保存两份源模型，默认禁止功率启动 |
| 实验分区查看与验证 | 同一 R5F 主模型和 [实验 PL 总模型](experiment/pl/AXU5EV_Experiment_PL_HDL.slx) | 运行 [START_EXPERIMENT.m](START_EXPERIMENT.m)，该入口不打开 Motor_PL |

`closed_loop` 独立维护纯仿真。`experiment` 提供正式 R5F 源、参数映射和生成函数，需与 `MotorControl` 一同保留。不要递归添加整个仓库。根目录的 axu5ev_project_root 和 axu5ev_simulation_paths 供显式入口定位工程。

## 纯仿真

运行 [START_SIMULATION.m](START_SIMULATION.m)，打开 [AXU5EV_Hybrid_ClosedLoop.slx](closed_loop/AXU5EV_Hybrid_ClosedLoop.slx)。[START_HERE.m](START_HERE.m)保留为同一入口的兼容脚本。

参数位于 [closed_loop/parameters/init_AXU5EV.m](closed_loop/parameters/init_AXU5EV.m)。首次进入时初始化，已有 base 参数及已打开模型的未保存编辑继续保留。停止后需要应用参数文件修改时，显式运行 `init_AXU5EV`。`model_fixed` 可直接准备，C/RTL 后端缺少产物时按提示显式构建。日常操作见[闭环操作说明](closed_loop/README_闭环操作.md)。

### 模块怎样组成闭环

参见闭环操作说明中的[模型调度、Runtime 与 FOC](closed_loop/README_闭环操作.md#模块怎样组成闭环)。

## MBDL4_CONTROL 正式生成

[generate_motor](MotorControl/generate_motor.m) 使用同一 R5 主模型和 [Motor_PL.slx](MotorControl/Motor_PL.slx)，会保存两份源模型。日常设置见 [init_params.m](MotorControl/init_params.m)，台架保护与新输出目录见 [构建说明](MotorControl/README.md)。默认禁止功率启动。

## 实验模型查看和分区生成

运行 [START_EXPERIMENT.m](START_EXPERIMENT.m)，打开 [AXU5EV_Motor_Control_System.slx](experiment/AXU5EV_Motor_Control_System.slx) 和 [实验 PL](experiment/pl/AXU5EV_Experiment_PL_HDL.slx)。实机算法、函数和参数位于 `experiment/{r5,pl,parameters,scripts}`，与纯仿真源分别维护。参数快照存入实机模型的 ModelWorkspace。

[axu5ev_experiment_parameters.m](experiment/parameters/axu5ev_experiment_parameters.m)映射日常参数。`axu5ev_experiment('parameters')` 显式刷新停止且已保存的实机模型，写入内存后可显式保存实机源。普通打开保留已有参数和未保存编辑。

`axu5ev_experiment('check')` 更新检查主模型的编译、依赖与实机边界。可分别调用 `generate_r5`、`generate_pl` 定向生成，或调用 `axu5ev_experiment('generate',new_work_dir,new_generated_dir)` 串联生成。建议使用独立 MATLAB `-batch` 进程。工作目录及生成目录均须全新，串联生成的 R5 C 和 PL HDL 分别写入 `new_generated_dir/{r5,pl}`，日志与定向验证写入工作目录。

从任意工作目录进入后，可显式执行检查或生成。下例中的结果目录应换成尚未使用的新版本。

```matlab
run('D:/Project/AXU5EV/simulation/START_EXPERIMENT.m')
axu5ev_experiment('check','D:/Project/AXU5EV/.runtime/experiment/check_new')
axu5ev_experiment('generate', ...
    'D:/Project/AXU5EV/.runtime/experiment/session_new', ...
    'D:/Project/AXU5EV/generated/experiment/version_new')
```

本入口用于模型与代码生成。AX-04B R1 的 IRQ、跨帧接口和驱动 IO 代码绑定已经离线完成。该历史版本的 R5 生成 C 对应模型 1.173 和应用 `0x41585203`，实板执行仍为 `NOT_RUN`。追溯该版本从 [当前交接](../coordination/HANDOFF.md)和 [AX-04B 首运行指南](../firmware/r5/motor_control/FIRST_RUN_AX04B_ZH.md)进入。[R5 生成源](../generated/experiment/ax04b_r1_01/r5)

## 测试与历史

原数字链壳保留为测试模型 [AXU5EV_DigitalChain_Test.slx](tests/digital_chain/AXU5EV_DigitalChain_Test.slx)。ADC、编码器、数字链和以太网 fixture 保存在 `tests`，选择 ADC、编码器或数字链时，从仓库根执行 `addpath("simulation","simulation/tests"); axu5ev_test_paths`。以太网用例单独选择 tests/ethernet。测试方法见[数字链说明](tests/digital_chain/motor_control_README.md)。

[旧 PL 分立模型](../references/legacy/simulation/experiment_pl/README.md)和 [p3 复现脚本](../references/legacy/simulation/axu5ev_build_pl_target.m) 已移出活动目录。历史复现时显式添加 simulation 和 references/legacy/simulation。旧 [R5 库](experiment/r5/README.md)与 [AN9238](experiment/pl/legacy/README.md) 保留原路径供专项调用。新纯仿真缓存、MEX 与结果位于 `.runtime/closed_loop/<session>`，新实机生成使用调用者指定的新目录。历史 `.runtime/ax01b` 的 MEX/XSI 可供纯仿真只读复用。
