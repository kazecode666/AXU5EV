# AXU5EV · R5F + PL 永磁直线电机研究平台

AXU5EVB-E 与 AQM30-B2 并联电机。按工作目的选择入口，MATLAB 只添加该入口需要的目录。

| 要做的事 | 入口 | 使用的模型 |
|---|---|---|
| 纯仿真 | [START_SIMULATION.m](simulation/START_SIMULATION.m) | [Hybrid 闭环](simulation/closed_loop/AXU5EV_Hybrid_ClosedLoop.slx)与[仿真参数](simulation/closed_loop/parameters/init_AXU5EV.m) |
| 查看实验分区 | [START_EXPERIMENT.m](simulation/START_EXPERIMENT.m) | [R5F 主模型](simulation/experiment/AXU5EV_Motor_Control_System.slx)与[实验 PL 总模型](simulation/experiment/pl/AXU5EV_Experiment_PL_HDL.slx) |
| 正式生成 R5F C 与 PL HDL | 按[构建说明](simulation/MotorControl/README.md)调用 [generate_motor.m](simulation/MotorControl/generate_motor.m) | 同一 R5F 主模型与 [Motor_PL](simulation/MotorControl/Motor_PL.slx)，依赖 [experiment](simulation/experiment) 的参数映射和生成脚本 |

[日常参数](simulation/MotorControl/init_params.m) 经[参数映射](simulation/experiment/parameters/axu5ev_experiment_parameters.m)供实验模型使用，详见[实机模型说明](docs/AXU5EV_EXPERIMENT_WHITEBOX_ZH.md)。

正式生成会保存两份源模型。默认禁止功率启动。仅查看模型时使用查看入口。

## 目录导航

- [运行说明](simulation/README_运行说明.md) · [工作区、旧候选与实验数据](docs/WORKSPACE_GUIDE_ZH.md) · [当前交接](coordination/HANDOFF.md)
- [Motor Control Studio](docs/MOTOR_CONTROL_STUDIO_ZH.md) · [E3-1 连接、整口操作与回退](verification/experiment/e3/CONTROL_ZH.md) · [GEM3 启动记录](firmware/r5/motor_control/FIRST_RUN_GEM3_ZH.md)
- [硬件](hardware/axu5ev) · [R5 固件](firmware/r5) · [PS–PL 接口](integration/ps_pl/AX04B_INTERFACE.md) · [生成源](generated)
- [专项测试](simulation/tests) · [验证证据](verification) · [阶段报告](coordination/reports) · [历史来源](references/legacy) · [整理清单](coordination/reports/sim_layout.md)
