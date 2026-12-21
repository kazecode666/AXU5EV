# PR #102 · 模型、复现材料与工作区整理

日常从[首页](../../README.md)选入口。[工作区指南](../../docs/WORKSPACE_GUIDE_ZH.md)按实验查旧候选、启动配置和原始记录。下表路径相对仓库根，本地归档根为 `.runtime/PR102_01/`，不随仓库分发。

| 原位置 | 分类与处理 | 调用方或理由 | 新位置或入口 |
|---|---|---|---|
| `simulation/closed_loop`、`START_HERE.m` | 现役，保留 | Hybrid 引用 R5 Runtime 与固定点 FOC，初始化检查调用 `m1a_require_float_init` | [纯仿真](../../simulation/START_SIMULATION.m)，兼容入口转到同一路径 |
| `simulation/experiment` | 现役，保留 | `axu5ev_experiment('open')` 查看 R5F 主模型与实验 PL 总模型，主模型也供正式生成 | [实验查看](../../simulation/START_EXPERIMENT.m) |
| `simulation/MotorControl` | 现役，保留 | `motor_config` 引入 experiment 的 parameters、pl、scripts。`generate_motor` 使用主模型与 Motor_PL，分别调用 generate_control 和 generate_pl | [正式生成](../../simulation/MotorControl/generate_motor.m)，不替换实验 PL 总模型 |
| `simulation/archive` 的 7 个 PL 模型及 p3 脚本 | 历史复现，沿用本 PR 已迁移结果 | 旧分立模块与冻结 p3 独立生成，B5 从根目录显式加入两个目录 | [模型说明](../../references/legacy/simulation/experiment_pl/README.md) · [AX-02B B5](ax02b_pl_current_core.md) |
| `simulation/` 的 closed_loop_work 和 test_paths 辅助函数 | 验证，沿用已拆分路径 | 纯仿真准备、运行与 ADC、编码器、数字链夹具分别选路径 | [闭环工作目录](../../simulation/closed_loop/scripts/axu5ev_closed_loop_work.m) · [测试路径](../../simulation/tests/axu5ev_test_paths.m) |
| `simulation/tests`、`experiment/pl/legacy`、`experiment/r5`（后两者在 simulation 下） | 验证与历史复现，保留 | ADC 生成与校验、编码器库、数字链对照、ETH 专项有独立调用。AN9238 仍能显式生成，旧 R5 库供对照 | [测试](../../simulation/tests) · [以太网](../../simulation/tests/ethernet) · [AN9238](../../simulation/experiment/pl/legacy/README.md) · [R5](../../simulation/experiment/r5/README.md) |
| `references/legacy/pmslm_disk` | 历史复现，移出 10 个逐字节相同的重复件 | M1B 直接读 mil 的控制库和 MBDL4。MIL 仿真链接该控制库，回调使用控制、对象、测试初始化，测试脚本相对自身读取 MBDL4 参数。3 模型、5 脚本、2 说明共同保留 | [mil](../../references/legacy/mil) 和[磁盘独有 3 件](../../references/legacy/pmslm_disk/README.md)。完整 13 件本地归档 `pmslm_disk/` |
| `baselines/pr53_p3/source` 和 `simulation/closed_loop/components` | 历史复现与现役，分别保留 | `PMLSM_FOC_FixedPoint`、`PMLSM_PI_FOC_Float_Baseline` 两对同名模型内容均不同 | AX-00 frozen 选前者，active 和两份 `scripts/m1b_verify_*.m` 指向后者 |
| `setup_AXU5EV.m`、`simulink模型/` | 验证，修正转发 | AX-00 active 通过 setup 解析旧初始化名，再定位 `closed_loop/parameters/init_AXU5EV.m`。旧清单只适用迁移当时 | [复验说明](../../verification/AX00_REPRODUCE.md) |
| `generated/` 与 `baselines/` | 构建和复现输入，保留 | C、SV、头文件与清单成套使用。`FOC_DUT_tb.sv` 分别读取 U/V/W 三份 duty 预期数据，内容重合也需各自文件名 | [p3 清单](../../generated/legacy_m3_p3/manifest.json) · [板级清单](../../hardware/axu5ev/motor_control/sources.list) |
| `verification/experiment/an706_t6/chain_timing.csv` | 可删除的重复导出，移出仓库 | 与 T5 同表逐字节相同，T6 结论和长程记录不变 | [T6 索引](../../verification/experiment/an706_t6/README.md)指向 [T5 表](../../verification/experiment/an706_t5/chain_timing.csv)，本地 `an706_t6_chain_timing.csv` |
| `verification/experiment` | 正式证据，保留 | AX-04B IRQ R02 C1 抓包、AN706 20261208 followup 的 E1–E3 原始表、轨迹和截图可追溯实测条件 | [抓包](../../verification/experiment/ax04b/evidence/irq-timing-r02/C1/gem3.pcapng) · [反馈原始记录](../../verification/experiment/an706_board_feedback/20261208/followup/raw) |
| `verification/motor_control/evidence/pwm_cut_windows_20261113_04` | 待定，原位保留 | `physical_cone.txt` 与 `v2/slow_interrupted` 长日志记录当时实现和中断，未确认等价归档 | [原证据](../../verification/motor_control/evidence/pwm_cut_windows_20261113_04) |
| `coordination/reports/path_{active,frozen}_{0,1}.json` | 历史复现，精简 | 保留原版本、状态、每份 67 项信号和相对解析记录，去除进程号与整机搜索路径。旧报告、迁移清单仍按当时版本解读 | 完整原件在本地 `ax00/`。新运行由 `ax00_run_case` 写 `.runtime/ax00/<kind>_<backend>/paths.json` |
| `.Xil/` 和六处 `__pycache__/` | 可重建，迁移 | 无活动 Vivado/Vitis 进程，未见启动配置依赖。脚本、Studio、tests、反馈、AX-04B、Issue 91 缓存只含 pyc | 本地 `vivado_cache/` 和 `py_*`。调整 [.gitignore](../../.gitignore) 仅补充 simulation 编辑备份和 slexprj |
| `.runtime/`、`资料/` | 本地保留 | 历史 Vitis Workspace、启动配置、配套硬件与 ELF、原始结果和厂商资料不拆分 | [工作区指南](../../docs/WORKSPACE_GUIDE_ZH.md) |

