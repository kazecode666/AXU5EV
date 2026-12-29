# PR #116 · 模型与轨迹定向验证

**d6/app17 离线通过。** [实机模型](../../../../simulation/experiment/AXU5EV_Motor_Control_System.slx) 为 1.176，[e4_02 封存](../../../../generated/experiment/e4_02/generation.json) 保留 7 项生成输入与 15 份原始 C 和头文件的 SHA-256。[d5/app16](../review115/README.md) 继续使用 1.175 和 e4_01，整套回退。板卡执行、负载运动、物理制动和失能滑行均为 `NOT_RUN`。

## 速度与位置接口

`CommandFrame[20]`、`runtime_frame[41]` 及旧字段下标保持不变。R5F 每个有效 100 µs 控制拍送入独立的 `double motion_limits[5]`，依次为运行上限、位置环输出上限、轨迹峰速（均为 mm/s）、轨迹加速度上限（mm/s²）、轨迹加加速度上限（mm/s³）。R5F 校验 `1 ≤ v_traj ≤ v_pos ≤ v_limit ≤ 30`、`1 ≤ A ≤ 200`、`1 ≤ J ≤ 1000`。运行上限启动值 20，旧 MEX 零向量输入仍走 20/20/20、200、1000 默认值。实测超速由 R5F 独立判定，含对齐，门槛为速度有效且绝对值 ≥ 100 mm/s。QEP 按 1 µm/count、51 帧间的 50 个间隔测量，5 ms 窗口对应 0.2 mm/s 分辨率。

- `Host_Core` 在接受新 MOVE 的控制拍锁存 V/A/J 与起点、目标和起时。拒绝、预览变更、到位后下调上限均不会重算已采用的轨迹。新输出 `v_plan_mm_s` 取自同一条解析曲线，运动段首尾为零。R5F 按实际采用拍对时。
- 规划位置读 `runtime_frame[12]`，位置环速度输出读 `DW.obs_v_ref_pos`，最终安全速度参考读 `runtime_frame[2]`，实测速率读 `speed_mm_s` 并检查 `speed_valid`。位置 P 保持 5，误差死区 0.02 mm。位置环按 10 ms 更新，在原输出端加动态对称限幅。速度目标在原有斜坡前限幅，最终上界为 ±30 mm/s，斜坡仍为每拍 0.01 mm/s。下调运行上限时由 R5F 同步收窄已采用的速度目标，后续调高上限不恢复旧目标。
- 对位移绝对值 D > 0，令 C = 10/√3。可达峰速 `V = min(v_traj, D/0.2, √(D·A/1.875), (D²·J/C)^(1/3))`。单侧斜坡 `Ta = max(0.2, 1.875·V/A, √(C·V/J))`，匀速段 `Tc = max(0, D/V − Ta)`，单程规划时间为 `2·Ta + Tc`。升速段归一化时间 s 上的速度比为 `10s³ − 15s⁴ + 6s⁵`，降速段按时间镜像，位置为速度积分，方向由有符号位移决定。D 为零时保持原点位。轨迹结束后误差绝对值 ≤ 0.02 mm 连续满足 5 个位置拍才到位。规划时间不含实际等待或停留。

## 直接运行生成 C

[主机夹具](../../../../tests/e4_motion_model.c) 调用公开入口 `PL_Frame_IRQ`，模拟 50 MHz 时戳及反馈序号。按最终速度参考积分，再将位移量化为 1 µm 编码器计数送回模型。该注入假设机械速度理想跟随，未建模负载、电气动态和机械惯性。[对照用例](../../../../tests/test_e4_motion_model.py) 以实际采用拍为零点逐拍调用 [Studio 预览](../../../../scripts/motor_control_studio/trajectory.py)，检查规划位置、速度、完成标志、连续到位、输出斜坡及参数锁存。共 91,700 个位置任务样点。

|起点 → 目标 mm|V / A / J|规划时间 s|夹具到位 s|规划 / 位置环 / 最终参考峰值绝对值 mm/s|最大位置差 mm|最大规划速度差 mm/s|
|---|---|---:|---:|---|---:|---:|
|0 → 40|26 / 200 / 1000|1.925903|3.5699|26 / 25.973348 / 25.973348|1.42e−14|8.53e−14|
|40 → −10|25 / 125 / 800|2.424761|4.0399|25 / 24.999934 / 24.999934|2.13e−14|6.75e−14|
|−10 → −9.6，无匀速段|9 / 20 / 200|0.452050|1.5599|1.769716 / 1.005265 / 1.005265|1.78e−15|1.40e−14|

