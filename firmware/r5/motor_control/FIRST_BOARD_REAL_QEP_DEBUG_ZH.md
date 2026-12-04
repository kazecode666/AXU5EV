# B6-4 · REAL IO QEP ILA 调试

当前使用 `REAL_IO_QEP_DEBUG_R02`。它沿用 R01 的无功率 REAL 位流、50 MHz 单核四探针 ILA、XSA、Vitis 平台、FSBL 和模型 1.173，只重建 R5 应用。已通过成套离线启动检查，实板捕获与功率运动为 `NOT_RUN`。[验证索引](../../../verification/experiment/ax04b/real_qep_b6_4.json)

## 本机检查

在 PR #72 的工作树根目录执行。配置默认选择原仓库的 `.runtime/qep/REAL_IO_QEP_DEBUG_R02`，从链接 worktree 执行时也使用同一目录。R01 平台保留原位，R02 只读引用它的 BSP、FSBL 和 PS 初始化文件。

```powershell
$env:MOTOR_CONTROL_CONFIG = 'firmware/r5/motor_control/build_config.gem3.real.qep_debug.r02.json'
python scripts/motor_control_build.py --check-startup
```

确认 `OFFLINE_STARTUP_CHECK_PASS`、`qep_feedback=true` 及启动项 `Motor_Control_GEM3_REAL_IO_QEP_Debug_R02`。在新目录重建 R5 时，可在短路径的另一父目录下创建新的 `REAL_IO_QEP_DEBUG_R02` 路径，并设 `MOTOR_CONTROL_QEP_CANDIDATE` 指向它。复用检查通过后执行同一配置下的 `vitis.bat -s scripts/motor_control_build.py`。构建程序逐文件验证或复制 R01 硬件套件，使用已导出的 R01 平台编译 R5。原候选、失败日志和布线报告保留。

## 现场隔离和反馈请求

- 由用户在现场单独执行。保持直流母线、功率级与电机动力线断开，运动限于安全行程内的手动小幅移动。驱动器与接口按其要求使用 24 V 辅助供电，AXU5EVB-E 仍按板卡资料单独使用 12 V。
- J2 侧物理断开全部 PWM 和 U2 控制输出。仅连接已验证的 A/B/Z、所需故障反馈及公共地，使用接口板电平转换。FPGA 输入为 LVCMOS33。按既有静态 VIO 工程逐路确认电平与接线，尤其是尚缺独立证据的 QEPB、QEPZ、ERRI、ERRU。确认排线已按反馈专用方式接线。
- `CTRL_EN` 同时开启 U2 控制输出及 U3 反馈输入。J2 物理隔离是启用前提。仅连接已逐路确认的反馈和公共地。R02 独立入口不改 ADC 零偏、增益或标定编号。可以保持 J15 空置，未标定时电流显示无效。R03 生产 CALIBRATE 流程仍按 [R03 A/B/C 前提](FIRST_BOARD_REAL_R03_ZH.md) 执行。
- R02 只提供诊断和显式共享缓冲请求，保留 STOP，拒绝 CALIBRATE、CLEAR、ARM、START、给定、对齐和驱动复位。六路外部 PWM、PWM_EN、RELCON、ENCON 仍由同一位流硬禁止，F_Reset_n 应为高。断开 TCP 连接后仍需执行 STOP 或按现场流程复位，确认实际 /OE 已恢复为高。

## 启动和采样

1. 打开候选的 `vitis`，启动 `Motor_Control_GEM3_REAL_IO_QEP_Debug_R02`。核对配套 FSBL、ELF 下载回执，等待 R5_0 停在入口。`programDevice=false`。在同一 XSDB 会话执行下列命令，将路径替换为本候选绝对路径。可保存为 Tcl 后续用 `source` 复用。

   ```tcl
   targets -set -filter {name =~ "PL"}
   fpga -file "候选绝对路径/hardware/ax04b_real.bit"
   targets -set -filter {name =~ "Cortex-A53 #0"}
   source "R01 绝对路径/vitis/ax04b_platform/hw/sdt/psu_init.tcl"
   psu_ps_pl_isolation_removal
   psu_ps_pl_reset_config
   targets -set -filter {name =~ "Cortex-R5 #0"}
   ```

   核对 PL 下载、隔离解除、复位配置和当前目标回执，再手动 Resume R5。Studio 的默认 REAL 准备入口用 R03，本次启动使用上述独立路径。用独占 GEM3 连接读取 `version`、`status`、`diagnostics`。确认 `qep_feedback=true`，IDLE、未 ARM、`rt_ctrl_enable=0`，并核对 `words[78]` bit 11 为 0、bit 7–9 为 0、bit 10 为 1。本次使用隔离实验网。

   现场逐项确认 J2 物理隔离和电平后，人工执行：

   ```powershell
   python scripts/motor_control_client.py qep-feedback enable
   python scripts/motor_control_client.py diagnostics
   ```

   第一条只回读请求。下一组诊断应显示 `rt_ctrl_enable=1` 且 `words[78]` bit 11 为 1，bit 7–9 保持 0，bit 10 保持 1。再核对 J16.18 实际为高、共享低有效 `/OE` 为低。任一项不符就执行 STOP 并检查接线和回读。CLI 命令结束后可用 Studio 连接读位置和速度。

