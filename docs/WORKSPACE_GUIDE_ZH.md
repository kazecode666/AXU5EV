# 工作区、上板工程与数据保存位置

## 当前工作区与配套包

[#123 R6 阻断与验收](../verification/experiment/e4/review123/r6/README.md) · [#123 R5 历史](../verification/experiment/e4/review123/r5/README.md) · [#122 R1 配套与回退](../verification/experiment/e4/review122/r1/README.md) · [#122 通信交付与复测](../verification/experiment/e4/review122/README.md) · [#121 交付与复测](../verification/experiment/e4/review121/r1/README.md) · [#120 交付索引](../coordination/tasks/e4_speed_tuning_position_kp.md) · [现场复测卡](../verification/experiment/e4/review120/CARD.md)。保留[原 CH5 三点](../verification/studio/ch5_recovery.md)与已审核的待下发提案。app22、app23 优先带出同链、同量程、同配套的最新合格回读记录，无匹配时再核验待下发 P3，人工确认后应用，不要求开记录。新版本上板与真实回读 `NOT_RUN`。

| 位置 | 使用方式 |
|---|---|
| 桌面入口原工作树 t11 | PR #123 分支 `codex/e4-alignment-and-speed-layout`，Studio 起始目录不变。 |
| `D:/Project/AXU5EV` | 另一工作树，保留三份本地 SLX、`实验记录/`、厂商资料、工具环境及旧部署。该目录的分支不能代表当前交付，见[工作树核对](../coordination/reports/e4_2_history.md)。 |
| `.runtime/e4/d6`（另一工作树） | 当前硬件及平台根。`hardware/` 内 BIT/XSA/LTX、`platform/dual/`、FSBL、原 `package/` 和 `e4_motor.json` 按[app22 清单](../verification/experiment/e4/review119/manifest.json)配套。 |
| `d6/app28` | [#123 R6 离线候选](../verification/experiment/e4/review123/r6/manifest.json) · [阻断与验证记录](../verification/experiment/e4/review123/r6/README.md)。1.192、e4_11、package28、schema 10，双核 `ae70aeceda58f8514a8bcae6d40e9547e5ceaae5`，Studio `6f62f20825032e4ac5be59c762de345183a9313b`。指纹 `65ca771ac41125301a2c9085541b1dcd8b8fa8ee3bc0aa12731bd6d6c78ea49e`。原桌面入口，未获准上板。 |
| `d6/app27b` | 回退专用，入口 `D:/Project/AXU5EV/.runtime/e4/app27b-studio-2a0bb97/Studio app27b.lnk`。旧判据有误放。[#123 R5 历史](../verification/experiment/e4/review123/r5/manifest.json)。模型 1.191、e4_10、d6/package27b，双核 `bac1925077324e89b62eb72f7aa95d12ac3bff52`，Studio `2ab4f156c8887783964508dcf0c0cf75da3fa2eb`。参数指纹 `f2b2644e4f78980b6538e381a839a04fae63543fa559cd82463b52495f88600e`。Auto / Manual 启动配置已生成，现场未验证。 |
| `d6/app27` | 双核 5fe7d08、1.190、e4_09、package27。单计数扰动失败，只读历史。 |
| `d6/app26` | [#123 R4 历史配套](../verification/experiment/e4/review123/r4/README.md)。双核 e355b94、1.189、e4_08、package26、Studio 7cf50f2。使用 e4 根下 `app26-studio-6f6ab1d/Studio app26.lnk`。 |
| `d6/app25b` | [#123 R3 历史配套](../verification/experiment/e4/review123/r3/README.md)，双核 ed4d41f、e4_07 1.188、d6/package25b、Studio 166c09c。配 e4 根下 `app25b-studio-d510e0f` 中的独立快捷方式。复用 d6，保留 Auto / Manual 启动文件。app25 是中间构建，未通过补充错角试验。未启动、未实测。 |
| `d6/app24b` | [#123 R2 历史配套](../verification/experiment/e4/review123/r2/README.md)，双核 709bf5f、e4_05 1.186、d6/package24、匹配快照在 e4 根下 `app24b-studio-c182844`，使用其中独立入口。沿用 d6 PL。app24 是中间构建，不能混用。未启动、未实测。 |
| `d6/app23` | 回退用 Vitis 2026.1 工作区，配 e4 根下 app23-studio-a6b81cf 的独立快捷方式，e4_04、`d6/package23/`，双核 `ae7901f`。FLOW → network → Debug → `MBDL4_E4_Unified_Auto`，备用 `MBDL4_E4_Unified_Manual` 不配置 PL。[清单](../verification/experiment/e4/review122/r1/manifest.json) · [入口核实与回退](../verification/experiment/e4/review122/r1/README.md)。 |
| `d6/app23.72feabb` | [#122 首轮双核与启动配置](../verification/experiment/e4/review122/manifest.json)配 e4 根下 `app23-studio-3f50ab9/Motor Control Studio app23 72feabb.lnk`。整套恢复到 app23 前先保留当前工作区。 |
| `d6/app23.f8252c0` | [#121 R1 旧双核与启动配置](../verification/experiment/e4/review121/r1/manifest.json)，配 e4 根下 `app23-studio-a35f4e4/Motor Control Studio app23 f8252c0.lnk`。切换时保留当前工作区，整套恢复到 app23。`app23.f8252c0.ide` 单独保留原 IDE 启动文件差异。 |
| `d6/app22` | 原工作区，沿用 d6 和 e4_03。完整回退配用 e4 根下 `app22-studio-d55fa75/Motor Control Studio app22.lnk`。新 Studio 保留原操作，隐藏在线整定。双核源 `53cdaa9`，见[配套清单](../verification/experiment/e4/review119/manifest.json)。FLOW → network → Debug → `MBDL4_E4_Unified_Auto`，备用 `MBDL4_E4_Unified_Manual` 不配置 PL。 |
| `d6/app21` | [#118 原清单](../verification/experiment/e4/review118/app21/manifest.json)，双核源 `ea188a7`。当前入口仅监测与 STOP。整套回退配用 e4 根下 `app21-studio-3ad3ba1/Motor Control Studio app21.lnk`。旧工作区启动文件有本地修改，使用前先按[差异与恢复说明](../verification/experiment/e4/review119/README.md#回退)核对。 |
| `d6/app20` | [第 8 节原清单](../verification/experiment/e4/review118/app20/manifest.json)，双核源 `0aa9b1a`，保留对照。当前桌面入口仅监测与 STOP。 |
| `d6/app19` | [第 7 节原清单](../verification/experiment/e4/review118/manifest.json)，双核源 `d88ea35`，保留对照。当前桌面入口仅监测与 STOP。 |
| `d6/app18` | [原清单](../verification/experiment/e4/review117/manifest.json)，双核源 `86a90d8`。回退配对 e4 根下 `app18-studio-c45aff8/Motor Control Studio app18.lnk`，不覆盖桌面入口。新入口对 app18 仅监测与 STOP。 |
| `d6/app17` | [原配套](../verification/experiment/e4/review116/r1/manifest.json)，双核源 `090ed6f`。完整回退使用该工作区及本机 e4 根下 `app17-studio-f504832/Motor Control Studio app17.lnk`。当前桌面入口对 app17 仅监测与 STOP。 |
| `d5/app16` | [回退清单](../verification/experiment/e4/review115/manifest.json)，schema 7，双核 `2503e94`。同时使用 d5 的硬件、平台、FSBL、双核和 `D:/Project/AXU5EV/.runtime/e4/app16-studio-b354031/Motor Control Studio app16.lnk`。该目录保留原 Studio、P3 和 `launch.original.json`，原工作区的启动文件与清单差异见[回退说明](../verification/experiment/e4/review116/README.md)。新版 Studio 对 app16 仅观察与 STOP。 |
| `d4/app15` | [回退清单](../verification/experiment/e4/review114d/manifest.json)及[旧操作卡](../verification/experiment/e4/review114/CARD.md)，schema 6，双核 `2e5613c`，保留原启动项。新版 Studio 对其只读并可 STOP。完整回退要同时使用 d4 硬件、平台、双核，关闭 Studio、备份当前提案，再把 `D:/Project/AXU5EV/.runtime/e4/app15-studio-4601fd7/P3.json` 复制回待下发路径，使用该快照的 `Motor Control Studio app15.lnk`，保留桌面原入口。 |
| `d4/app14` | [旧清单](../verification/experiment/e4/review114c/manifest.json)对应双核 `fe0577a` 及原 Auto / Manual。回退时关闭 Studio，保留当前提案，将 `D:/Project/AXU5EV/.runtime/e4/app14-studio-17ad1c8/P3.json` 复制回实验根目录的 `CH5标定/待下发/P3.json`，使用快照内的 `Motor Control Studio app14.lnk`。该版仍有预充电压窗口及等待超时。 |
| `d4/app13` | [旧清单](../verification/experiment/e4/review114b/manifest.json)对应双核 `7a2fc91` 和原 Auto / Manual。回退时关闭 Studio，保留当前提案，将 `D:/Project/AXU5EV/.runtime/e4/app13-studio-41110fa/P3.json` 复制回实验根目录的 `CH5标定/待下发/P3.json`，使用该快照内的 `Motor Control Studio app13.lnk`。旧版保留其原预充流程。 |
| `d4/app12b` | [旧清单](../verification/experiment/e4/review114/manifest.json)对应原双核 `87a52c3` 和原 Auto / Manual。回退时关闭 Studio，保留当前提案，将 `D:/Project/AXU5EV/.runtime/e4/app12b-studio-aa5e020/P3.json` 复制回实验根目录的 `CH5标定/待下发/P3.json`，使用快照目录内的 `Motor Control Studio app12b.lnk`。切回 app15 使用 `.runtime/e4/app15-P3.json` 副本和原桌面入口。各版都须重新确认与回读。 |
| `d4/app11` | [整套回退](../verification/experiment/e4/review111c/manifest.json)。换回双核 `100e965` 和原一键项，打开 `D:/Project/AXU5EV/.runtime/e4/app11-studio-aae64aa/Motor Control Studio app11.lnk`。桌面原快捷方式仍用于 t11。 |
| `d4/app10` | [第二轮清单](../verification/experiment/e4/review111b/manifest.json)对应双核 `0330b94` 和原 Auto / Manual 启动项。整套回退用原解释器和模块参数，起始目录 `D:/Project/AXU5EV/.runtime/e4/app10-studio-de83567`。app10 缺少同帧回读字段，勿混用 app11 Studio。 |
| `d3/app9` | 回退配套用原解释器和模块参数，起始目录 `D:/Project/AXU5EV/.runtime/e4/app9-studio-060a36d`。[首轮清单](../verification/experiment/e4/review111/manifest.json)。A53_0 `network/build/network.elf`、R5F_0 `control/build/control.elf` 均为 `9448379`，schema 5。原始 `network/_ide/launch.json` 是手动项。app8、app8b、app8c 是旧判据的中间构建，请勿使用。 |
| `d3/app7` | [CTRL_EN 修复包](../verification/experiment/e4/review110/manifest.json)。保留两核 `23afd5a`、schema 4 和现场一键项。回退用原解释器和模块参数，起始目录 `D:/Project/AXU5EV/.runtime/e4/app7-studio-82b29b3`。 |
| `d3/app6` | [原统一配套](../verification/experiment/e4/review14/README.md)，整套回退使用两份 `c919ccd` ELF 和原一键 Debug 项。Studio 用原解释器和模块参数，起始目录用独立快照 `D:/Project/AXU5EV/.runtime/e4/app6-studio-d40a1d6`，保留当前快捷方式。 |
| `d3/app5` | [第 13 节回退清单](../verification/experiment/e4/review13/manifest.json)使用同一 d3 硬件和平台，换回 app5 两核和启动项，原解释器及模块参数配 `D:/Project/AXU5EV/.runtime/e4/app5-studio-90a24b9`。App、ABI 与参数相同，按两核提交区分。 |
| `d2/app4` | [第 12 节旧包](../verification/experiment/e4/unified/manifest.json)连同同目录硬件、平台和启动项整套回退。原解释器和模块参数不变，工作目录选 `D:/Project/AXU5EV/.runtime/e4/app4-studio-4b824f1`。app4 的 PL、邮箱和审核依据与 app6 不兼容。 |
| `d1/app3` | [旧版](../verification/experiment/e4/app3/README.md) `MBDL4_E4_2_Manual` 仅无母线禁驱动。回退整套 d1/app3，旧桌面入口可在 `D:/Project/AXU5EV/.runtime/e4/app3-studio-906bb30` 用同一解释器和参数启动。不要覆盖当前快捷方式。 |
| `d1/app2` | [#107 整套回退清单](../verification/experiment/e4/review1/manifest.json)及其同版 Studio。旧手动项 `MBDL4_E4_Manual`，App `0x45344102`，禁用 F_Reset，要求 CH5，不能按 app3 卡操作。 |

桌面 `Motor Control Studio.lnk` 用 `D:/Project/AXU5EV/.runtime/studio/venv/Scripts/python.exe` 执行 `-m scripts.motor_control_studio`。加载源码取决于快捷方式的起始目录。当前应命中 t11 下的 [Studio 包](../scripts/motor_control_studio)与 [E4 参数](../scripts/motor_control_studio/e4_motor.json)。迁回主线前先核实 #111 的修复提交已在目标工作树、保全本地编辑、对照应用及参数，再按[交付说明](../verification/experiment/e4/review111/README.md)核对快捷方式并离线复查。旧目录不能只因分支已合入就移除。

## 日常入口

| 用途 | 入口与位置 |
|---|---|
| 纯仿真 | [START_SIMULATION.m](../simulation/START_SIMULATION.m)打开[混合闭环模型](../simulation/closed_loop/AXU5EV_Hybrid_ClosedLoop.slx)，使用[纯仿真参数](../simulation/closed_loop/parameters/init_AXU5EV.m)。[START_HERE.m](../simulation/START_HERE.m)是兼容入口。 |
| 正式 R5F + PL 代码生成 | 按 [MotorControl](../simulation/MotorControl/README.md) 调用 [generate_motor.m](../simulation/MotorControl/generate_motor.m)，使用 [R5F 主模型](../simulation/experiment/AXU5EV_Motor_Control_System.slx) 和 [Motor_PL](../simulation/MotorControl/Motor_PL.slx)。默认禁止功率启动。 |
| 实验分区查看 | [START_EXPERIMENT.m](../simulation/START_EXPERIMENT.m)打开[实机主模型](../simulation/experiment/AXU5EV_Motor_Control_System.slx)，使用[实机参数映射](../simulation/experiment/parameters/axu5ev_experiment_parameters.m)和模型内的 Model Workspace 快照。 |
| E4 打包与双核构建 | [参数与生成校验](../scripts/e4_params.py)组合 T06 FOC 和 [E4 ERT](../generated/experiment/e4_11/r5)。[应用构建](../verification/experiment/e4/firmware.ps1)按 XSA 与手写源码生成两核 ELF 及新启动项。进入独立运行目录，保留旧包。 |
| 直接使用已配套工程 | 核对同套清单和启动项，用桌面 Studio。无需运行模型生成器。实验记录和原始仪器文件单独保存。 |
| 模型打开、检查和生成说明 | [Simulink 双入口](../simulation/README_运行说明.md) |
| 当前交付、验收进度和下一步 | [HANDOFF](../coordination/HANDOFF.md) |
| 独立 J16 接口板静态验证 | [VIO 测试工程](../hardware/axu5ev/j16_level_test/README.md) · [接口板首板记录](https://github.com/kazecode666/J16-MBDL4-Module/blob/main/docs/writing/interface_board_static_test_record.md) |

## 从模型找到源码

查看实验分区使用[实验 PL 总模型](../simulation/experiment/pl/AXU5EV_Experiment_PL_HDL.slx)。正式生成会保存 R5F 主模型和 Motor_PL，先读[参数入口](../simulation/MotorControl/init_params.m)和[配置脚本](../simulation/MotorControl/motor_config.m)。[参数映射](../simulation/experiment/parameters/axu5ev_experiment_parameters.m)、[R5 生成](../simulation/experiment/scripts/axu5ev_experiment_generate_control.m)和 [PL 生成](../simulation/experiment/scripts/axu5ev_experiment_generate_pl.m)均在 experiment。更改算法从模型源入手。

旧实验按[专项夹具](../simulation/tests)、[历史 PL](../references/legacy/simulation/experiment_pl/README.md)、[MIL 来源说明](../references/legacy/pmslm_disk/README.md)和 [AX-02B B5](../coordination/reports/ax02b_pl_current_core.md)查找。需要旧初始化名的 AX-00 使用 [setup_AXU5EV](../setup_AXU5EV.m) 和[转发脚本](../simulink模型/init_PMLSM_PI_FOC_Float_Baseline.m)。仅在独立会话添加对应路径。

## 历史 AX-04B R1 候选

相对仓库根目录，SELFTEST 位于 `.runtime/experiment/ax04b/selftest_r1_02`，REAL 位于 `.runtime/experiment/ax04b/real_r1_02`。两者的应用身份均为 `0x41585203`，R5 生成源对应模型 1.173。各自的 `vitis/` 配套其 `hardware/` 中的 bit、ltx 和 XSA，硬件从相应的 `*_02/hardware` 复用。候选组合、应用、FSBL 和启动项按首运行指南逐项对应。实板执行和物理 IO 验收仍为 `NOT_RUN`。[首运行指南](../firmware/r5/motor_control/FIRST_RUN_AX04B_ZH.md) · [生成 R5 C](../generated/experiment/ax04b_r1_01/r5) · [结果索引](../verification/experiment/ax04b/results.json)

## 目录职责与数据保留

| 位置 | 保存内容 |
|---|---|
| [simulation/closed_loop](../simulation/closed_loop) 与 [simulation/experiment](../simulation/experiment) | 两套按用途独立维护的模型、算法和参数。打开入口保留未保存编辑，并遵循各自参数刷新规则。 |
| [simulation/tests](../simulation/tests) 与 [references/legacy/simulation](../references/legacy/simulation) | 显式测试 fixture 与历史生成入口。 |
| `.runtime/closed_loop/<session>` | 本地纯仿真缓存、MEX 与结果。 |
| `.runtime/experiment/<新目录>` 或 `.runtime/e4/<新目录>` | 新生成的日志、定向验证和其他本地产物。生成时显式选择独立目录。 |
| [generated/experiment](../generated/experiment) | 版本化实机生成 C/HDL。当前 R5 源依候选索引选择。 |
| [hardware/axu5ev](../hardware/axu5ev)、[firmware/r5](../firmware/r5)、[firmware/a53_ro](../firmware/a53_ro)、[integration/ps_pl](../integration/ps_pl) | 板级脚本、R5F 控制、A53 网络与双核邮箱、启动配置和 PS–PL 接口。 |
| [verification](../verification) 与 [coordination/reports](../coordination/reports) | 入库的精简验证证据和阶段报告。 |
| [baselines](../baselines)、[generated/legacy_m3_p3](../generated/legacy_m3_p3)、[references/legacy](../references/legacy) | 来源、冻结候选及可复用历史基线。 |
| `资料/` 与 `references/local_only/` | 本地厂商资料。 |

每次实验使用未占用的结果目录，保存同次输入条件、候选身份、原始记录和分析结果。既有 Workspace、源、原始数据和失败记录保留原路径。分析结论以该次输入和实际捕获范围为准。`.runtime/` 使用 Git 忽略规则，推送仓库只提交可公开的精简证据。需另行备份原始实验时，成套保存该次输出及匹配的参考和候选来源。

## 实验记录

在 Studio 中按本次实验号核对目录、时间窗和启动代号。保留 `experiment.json`、`trend.csv`、可选 Trace、诊断快照和现场备注。外部仪器原始数据单独保留，核对时间基准后再关联。回看旧记录时，缺失的有效位、版本、故障编号及现场信息保持未知。具体步骤见 [Studio 说明](MOTOR_CONTROL_STUDIO_ZH.md)。

## 历史候选与实验数据

| 阶段 | 原路径与证据 |
|---|---|
| AX-02A | 原始回放与计时在 `.runtime/ax02a/`，含 `board_manual/`、`replay/` 和多套 Vitis Workspace。完整 motion 与 alignment/reset 的实际结果和遗留验收见[板测结果](../coordination/reports/ax02a_full_board_results_2026-11-02.md)。 |
| AX-02C1 / C2 | 原始硬件、软件和采集保留在 `.runtime/ax02c/` 与 `.runtime/ax02c2/`。[C1 实测摘要](../verification/ax02c/board_aux_fixed_01) · [C2 性能版签收](../verification/ax02c2/board_perf_r1_01/README.md) |
| ETH-01 / ETH-02 | 原始采集在 `.runtime/ethernet/eth01/board/` 与 `.runtime/ethernet/eth02/board/`。[ETH-01 r3 证据](../verification/ethernet/eth01/board_r3/README.md) · [ETH-02 实测证据](../verification/ethernet/eth02/board_results/README.md) |
| PR41 数字链冻结候选 | 原硬件、R5 Workspace 和 SDF 留在 `.runtime/motor_control/`。[离线结果](../verification/motor_control/results.json) · [历史工程说明](../hardware/axu5ev/motor_control/README.md#pr41-数字链历史) |

早期 Workspace、完整场景目录、使用过的日志路径和命令可追溯到[原工作区指南](https://github.com/kazecode666/AXU5EV/blob/ae1a496f8260015dfd79f2998a6d9535a97fa1f5/docs/WORKSPACE_GUIDE_ZH.md)和[历史交接](../coordination/HANDOFF_HISTORY_2026-10-31.md)。本轮见[整理清单](../coordination/reports/sim_layout.md)，此前见[既有历史记录](../coordination/reports/workspace_cleanup_2026-10-31.md)。