## 本地与远端边界

整理前本地索引 2046 项，PR 分支 2036 项。另有 A53 相关差异 18 个路径，不随整理交付。MATLAB MCP 盘点时没有已加载的工程模型。以下内容保持未提交，整理前后逐件核对内容。

| 本地状态与原位置 | 用途 | 去向 |
|---|---|---|
| 已修改 `simulation/experiment/pl/AXU5EV_Experiment_PL_HDL.slx` | 实验 PL 总模型 | 留原位，单独评审 |
| 已修改 `simulation/tests/encoder/AXU5EV_Encoder_Angle_HDL.slx` | 编码器角度 HDL 夹具 | 留原位，单独评审 |
| 已修改 `simulation/tests/encoder/AXU5EV_Encoder_Components.slx` | 编码器组件库 | 与角度夹具同留 |
| 未跟踪 `实验记录/` 共 12 张 | A 相互补和 B/C 相 PWM 各 1 张，A/B/C 死区各 2 张，三相载波各 1 张 | 原件原位，仅本地，未上传 |

## 检查范围

- 静态查保存的 SLX 引用、Library Link、回调与数据字典字段。所查主链未见外部字典引用。PL 另有 Simulink、HDL 和 Motor Control Blockset 库引用。未编译或动态验证库链接。
- MATLAB MCP 分组查 `which -all` 后恢复路径。闭环 Runtime、FOC 和回调落在 components，初始化在 parameters。实验主模型在 experiment，Motor_PL 在 MotorControl，生成函数在 experiment/scripts。编码器在 tests/encoder。历史会话的控制库、MIL 仿真、MBDL4 和初始化在 mil，独有库在 pmslm_disk。
- 核对板级、[实验生成](../../verification/experiment/generated_sources.list)、[Issue 91](../../verification/experiment/issue91/an706_candidate_sources.list) 清单各 114、66、21 份文件。另 6 项 vendor IP 为标识，未实例化。核对 p3 的 29 份设计、1 份 TB、4 份数据和 8 份来源文件与清单一致。检查变更文档的仓库内链接。
- `NOT_RUN`：冒烟、仿真、代码生成、综合布线、上板和功率实验。历史 PASS 仅指原报告。