2. Hardware Manager 连接已启动的器件，关联本候选 `hardware/ax04b_real.ltx` 后 Refresh。应显示一个 `realtime_ila` 和四组探针。R03 与此候选的核 UUID 相同，需按本候选的 bit/LTX 配套关系以及下表的探针信号和位宽区分。保存候选路径、探针 UUID、连接条件和采点设置。

3. 先立即触发保存静止图。手动移动用 Basic Trigger，分别选择 `probe0[1]` 或 `[2]` 任一边沿，其余位不比较。8192 深度、触发点 2048，触发后约 123 µs，覆盖下一名义 100 µs 的 P0 和配对。正、反转和实物 Z 标记分别采集，Z 用 `probe0[13]` 高电平触发。需要跨多个稀疏边沿时可另存一次 Basic Capture，以 `probe0[16]` P0 为采样限定。限定后的相邻行按 P0 节奏解释，该行的配对计数仍可能属于上一个选帧。滤波资格及选帧到配对的相对时序判定使用连续采点。

4. 保存原生 ILA 数据和 CSV，附同次运行的诊断 JSON、业务样本或 Studio 趋势 CSV，以及正反手动位移和实际 Z 地标。数字捕获无需示波器。接口电平、`CTRL_EN` 和 `/OE` 仍需独立回读。

5. 结束显式 STOP。可在 Studio 点 STOP，或断开 Studio 后用 `python scripts/motor_control_client.py command STOP`。保存回执，核对 `rt_ctrl_enable=0`、`words[78]` bit 11=0、bit 7–9=0、bit 10=1、未 ARM。核对 J16.18 实际回低、U2/U3 共用的低有效 `/OE` 恢复为高，且 J2 控制输出持续物理断开。处理接线前先断电。

## 探针与判读

| 探针 | 位 | 观测量 |
| --- | --- | --- |
| 0 · `qep_debug_state_o` | 2:0 | A/B/Z 原始输入的独立两级采样副本。边沿用于数字观测，不能测精确输入时刻或模拟电平。 |
| 0 | 5:3 | 控制接收器 `sync2` 的 A/B/Z。 |
| 0 | 7:6、9:8、10 | `ab_candidate`、`ab_filtered`、`ab_accept`。 |
| 0 | 11、12、13 | `z_accept`、`z_filtered`、Z 上升锁存事件。 |
| 0 | 14、15 | `ab_ready`、已锁存过 Z。 |
| 0 | 16、17、18 | P0 选帧、`pair_strobe`、早期帧发布。 |
| 0 | 19、20 | PL 实际 `CTRL_EN` 输出逻辑、`reset_n`。 |
| 0 | 21、22、23 | 第二级同步的 ERRI_n、ERRU_n、软件缓冲使能请求。 |
| 1 · `qep_debug_count_o` | 31:0 | 实时 QEP count，二补码，模 2³²。 |
| 2 · `qep_debug_illegal_o` | 31:0 | 非法双位跳变累计。 |
| 3 · `qep_debug_frame_o` | 31:0、63:32、127:64 | 配对帧 `frame_count`、实时 Z 锁存 count、实时 Z 锁存 tick。 |

依次对照 **独立输入采样 → sync2 → candidate/filtered → q_count → P0 → pair/frame_count**。在使能与复位符合预期时，若输入采样仍不动，先检查编码器端、DB15/排线、转换和 U3 输入路径。若输入变化而 `sync2` 不变，检查同步路径。若 `sync2` 变化而未接受，检查相序、短脉冲与非法变化。实时计数正常但帧计数异常时，再比较 P0、pair 和早期帧发布。

用诊断 `words[16:20]` 核对帧计数、Z 锁存和非法计数。R5 在线 `groups & 1` 内的 `position_valid/speed_valid` 可用于筛选业务样本，按 **0.001 mm/count** 与 **5 ms** 差分核对速度，等待速度历史填满。角度按 **30000 count/电周期**，分开检查 `encoder_angle_valid` 和 FOC 控制角有效性。经过实物 Z 标记时检查锁存 count/tick 及实时 QEP count 连续性。在静止端点等位置读数稳定后，对照 ILA 的配对计数和诊断字 16，再用诊断字 3–5 的 ID/tick 与在线样本做同帧核对。连续 ILA 数据可通过 P0、配对及发布脉冲判定同一捕获窗内的相对时序。此版探针无每帧 ID/tick。Z tick 只对应最近 Z 锁存事件。因此 ILA 到 GEM3 的动态严格同帧关联为 `PARTIAL`，静止端点对应不作为动态同帧证明。数字零读数和有效位也无法单独确认机械零位或物理链路。
