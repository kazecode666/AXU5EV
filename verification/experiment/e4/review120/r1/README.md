# PR #120 第 8 节 · 首轮 Review 整改

[kazecode666/AXU5EV #120](https://github.com/kazecode666/AXU5EV/pull/120) · `codex/e4-speed-tuning-position-kp` · 审查基线 `018751d` · [原交付与第一轮证据](../README.md) · [复测卡](../CARD.md)

**七项离线验收通过，实机 NOT_RUN。** 复用 d6。保留原参数范围、A 优先 / B 备选、电流环 PI、q 限幅 ±1.20 Apeak、相过流 1.50 A、行程和位置策略。未增加运行许可、停机判据或高频轮询。主机模拟编码器和回环只验证控制、通信与记录链。

## 配套与完整回退

本机根目录 `D:/Project/AXU5EV/.runtime/e4/d6/`。见[新清单](manifest.json)、[原 app22 清单](../../review119/manifest.json)、[校验和入口实查](validation.txt)。

| 项 | 当前 app23 | 回退 app22 |
|---|---|---|
| 实机源 / ERT | [1.181](../../../../../simulation/experiment/AXU5EV_Motor_Control_System.slx) · [e4_04](../../../../../generated/experiment/e4_04/generation.json) | [1.179](https://github.com/kazecode666/AXU5EV/blob/d55fa75dada4bc8f62b939d494a42b9dacf6b1dc/simulation/experiment/AXU5EV_Motor_Control_System.slx) · [e4_03](../../../../../generated/experiment/e4_03/generation.json) |
| 双核源 | `8f2c046afb5dd6fe36ff1998c7f3da918d29601f` | `53cdaa9f03974b63a6258ed91cf9253118076722` |
| A53 / R5F | `app23/network/build/network.elf`、`app23/control/build/control.elf` | `app22/network/build/network.elf`、`app22/control/build/control.elf` |
| 包和启动 | `package23/`、`app23/network/_ide/launch.json` | `package/`、`app22/network/_ide/launch.json` |
| 应用 / schema / ABI | `0x45344109` / 9 / `0x45340009` | `0x45344108` / 8 / `0x45340008` |
| Studio | 桌面 `Motor Control Studio.lnk` → t11，指纹 `8370ccda…` | `../app22-studio-d55fa75/Motor Control Studio app22.lnk`，指纹 `bbe2f676…` |

两套工作区的启动项均为 `MBDL4_E4_Unified_Auto`，备用 `MBDL4_E4_Unified_Manual`。按整套工作区、双 ELF、包、入口切换。当前 Studio 也已用 app22 编译夹具验过配套和 STOP，调参区隐藏。首轮 1.180 的本机 app23、package23 分别留在同目录的 `app23.018751d`、`package23.018751d`。同名 app23 的两批双核不可混用，沿用提交身份核对。[共享布局与动作](../../../../../integration/ps_pl/AX04B_INTERFACE.md) 已同步。

通过 MATLAB MCP 在原实机模型中编辑 Speed_Loop 和 SpeedTerms，经 `axu5ev_experiment_generate_control` 在 `.runtime/pr120r1/run` 生成并校验，封存 e4_04。用原 package 的冻结参数在临时目录重建、核对后配套 package23。Vitis 2026.1 构建两个 ELF，检查导入源、载入地址、提交、启动路径和 ELF 哈希。三份本机清单各 26/26，e4_04 源 25/25，e4_03 对 d55fa75 源 22/22。两套 params.json 逐字节相同。沿用原 BIT、XSA、LTX、FSBL 和 PL 摘要 968149401。综合、布局布线、板端启动与回退运行均为 `NOT_RUN`。

## 七项结论与第 6.1 节差异

1. **P1-1**　`0f41d5c`。硬复位将反算延迟输入置零，普通拍仍用上拍差值。正负误差均复现旧版恢复第 2、3 拍残留，Kp=1 时为 ±0.32 A，5 kg T3 时为 ±0.02292 A。先让有效拍饱和再 PAUSE 时本拍 I 仍可为 ∓0.0001 A，旧版残留变成 ±0.32004 A。新版复位拍的 I_next、δ、q、iq_ref 均为 0，紧接的三个零误差速度拍也全为 0。[逐拍 r、v、I 与实际提交](speed.csv)包括正负两方向。普通 u=1.30、q=1.20，下一拍扣除 0.04 A。超调只清后继 I。普通回零及 HALT 仍可带 I，PAUSE 清零，见 [IRQ](irq.csv)。
2. **P2-1**　`0f41d5c`。比较行程处理前后给定，限行或首次注入前已起速即撤销候选。双向 v=±2 抢先起速及 ±110 mm 限行后回退 1 μm，原版峰值 0.10 A，新版为 0。正常等斜坡仍到 ±0.10 A，起速后双窗退坡、超时、调幅、关闭重开、重复给定、反向及位置模式见 [SIL](speed.csv)、[IRQ](irq.csv) 和 [MEX / SIL 摘录](validation.txt)。
3. **P2-2**　`e709cfb`、`8f2c046`、`85c10c4`。无反馈只编辑。有效反馈且 PWM 关闭时照常装载。撤销输出后还原每个待采用组的值、版本和请求号。速度及位置同时待采用时中断，恢复反馈后无迟到请求。仅位置待采用时 STOP / 断线均保留速度 v3 和原位置 4。[中断过程](interrupt.csv)和[故障断言](../../../../../tests/test_e4_review.py)还覆盖再次修改及恢复默认。已采用但丢回执的单次 0.019875 请求在重连读板后保存。
4. **P2-3**　`e709cfb`、`85c10c4`。同机 QSettings 以实验目录、地址、端口、应用、PL、参数指纹及固件提交分组。只存实际采用的速度五项和位置 Kp，开机初值、受理、草稿、拒绝及撤销均不覆盖。连接读板后，沿用用户开启反馈，按未使能、初值位、实际初值和组内未调状态各恢复一次。重启 Qt 进程并重建固件实例，隔离设置不变。[请求和实际读回](sessions.json)及[原始趋势](restore.csv)显示 D 与位置 4 的 34 / 35 各一次，采用 tick 5015000 / 5865000。只改 Kp=0.035 后其余保持。普通重连 0 次。0.013139 / 0.355103 跨进程保持。速度恢复默认后再启动只发 35，两组恢复默认后均不发。此项无运动给定、许可或使能，F=0。独立上电、无匹配设置或离开本机均从构建默认值开始。见[操作说明](../../../../../docs/MOTOR_CONTROL_STUDIO_ZH.md)。
5. **P2-4**　`e709cfb`、`85c10c4`。在采样、P0 和 FOC 匹配之外核实实际来源和参与状态。手动 iq_ref=0.300000012 A、q=0、版本同为 85339，匹配为 0。速度 q=0.8191 A 和位置保持 q=0 均为 1。[三帧回看与导出](dq.json)保留原始 iq，按来源区分相同零值。
6. **P3-1**　`85c10c4`。开录时保存上次板端 tick、组版本和补偿计数，事件不挂靠运动版本。[首段 D](D-export.csv)关闭补偿后，[另录 A](A-export.csv)首帧没有旧调参和补偿，只有 tick 249715000 新增的速度 v3 一次。开录后首帧前就变更时也只标一次。验证 CSV、历史读页、波形提示和跳转，见[事件及初值](events.json)。
7. **P3-2**　`e709cfb`、`85c10c4`。F=0.10 A 时直接 STOP / 失联按最后可核实的板端采样 tick 249315000 收尾，故障为 249320000，正常退尽为 307765000。四类均 1 开始 / 1 结束。STOP 无需等下个速度拍。失联重读 249415000 不回填，未收到末帧时主机标中断、时刻未知。见[计数和原因](events.json)。

| 冷启动实际采用 · 速度 | 冷启动实际采用 · 位置 |
|---|---|
| ![速度组自动恢复](restore.png) | ![位置组自动恢复](restore-position.png) |

## 复核入口

- [验证摘录](validation.txt)包含数值 317 项、对齐安全 42 项、测速方向与回绕 183 项，行程和对齐回归。模型与生成 MEX 共 14500 帧，最大绝对差小于 1e-11。模型更新仍有原 runtime_y 初始化告警。与 e4_03 默认回放 10000 × 55 相同，含 7 拍饱和、30 拍超调清 I。五种双核主机夹具共 306910 × 59 一致。位置 0.12 mm、死区 0.02 mm，Kp 从 5 调至 4 得 0.50 → 0.40 mm/s。
- 生成后按[原入口](../README.md)运行 `compare_model(W)`。在仓库根以 GCC 运行本目录 [review_sil.py](review_sil.py) 并传入新目录，另运行上级目录 `sil.py W --baseline-only` 和 `paired.py 新目录 d6绝对路径 --current 8f2c046`。`python scripts/check_a53_ro.py --e4 d6绝对路径 app23` 离线检查配套。首次布局断言把新增字节当作尾部填充，已按双核实际对齐修正并重建。
- 同[首轮环境](../README.md)运行 [test_e4_review](../../../../../tests/test_e4_review.py)、[独立 Qt 子进程](../../../../../tests/e4_restore_client.py)、`test_e4_loops`、`test_e4_link`、`test_e42_stop`、`test_e42_recording`、`test_ch5`、`test_e44_recording`、`test_e44_markers` 和握手的丢回执、app22 回退用例。修正旧测试中的 schema 7、缺失 v_max 和历史界面文案后，69 项及另测恢复条件 1 项通过。前期失败日志保留在本地 `.runtime/pr120r1`。
- `test_e42_flow.Flow.test_servo` 真键入、粘贴、勾选、拖选和切页，[11 组采用](online.csv)通过。`test_e4_handshake.Handshake.test_prior_abi_timeout_and_reconnect` 及 `test_e4_studio.E4Studio` 的 disconnect_history、narrow_disconnect、stale_live_feedback、position_rejected_update、stop_during_enable、fault_and_stop_preemption 共 7 项通过。回环时序仅供离线检查。
- [第 6.2 节复测](../CARD.md)留给现场验证。实际断电恢复、失联时外部输出、ARM 耗时、链路持续运行、静摩擦和带载正反向均为 `NOT_RUN`。
