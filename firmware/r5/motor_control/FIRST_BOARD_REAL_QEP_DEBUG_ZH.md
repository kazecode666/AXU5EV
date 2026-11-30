# B6-4 · REAL IO QEP ILA 调试

`REAL_IO_QEP_DEBUG_R01` 采用 REAL/no-power 和 AX-05A dq 观测，复用 R03 的 R5 生成 C。R03 的 ILA 观察定相和 PWM 采用。QEP 候选在编码器接收器的 PL 时钟域配置一个四探针 ILA。8192 个连续采点约为 163.84 µs。

本机通过布线后 STA、CDC、DRC、LTX 和成套启动检查，候选位于 `D:/Project/AXU5EV/.runtime/qep/REAL_IO_QEP_DEBUG_R01`。实板捕获与功率运动均为 **NOT_RUN**。[验证索引](../../../verification/experiment/ax04b/real_qep_b6_4.json)

## 离线构建

在干净的 #70 检出根目录打开独立 PowerShell。使用 Vivado/Vitis 2026.1，`$vendor` 指向 R03 构建用的 PS BD，保留同目录的 IP 子目录。重建时另选一个短的父目录，保留目录名 `REAL_IO_QEP_DEBUG_R01`。原工作树路径较长时，Vitis 的 BSP 编译可能触发 Windows 路径限制。

```powershell
$candidate = 'D:/Project/AXU5EV/.runtime/qep/REAL_IO_QEP_DEBUG_R01'
$vendor = 'D:/Project/AXU5EV/.runtime/ax03b2/vendor_ps/design_1.bd'
if (Test-Path -LiteralPath $candidate) { throw '候选目录已存在' }
New-Item -ItemType Directory -Path $candidate
$env:MC_AX04B='REAL'
$env:MC_AX05A='1'
$env:MC_QEP_DEBUG='1'
$env:MC_AUTO='1'
$env:MC_PWM='1'
$env:MC_ENCODER='1'
$env:AX03B3_TEST='0'
& 'E:/AMDDesignTools/2026.1/Vivado/bin/vivado.bat' -mode batch -source hardware/axu5ev/motor_control/build.tcl -log "$candidate/vivado.log" -journal "$candidate/vivado.jou" -tclargs "$candidate/hardware" all $vendor
if ($LASTEXITCODE -ne 0) { throw 'Vivado 构建失败' }
python verification/experiment/ax04b/qep_ila_audit.py "$candidate/hardware"
if ($LASTEXITCODE -ne 0) { throw '布线后检查未通过' }
$env:MOTOR_CONTROL_CONFIG='firmware/r5/motor_control/build_config.gem3.real.qep_debug.r01.json'
$env:MOTOR_CONTROL_QEP_CANDIDATE=$candidate
& 'E:/AMDDesignTools/2026.1/Vitis/bin/vitis.bat' -s scripts/motor_control_build.py
if ($LASTEXITCODE -ne 0) { throw 'Vitis 构建失败' }
python scripts/motor_control_build.py --check-startup
```

Vitis 构建前核对 `AX04B_BUILD_PASS REAL`、setup/hold/pulse width 和路由结果。核对三路观测同步器与三路控制同步器各自存在、异步输入例外止于第一级，并检查 CDC、DRC 和资源报告。对照 `hardware/project/ax02a_ps.runs/impl_1/runme.log` 的 ILA UUID 与 LTX。Vitis 检查核对 XSA 内嵌 bit、HWH 和 LTX 探针、匹配 ELF、FSBL、BSP 和启动项。保存 `vitis/startup_validation.json`。

## 现场隔离和反馈请求

