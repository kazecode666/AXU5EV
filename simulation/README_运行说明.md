# Simulink 双入口

[#116 连续实验与位置控制](../coordination/tasks/e4_continuous_motion.md) 使用 `d6/app17`、R5F 模型 1.179 和封存的 T06 FOC。现场 `NOT_RUN`。**只看结构用双入口，已有配套包不需要启动 MATLAB。** 重新生成前核对对应工作树、同名已加载模型的 `FileName` 和 `Dirty`，保护未保存窗口及主目录中三份本地 SLX。

| 工作 | 模型与参数 | 操作 |
|---|---|---|
| R5F + PL 纯仿真 | [Hybrid 闭环](closed_loop/AXU5EV_Hybrid_ClosedLoop.slx) 和 [仿真参数](closed_loop/parameters/init_AXU5EV.m) | 运行 [START_SIMULATION.m](START_SIMULATION.m) |
| 重新生成实机算法 | [R5F 主模型](experiment/AXU5EV_Motor_Control_System.slx)、[PL 电流环](MotorControl/Motor_PL.slx) 和 [实机参数](MotorControl/init_params.m) | 按 [构建说明](MotorControl/README.md) 使用 [generate_motor](MotorControl/generate_motor.m)，会保存两份源模型，默认禁止功率启动 |
| 实验分区查看与验证 | 同一 R5F 主模型和 [实验 PL 总模型](experiment/pl/AXU5EV_Experiment_PL_HDL.slx) | 运行 [START_EXPERIMENT.m](START_EXPERIMENT.m)，该入口不打开 Motor_PL |
| E4 打包与构建 | [冻结 T06](MotorControl/T06.md) 的 FOC、[E4 ERT](../generated/experiment/e4_03/r5)、手写两核固件与 PL 联锁 | [生成与部署边界](MotorControl/README.md)说明何时只需生成新的 ELF，何时需要重建硬件。输出另存。 |
| 使用现成应用 | [d6/app17](../verification/experiment/e4/review116/MODEL.md) 及同版 Studio，保留 [d5/app16](../verification/experiment/e4/review115/README.md) 整套回退 | 仅在现场另行授权后按[本轮索引](../coordination/tasks/e4_continuous_motion.md)核对已有工程。无需再次运行生成器。 |

`closed_loop` 独立维护纯仿真。`experiment` 提供正式 R5F 源、参数映射和生成函数，需与 `MotorControl` 一同保留。不要递归添加整个仓库。根目录的 axu5ev_project_root 和 axu5ev_simulation_paths 供显式入口定位工程。

## 纯仿真

运行 [START_SIMULATION.m](START_SIMULATION.m)，打开 [AXU5EV_Hybrid_ClosedLoop.slx](closed_loop/AXU5EV_Hybrid_ClosedLoop.slx)。[START_HERE.m](START_HERE.m)保留为同一入口的兼容脚本。

参数位于 [closed_loop/parameters/init_AXU5EV.m](closed_loop/parameters/init_AXU5EV.m)。首次进入时初始化，已有 base 参数及已打开模型的未保存编辑继续保留。停止后需要应用参数文件修改时，显式运行 `init_AXU5EV`。`model_fixed` 可直接准备，C/RTL 后端缺少产物时按提示显式构建。日常操作见[闭环操作说明](closed_loop/README_闭环操作.md)。

默认配置为 `AUM3`。历史研究配置可在停止状态选择 `AXU5EV_Simulation_Motor='AQM30-B2'` 后走相同入口。以 `AXU5EV_Active_Simulation_Motor` 确认实际配置，有未保存编辑时入口保留原参数。切换配置可重新初始化 Host 默认值。两者均使用对象速度，研究配置与实机 E4 模型的 PI、限幅、斜率、对齐和测速存在差异，见[白盒对照](../docs/AXU5EV_EXPERIMENT_WHITEBOX_ZH.md#profiles)。

### 模块怎样组成闭环

参见闭环操作说明中的[模型调度、Runtime 与 FOC](closed_loop/README_闭环操作.md#模块怎样组成闭环)。

## 实机模型

运行 [START_EXPERIMENT.m](START_EXPERIMENT.m)，打开 [AXU5EV_Motor_Control_System.slx](experiment/AXU5EV_Motor_Control_System.slx)。实机算法、函数和参数位于 `experiment/{r5,pl,parameters,scripts}`，与纯仿真源分别维护。参数快照存入实机模型的 ModelWorkspace。

[axu5ev_experiment_parameters.m](experiment/parameters/axu5ev_experiment_parameters.m)把 [init_params.m](MotorControl/init_params.m) 的值映射到模型参数。R5F 工作区还从 [e4.json](MotorControl/e4.json) 读取工程速度上限，核对[速度分层与生成证据](../verification/experiment/e4/review116/MODEL.md)。`axu5ev_experiment('parameters')` 显式刷新停止且已保存的实机模型，写入内存后可显式保存实机源。普通打开保留已有参数和未保存编辑。

以下均为 **实验分区** 的检查或生成。默认 `generate_pl` 用实验总模型选择 AN706、编码器角、占空比转换、FOC 与控制角等边界。`generate_motor` 则指定 `Motor_PL.slx` 的 FOC 边界，另配 E4 的采样与联锁。两条路径的输出不能直接互换。

`axu5ev_experiment('check')` 更新检查主模型的编译、依赖与实机边界。可分别调用 `generate_r5`、`generate_pl` 定向生成，或调用 `axu5ev_experiment('generate',new_work_dir,new_generated_dir)` 串联生成。使用独立空闲 MATLAB 会话，避免覆盖同名模型。工作目录及生成目录均须全新，串联生成的 R5 C 和 PL HDL 分别写入 `new_generated_dir/{r5,pl}`，日志与定向验证写入工作目录。

从任意工作目录进入后，可显式执行检查或生成。下例中的结果目录应换成尚未使用的新版本。

```matlab
root = pwd;  % 已核实身份的分支根目录，不能默认使用旧工作树
run(fullfile(root,'simulation','START_EXPERIMENT.m'))
axu5ev_experiment('check',fullfile(root,'.runtime','experiment','check_new'))
axu5ev_experiment('generate', ...
    fullfile(root,'.runtime','experiment','session_new'), ...
    fullfile(root,'generated','experiment','version_new'))
```

本轮 R5F C [1.179](../generated/experiment/e4_03/r5/AXU5EV_Motor_Control_System.h) 与[生成摘要](../generated/experiment/e4_03/generation.json)配套。仅更改应用不需要重新生成。成套部署从[当前交接](../coordination/HANDOFF.md)进入。历史 AX-04B R1 的 [1.173](../generated/experiment/ax04b_r1_01/r5) 与应用 `0x41585203` 仅供对照，参考[当时的首运行指南](../firmware/r5/motor_control/FIRST_RUN_AX04B_ZH.md)。

## 测试与历史

原数字链壳保留为测试模型 [AXU5EV_DigitalChain_Test.slx](tests/digital_chain/AXU5EV_DigitalChain_Test.slx)。ADC、编码器、数字链和以太网 fixture 保存在 `tests`，选择 ADC、编码器或数字链时，从仓库根执行 `addpath("simulation","simulation/tests"); axu5ev_test_paths`。以太网用例单独选择 tests/ethernet。测试方法见[数字链说明](tests/digital_chain/motor_control_README.md)。

[旧 PL 分立模型](../references/legacy/simulation/experiment_pl/README.md)和 [p3 复现脚本](../references/legacy/simulation/axu5ev_build_pl_target.m) 已移出活动目录。历史复现时显式添加 simulation 和 references/legacy/simulation。旧 [R5 库](experiment/r5/README.md)与 [AN9238](experiment/pl/legacy/README.md) 保留原路径供专项调用。新纯仿真缓存、MEX 与结果位于 `.runtime/closed_loop/<session>`，新实机生成使用调用者指定的新目录。历史 `.runtime/ax01b` 的 MEX/XSI 可供纯仿真只读复用。
