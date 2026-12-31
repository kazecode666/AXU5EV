# PR #120 · app23 工程交付和离线验收

> 本页保留第 7 节首轮证据。[第 8 节整改](r1/README.md)保留首轮版本。[第 9 节整改](r2/README.md)保留第二轮证据。[第 10 节整改](r3/README.md)保留第三轮证据。当前 app23 配套见[第 11 节整改](r4/README.md)。

[kazecode666/AXU5EV #120](https://github.com/kazecode666/AXU5EV/pull/120) · [第二阶段计算与选择](design.md) · [第四阶段复测卡](CARD.md) · [运行摘录](validation.txt) · [本机清单及每个文件的 SHA-256](manifest.json)

**第二、三阶段离线通过，第四阶段 NOT_RUN。** 分支 `codex/e4-speed-tuning-position-kp`，`922ea5e` 纳入 main `d55fa75`（含 #118、#119）。历史 015～017 是 app21 的实测。本目录的控制响应、截图和通信数字均来自离线环境。未连接板卡，未执行复位、下载、上电、运动、PL 重建或合并。

## 配套和回退

本机根目录为 `D:/Project/AXU5EV/.runtime/e4/d6/`。以下为该目录下的相对路径。两版均使用原 hardware、platform/dual 和 FSBL。

| 项目 | app23 | 原 app22 |
|---|---|---|
| 模型、生成源 | [实机模型](../../../../simulation/experiment/AXU5EV_Motor_Control_System.slx) 1.180，`0fc2b62`，[e4_04](../../../../generated/experiment/e4_04/generation.json) | 1.179，见 [d55fa75 的模型](https://github.com/kazecode666/AXU5EV/blob/d55fa75dada4bc8f62b939d494a42b9dacf6b1dc/simulation/experiment/AXU5EV_Motor_Control_System.slx)，[e4_03](../../../../generated/experiment/e4_03/generation.json) |
| 双核源 | `5aafad7d810654daee0840b3d72265a24592e456` | `53cdaa9f03974b63a6258ed91cf9253118076722` |
| A53_0 | `app23/network/build/network.elf` | `app22/network/build/network.elf` |
| R5F_0 | `app23/control/build/control.elf` | `app22/control/build/control.elf` |
| 参数、启动 | `package23/`，`app23/network/_ide/launch.json` | `package/`，`app22/network/_ide/launch.json` |
| 版本 | 应用 `0x45344109`，ABI `0x45340009`，schema 9 | 应用 `0x45344108`，ABI `0x45340008`，schema 8 |
| 校验 | [新清单](manifest.json) 26/26 | [原清单](../review119/manifest.json) 26/26 |

Vitis 2026.1 工作区为相应 app 目录，FLOW → network → Debug → `MBDL4_E4_Unified_Auto`，备用 `MBDL4_E4_Unified_Manual` 不配置 PL。只校验启动项及其引用。本轮双核编译、链接、导入源码、ELF 地址与嵌入提交、BIT/XSA/LTX、FSBL 和原时序报告检查通过。PL 仍为 `0x45345006`、`pl_hash=968149401`。两版 `params.json` 字节相同，28 项 FOC 对照及 IP 定义核对通过。冻结包、原 `e4_motor.json`、旧工作区和实验原件未覆盖。按各自提交核对封存文件，旧版 22/22、新版 25/25。新 R5 摘要 `481c1075f05889f32ae1ba70c6a533129d1659a8726ceda9504070d1a29424ac`，总指纹 `0b9b23021b218454841103f4d95310d5d88eaef30d7af81e636dc4966fa0da03`。

- 桌面 `Motor Control Studio.lnk` 保持原入口。核对实际目标 `D:/Project/AXU5EV/.runtime/studio/venv/Scripts/python.exe -m scripts.motor_control_studio`，起始目录 `C:/Users/lww/.codex/worktrees/t11/AXU5EV`。按此环境导入 window 和参数，确认 Studio `d4aa2df` 匹配上述新双核和指纹。app22 可沿用原有操作，新写入区隐藏。app21 及更早 E4 配套仅观察和 STOP。
- **整套回退**时保留本轮实验，退出当前 Studio，选原 d6/app22 工作区、原启动项和两份旧 ELF，使用 `D:/Project/AXU5EV/.runtime/e4/app22-studio-d55fa75/Motor Control Studio app22.lnk`。已核对独立目录加载旧源码和指纹 `bbe2f676b7a7af7929bc99b213adeddc8e9209b2879a7c76cb6d59206414be90`。恢复新版时使用 app23 整套和桌面原入口。两个工作区不混用参数或双核。已用旧双核源码和原包验证新 Studio 的握手、权限、隐藏调参与 STOP。现场回退启动未执行。

## 实现与控制拍

1. 只改实机模型源及配套，不动纯仿真模型。Speed_Loop 用 SpeedTerms（SID 1780）接替原 927/926 的增益计算，动态限幅 1786 接替 953。PositionGain（1783）接替 825。保留原求和、复位、反算延迟、死区、限速和到位。`loop_tuning` 为 6 个 double，次序为速度 Kp、Ki、L、补偿开关、幅值、位置 Kp。零配置走冻结值。`loop_observation` 取实际使用的 5 个速度参数、r、v、e、P、本拍 I、F、硬复位、清积分、位置 Kp。q 和 δ 取 ERT 实际状态。适配层只传值和记拍。
2. 默认 `0.030 / 0.050 / 0.20 / 关 / 0 / 5`。速度参数在 1 ms 拍成组采用，位置独立 10 ms。旧 I 在本拍两条计算路径均先夹到 ±L。正常时 `u=(P+F)+I`，`q=clip(u,±1.20)`，`I_next=clip(I+Ki·0.001·e−0.4·δ_prev,±L)`，`δ=u−q`。同误差 ΔP=ΔKp·e。硬复位优先，原超调条件只清后继 I。普通回零和 HALT 保留原语义。手动、速度和位置仍共用 q 上限 1.20，d 上限 0.50，矢量 1.30，实测相电流过流阈值 1.50 A。原生成验证中滞后的 0.30 断言同步到现有 1.20。未改电流 PI、保护或新增停机条件。
3. 旧 DSP 的 IIR、1/3 mm/s 滞环与 0.40/0.05 A 常数未启用。独立速度新请求在 |v|≤1 时准备，同向 r 超过 0.5 后沿 r 方向 20 ms 升至所选幅值。两个不重叠 5 ms 窗确认同向速度至少 3 或满 1 s 后，以 200 ms 退到零。降幅、关闭、目标归零、换向、模式切换、限行、超调、故障和复位见[逐拍样本](terms.csv)。同次请求中改参、再停、重复同向给定不会重新触发。位置保持不加 F。
4. [接口](../../../../integration/ps_pl/AX04B_INTERFACE.md)独立动作 34/35，复用命令和短临界区，回执受理、实际装载、闭环执行分开。速度增益只作表示与运算检查。Kp 和 Ki·0.001 各自须在 `[DBL_MIN,DBL_MAX/2^63]` 内。正正规数避免跨平台下溢，全有符号 64 位计数跨度乘 0.2 再加斜坡仍小于 2^62，留一位给反算。无 h、M、旧区间、白名单或按步长取整。L 为 0.10～0.60，F 幅值为 0～0.10，位置为 4～6。拒绝不改原值。重启恢复默认，重连先读回，不写 Flash。

## 分层验证

| 层次 | 结果与证据 |
|---|---|
| 模型和 ERT | 经 MATLAB MCP 更新、原入口生成 Cortex-R ERT 15 个文件，MEX 317 项、275136 IRQ 通过，含行程和对齐检查。原 runtime_y 初始值警告仍在，Init_State_Num 初始取 0。[同输入](compare_model.m) 14500 帧 SLX 对 MEX，14 项环路观测最大绝对差 8.273×10⁻¹²，runtime_frame 和 reference_commit 各 1.058×10⁻¹⁴，均小于 10⁻¹¹。 |
| 默认一致性 | [主机 SIL](sil.py) 与 [IRQ 入口](entry.c) 将前 10000 帧新旧 ERT 的 41+8 个输出和 6 个状态逐值比较，完全相同，含 7 拍饱和、30 拍超调清积分。CSV 重读误差最大 4.98×10⁻¹⁴。[两版固件对照](paired.py) 用同一主机夹具推进 5 个场景，另比状态、步骤、驱动回读和 PL 提交 iq，共 306910 帧 × 59 项逐字节一致。覆盖速度和位置 HALT、PAUSE 后快速再使能、位置重入、对齐中断及 READY。两模式快速再使能均为 7→3→1→3→7。 |
| 整定生效 | [逐拍 SIL](terms.csv) 的 e=5、初始 I=δ=0。T10 简写及 5 kg T3 的 P 分别为 0.065700 / 0.209550，ΔI 为 0.0017755 / 0.01887841，次拍 q 为 0.0674755 / 0.22842841。L 从 0.4 降至 0.1 当拍 I=0.1，放到 0.6 后仍从 0.1 积起。u=1.30 时 q=1.20，后一拍 I=0.1015+0.00075−0.04=0.06225。位置误差 0.12、死区 0.02，Kp 5→4 得 0.50→0.40 mm/s。编码器无效时环路观测冻结，参考 q、PWM 许可和有效位均为 0，恢复后 10 个基础帧清 F。 |
| 主机双核和静止编码器 | [手动 IRQ](irq.csv) 中请求 26、27 各在 tick 246015000、246215000 装载，尚未闭环。使能后补偿 0.10→0.05→关，重开不重打。拒绝越界和重复待采用写入。普通回零 q=0.11920，反向 37 ms 过零，HALT 余 0.05395，PAUSE 清零，STOP 后 iq 无效。静止反馈 Δx=0，仅验给定链。另一个初值不同的 SIL 换向为 26 ms。 |
| 闭环响应 | [生成 C 的 432 组结果](ert_response.csv)在导出精度下与[独立计算](response.csv)全部数值一致。理论组取 [Qt 实际回读](online.json)重新输入 ERT。对照 [B、D 交接波形](ert_wave.csv)与[第二阶段分析](design.md)。只在简化对象内成立。 |
| Qt、通信及记录 | [速度调参](gain.png) · [同拍分解](terms.png) · [独立位置参数](position_gain.png)。真实 Qt 控件和 localhost 双核源码回环，11 组逐一键入/粘贴，覆盖 0.009876/0.024321、T10 简写和 3 种质量 × 3 种 h。拖选、步进、连续写入、默认恢复、拒绝、运行状态不变、历史读回及导出通过。例 [PC #856](online.json) → R5 请求 29 → 版本 11，采用 tick 749715000，随后 r=10，P=0.4191，I=0.4，q=0.8191，P0/FOC 130969 匹配。另两批 6 和 19 项测试通过，有回退交集。覆盖丢受理回执后重连读回且无重发、STOP、超时、旧 ABI 和 CH5。 |

通信按原 80 ms 心跳和约 10 Hz 趋势运行。Qt 全程记录 279 行，303 次心跳，间隔 P95 85.33 ms、最大 248.81 ms，报文最大 5835 字节。速度稳态 4 s 内 49 次心跳，最大间隔 82.183 ms，40 个 sample、3 个诊断。全流程最大间隔需现场复核。21 个峰值槽及全宽标量估算 sample 为 9719 字节，小于 12288 发送区。lwIP 8192 发送缓冲、MSS 1460 沿用分段发送、重试与 STOP 优先。主机使能态整夹具平均 0.624 μs/帧，不能推断 ARM 最坏 ISR 耗时。

保留原 256 点、10 kHz 窗。较长过程复用每速度拍计数、峰值、最近补偿起止 tick 和低频趋势，没有增设高频轮询。窗口间多次事件只能从计数识别，无法从 PC 趋势还原每个 1 ms 拍。硬件 ISR 时长、实际通信稳定性、总运动质量、摩擦、换相和实际运动均待现场核对。人工桌面操作和现场验收 NOT_RUN。

## 离线复核入口

- 本次生成目录为 t11 下 `.runtime/pr120/run2`。复核用新目录 W。按实机入口加载模型并通过 MATLAB MCP 执行 `axu5ev_experiment_generate_control(fullfile(W,'ert_work'),fullfile(W,'r5'))`，将本目录加入路径再运行 `compare_model(W)`。[根输入 Dataset](https://www.mathworks.com/help/simulink/ug/load-data-to-root-level-input-ports-1.html) 含两路函数调用时刻和 ZOH 数据。
- 从仓库根运行本目录 `study.py`（Python + NumPy）、`sil.py W --cc gcc` 和 `paired.py 新目录 d6绝对路径 --cc gcc`。SIL 读 W/replay.csv 并在 W 生成 terms.csv。研究脚本会更新本目录的结果表。主机 GCC 禁止 fast-math 和浮点融合。配套构建使用 `scripts/e4_params.py` 的 import-ert、restage 和 `verification/experiment/e4/firmware.ps1`，仅在新目录操作，原包作为冻结来源。
- Studio venv 使用 `PYTHONPATH=tests;.`、`QT_QPA_PLATFORM=offscreen`、`E4_PACKAGE` 指向 package23，`E4_TEST_PENDING` 指向原 P3 的只读输入。入口为 `python -m unittest test_e42_flow.Flow.test_servo test_e4_loops test_e4_handshake.Handshake.test_tuning_lost_receipt test_e4_handshake.Handshake.test_app22_rollback`。回环仅用本机模拟端点。失败调试记录保留于本机 `.runtime/pr120`，通过批次见[摘录](validation.txt)。