**另测限幅。** 固定反馈为零，双向长段获规划峰速 ±21、位置环饱和 ±22.5、最终参考 ±22.5 mm/s。速度模式正负方向分别验证 20 → 30 → 10 mm/s，降低时逐拍检查速度参考差值。保持原 PI、电流限制、五态对齐及 QEP 符号。

## 工程上限与待核实余量

- 软界 ±110 mm、硬界 ±120 mm，单端相距 10 mm。此次将理想参考减速所占距离限制为不到间距一半。按 `v²/(2·100)`，20 mm/s 占 2 mm，30 mm/s 占 4.5 mm，50 mm/s 需 12.5 mm。取整后工程上限选 30 mm/s，与 100 mm/s 独立门槛相差 70 mm/s，满足至少 10 mm/s 配置间隔。30 mm/s 按 30 mm 电周期对应约 6.28 rad/s，低于模型 100 rad/s 输入包络。设备负载允许值尚待实机核实。
- 生成代码双向 ±30 → 0 各用 3,000 拍，0.3000 s，逐拍用新参考值积分得到 ±4.498500 mm。在 30 mm/s 匀速假设下，5 ms 速度窗口对应 0.15 mm，一拍另计 0.003 mm。扣除理论减速和这两个量级后约余 5.35 mm。1 s 正常退出预算减去 0.30 s 参考斜坡后约余 0.70 s，仍需覆盖实际减速滞后、卸流、判稳和撤使能。窗口长度不能界定总响应时延。另见[控制器联测用例](../../../../tests/test_e4_mode_pair.py) `--motion-only`。QEP 静止、RL 负载注入下，−30 mm/s 给定退出至 READY 为 3,203 拍（320.3 ms）。
- 保留原软界对向外参考的限制和硬界故障。位置轨迹有自身减速段，速度模式不能把触及软界当作计划停车点。上调前需在较低给定下分别复核两端行程、检测及跟踪滞后、带载减速、失能滑行与完整退出耗时，预留足够距离提前降速。余量不足时保持原限速或进一步降低，重新核定提前减速位置。**以上积分不代表实测制动能力，软件门槛也不能保证实际运动峰值。**

## 来源和复核路径

MATLAB R2026b 经 MCP 在 t11 上执行 `axu5ev_experiment('check',新目录)`，967 个块，0 个模型引用，0 个项目库链接，0 个外部逐拍函数，`CHECK_PASS`。Simulink 提示 `runtime_y` 采用默认初值 0，与 `id_init_ref` 的零初值一致。用现有 `axu5ev_experiment_generate_control(ert_work,r5,struct('run_validation',false))` 生成 Cortex-R 小端 ERT，BuildInfo 的 5 个编译源通过 MinGW64 主机 MEX 编译。BuildInfo 读取沿用生成时目录。旧全套数值回归未运行，本轮直接检验上述交付源。生成记录位于 `D:/Project/AXU5EV/.runtime/e4_02_116/g1/ert_work/control_generation.json`，与 `ert_work` 同级的 `r5` 由 `scripts/e4_params.py import-ert` 从新生成目录一次性导入新版本，已有版本禁止覆盖。

`motor_config(folder,init_params(),'e4')` 与 Python 的 81 项参数值全部一致。复用封存 T06 的 29 份 FOC SV，校验原始输入和输出，再配本版 ERT 与策略。PL 摘要为 `968149401`，参数指纹为 `335e9baccf575b019aea2f15d20bf0d7362fb9cfda6187af291d9625fb83ed2e`。参数用例覆盖 30 个拒绝情形，包括旧 ERT、混配头文件、旧超速值、间隔不足、减速预算、V/A/J 越界。未改回退配套和 CH5 标定。

以下在 t11 根目录选空白输出路径复核。现有记录在 `.runtime/pr116/postcheck2/model_check.json`、`.runtime/pr116/params_final.log` 和 `.runtime/pr116/model3/motion.csv`。

```powershell
$cc = 'C:/ProgramData/MATLAB/SupportPackages/R2026b/3P.instrset/mingw_w64.instrset/bin/gcc.exe'
python -B tests/test_e4_parameters.py --frozen D:/Project/AXU5EV/.runtime/t06_96/run3/formal --output .runtime/pr116/recheck_params
python -B tests/test_e4_motion_model.py --cc $cc --output .runtime/pr116/recheck_motion
```
