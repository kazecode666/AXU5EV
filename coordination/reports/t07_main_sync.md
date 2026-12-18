# T07 · 本地 main 同步与实机工程入口

任务范围为 kazecode666/AXU5EV 的 Windows 工程 `D:/Project/AXU5EV`。本地执行结果待填，以下先记录远端核查结果。关联 [T05](t05_f28335_axu5ev_review.md) 和 [T06](../../simulation/MotorControl/T06.md)。

## 远端已核对

2026-12-18，#96 已合入 main，提交 `9cc189002d55745281cf980d93c978c5b1b082e0`，含 #97。相对 T06 记录的旧工作分支提交 [010c54d 的差异](https://github.com/kazecode666/AXU5EV/compare/010c54d0eb7ba9677c7a6d0e1cb1a174d9e46a97...9cc189002d55745281cf980d93c978c5b1b082e0) 共 122 个文件，涉及的 SLX 只有新增的 Motor_PL 和更新的 AXU5EV_Motor_Control_System。此前三份本地修改的 SLX 均不在差异列表。执行前仍需核对实时分支、索引、本地文件及未跟踪路径。

## 工程入口

| 目的 | 仓库路径或本机路径 | 核对重点 |
|---|---|---|
| 纯仿真 | [START_SIMULATION.m](../../simulation/START_SIMULATION.m) | 与实机参数路径分开 |
| 打开实验模型 | [START_EXPERIMENT.m](../../simulation/START_EXPERIMENT.m) → [axu5ev_experiment('open')](../../simulation/experiment/scripts/axu5ev_experiment.m) | 同时打开 R5 源模型与 AXU5EV_Experiment_PL_HDL，后者有本地改动 |
| 正式实机 R5 | [AXU5EV_Motor_Control_System.slx](../../simulation/experiment/AXU5EV_Motor_Control_System.slx) | 检查同名模型是否仍来自 .runtime 快照 |
| 正式实机 PL | [Motor_PL.slx](../../simulation/MotorControl/Motor_PL.slx) | [generate_motor.m](../../simulation/MotorControl/generate_motor.m) 显式选用该文件并保存模型，T07 不执行 |
| 日常调参 | [init_params.m](../../simulation/MotorControl/init_params.m) | [motor_config.m](../../simulation/MotorControl/motor_config.m) 检查日常参数，台架保护另行评审 |
| 后续构建 | [build.ps1](../../simulation/MotorControl/build.ps1) | 会更新生成源和 Studio 参数，T07 只读检查依赖 |
| 已冻结的历史工程 | `.runtime/MotorProtection/Drive/MBDL4_CONTROL` | Vivado 对应 `hardware/project/ax02a_ps.xpr`，Vitis 对应 `vitis`，手动项 MBDL4_CONTROL_Manual |
| 已冻结的历史包 | `.runtime/MotorProtection/bundle` | 核对 [清单](../../simulation/MotorControl/manifest.json) 和 [校验脚本](../../simulation/MotorControl/verify.ps1)，#96 合并不自动更新该包 |

## 本地执行记录

| 项目 | 状态 | 应提交的证据 |
|---|---|---|
| 同步前盘点 | NOT_RUN | 当前分支、HEAD、main、origin/main、其他工作树占用及冲突检查 |
| 文件保全 | NOT_RUN | 三份模型、实验记录和其他本地变更的前后计数、哈希比对及索引状态 |
| 本地 main 同步 | NOT_RUN | 最终分支、三处 SHA、与核对目标的一致性和保留的工作区差异 |
| MATLAB 路径 | NOT_RUN | 实际解析路径、已加载同名模型的 FileName 和 Dirty、残留快照与处理情况 |
| 构建依赖与冻结包 | NOT_RUN | 工具版本、项目与启动项、校验结果、旧包与当前源码差异 |
| T08 准备情况 | NOT_RUN | 可开展的离线工作、未决事项及新输出目录建议 |

## 范围

本轮不生成代码或修改模型，不操作板卡。默认保护未配置，禁止功率启动。后续构建与功率实验分开判断。