- 由用户在现场单独执行。保持直流母线、功率级与电机动力线断开，运动限于安全行程内的手动小幅移动。驱动器与接口按其要求使用 24 V 辅助供电，AXU5EVB-E 仍按板卡资料单独使用 12 V。
- J2 侧物理断开全部 PWM 和 U2 控制输出。仅连接已验证的 A/B/Z、所需故障反馈及公共地，使用接口板电平转换。FPGA 输入为 LVCMOS33。按既有静态 VIO 工程逐路确认电平与接线，尤其是尚缺独立证据的 QEPB、QEPZ、ERRI、ERRU。确认排线已按反馈专用方式接线。
- 共用 `CTRL_EN` 会同时开启 U2 与 U3。候选沿用 CALIBRATE 入口，启用前须满足 R03 的真实零流、完整 J15 传感链、独立电流参考和两路实测带符号 Q24 增益。前提未齐时保持请求为 0，独立 VIO 可按现场授权继续，经 U3 的捕获延后。该候选采用同一固件入口。
- 参照 [R03 A/B/C 前提](FIRST_BOARD_REAL_R03_ZH.md) 核查启动、校准和隔离。CALIBRATE 成功后核对 `rt_ctrl_enable=1`、`words[78]` bit 11=1、bit 7–9=0、bit 10=1，并确认 IDLE 和未 ARM。

## 启动和采样

1. 打开候选的 `vitis`，启动 `Motor_Control_GEM3_REAL_IO_QEP_Debug_R01`。核对配套 FSBL、ELF 下载回执，等待 R5_0 停在入口。`programDevice=false`。在同一 XSDB 会话执行下列命令，将路径替换为本候选绝对路径。可保存为 Tcl 后续用 `source` 复用。

   ```tcl
   targets -set -filter {name =~ "PL"}
   fpga -file "候选绝对路径/hardware/ax04b_real.bit"
   targets -set -filter {name =~ "Cortex-A53 #0"}
   source "候选绝对路径/vitis/ax04b_platform/hw/sdt/psu_init.tcl"
   psu_ps_pl_isolation_removal
   psu_ps_pl_reset_config
   targets -set -filter {name =~ "Cortex-R5 #0"}
   ```

   核对 PL 下载、隔离解除、复位配置和当前目标回执，再手动 Resume R5。Studio 的默认 REAL 准备入口用 R03，本次启动使用上述独立路径。

2. Hardware Manager 连接已启动的器件，关联本候选 `hardware/ax04b_real.ltx` 后 Refresh。应显示一个 `realtime_ila` 和四组探针。R03 与此候选的核 UUID 相同，需按本候选的 bit/LTX 配套关系以及下表的探针信号和位宽区分。保存候选路径、探针 UUID、连接条件和采点设置。

3. 先立即触发保存静止图。手动移动用 Basic Trigger，分别选择 `probe0[1]` 或 `[2]` 任一边沿，其余位不比较。8192 深度、触发点 2048，触发后约 123 µs，覆盖下一名义 100 µs 的 P0 和配对。正、反转和实物 Z 标记分别采集，Z 用 `probe0[13]` 高电平触发。需要跨多个稀疏边沿时可另存一次 Basic Capture，以 `probe0[16]` P0 为采样限定。限定后的相邻行按 P0 节奏解释。滤波资格判定使用连续采点。

4. 保存原生 ILA 数据和 CSV，附同次运行的诊断 JSON、业务样本或 Studio 趋势 CSV，以及正反手动位移和实际 Z 地标。数字捕获无需示波器。接口电平、`CTRL_EN` 和 `/OE` 仍需独立回读。

5. 结束显式 STOP，保存回执，核对 `rt_ctrl_enable=0`、`words[78]` bit 11=0、bit 7–9=0、bit 10=1、未 ARM。核对 J16.18 实际回低、U2/U3 共用的低有效 `/OE` 恢复为高，且 J2 控制输出持续物理断开。处理接线前先断电。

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

用诊断 `words[16:20]` 核对帧计数、Z 锁存和非法计数。R5 在线 `groups & 1` 内的 `position_valid/speed_valid` 可用于筛选业务样本，按 **0.001 mm/count** 与 **5 ms** 差分核对速度，等待速度历史填满。角度按 **30000 count/电周期**，分开检查 `encoder_angle_valid` 和 FOC 控制角有效性。经过实物 Z 标记时检查锁存 count/tick 及实时 QEP count 连续性。在线数据与 ILA 的对应需核对配对帧及采样 ID/tick。内部 0 或算法有效位无法单独确认机械零位和物理链路。
