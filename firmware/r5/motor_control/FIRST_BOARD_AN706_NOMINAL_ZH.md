# AN706 R02_NOMINAL 无功率三相零偏实机操作

本指南供 Issue #85 完成 Review 后，经用户授权执行 F1～F5。R02_NOMINAL 使用独立 R5_0 ELF，沿用 R01 的 bit、LTX、XSA、A53 FSBL 和 PS 初始化。

## 配套校验与启动

从 Issue #85 checkout 根目录执行。校验只读本机产物，并生成手动启动用 Tcl 和 JSON。

~~~powershell
$base = 'D:/Project/AXU5EV/.runtime/an706_control'
$r02 = "$base/R02_NOMINAL"
$prep = "$r02/startup_$(Get-Date -Format yyyyMMdd_HHmmss)"
python scripts/check_an706_nominal.py --control $r02 --output $prep
if ($LASTEXITCODE -ne 0) { throw 'R02_NOMINAL 配套校验失败' }
~~~

确认 `AN706_NOMINAL_BUNDLE_CHECK_PASS`，保存 `nominal_startup.json`。在完成 F1 的物理条件核对后，Vitis 打开 `$r02/vitis`，选择 **Motor_Control_GEM3_AN706_NoPower_R02_NOMINAL**。ELF 和 map 在 `vitis/ax04b_realtime/build/`，启动配置在 `vitis/ax04b_realtime/_ide/launch.json`，PL 文件在 `hardware/ax04b_an706.{bit,ltx,xsa}`。FSBL 和 PS 初始化从同级 R01 平台取用。

按 [R01 的手动 B 段流程](FIRST_BOARD_AN706_ZH.md)等 A53 FSBL 完成、R5_0 下载并停在入口。连接同一目标后，在 XSDB 中 `source` 本次 `$prep/prepare_control.tcl` 的绝对路径并调用 `an706_load_control_pl`。核对加载的 bit、隔离解除、复位配置和 `Matched PL initialized`，然后从 Vitis 手动 Resume R5_0。若需 ILA，关联同目录 LTX。保存 Vitis 和 XSDB 回执。任何一步失败时保持暂停并保存回执。

使用隔离实验网，默认 PC `192.168.50.20/24`，GEM3 `192.168.50.10:5002`。从本 checkout 打开 Studio。

~~~powershell
.\scripts\start_motor_control_studio.ps1 -Python 'D:/Project/AXU5EV/.runtime/studio/venv/Scripts/python.exe'
~~~

需要 CLI JSON 时先断开 Studio 的单连接，再分别运行 `python scripts/motor_control_client.py version`、`status`、`sample`、`diagnostics`。

## F1 · 条件、身份及校准前记录

1. 断电核对修正后的 CH1–5 接线和模拟参考地。保持 J16 空置、直流母线与电机动力物理隔离。AN706 沿用并行 ±5 V，MBDL4 仅用稳定的 24 V 辅助供电。确认三相真实零流。[原操作说明 C 段](FIRST_BOARD_AN706_ZH.md)
2. 确认 Studio 显示「名义参数 · 无功率」，`version` 为应用 `0x41585206`、profile 3、PL `0x41584201`、ADC schema 2、`an706_nominal=true`、`qep_feedback=false`。核对以下无功率状态，保存身份、状态、样本和诊断。

   - `status` 回读 `armed=false`、`stop_pending=false`。诊断回读 `rt_ctrl_enable=0`、`pwm_use_permission=0`。诊断 JSON 的 `status` 整数应为 bit 1 置位（禁止锁存）、bit 2–4 清零（ARM、排队参考和活动参考均无效），`rt_quality` bit 1 清零（当槽无控制电流资格）。
   - 样本回读 `qep_buffer_requested=false`，初始 `active_enable=0`。原码需有 `raw_valid=true` 且无 ADC 错误，换算资格另看 `valid_mask` 和同帧版本。
   - schema 2 的 `words[39–40, 77–79]` 依次是 CH1–5 活动配置版本，`words[78]` 对应 CH4。实际输出引脚无回读，以上字段用于核对请求、禁止和控制资格。无功率条件以物理隔离和已加载的 R01 验收 bit 指纹为依据。[AN706 schema 2 合同](../../../coordination/reports/ax03c_an706_t4_r1.md#新增诊断合同)
3. 点「应用名义参数」，确认隔离和零流。Studio 预填历史 E3 三相偏置 10851.358、10846.756、10862.156 count。三相增益为 +0.00346790660511364 A/count（Q24 58182），正号为图示参考。CH4 可记录 Idc 原码，CH4、CH5 换算关闭。CH5 的名义 Q24 51200 只作参考。QEP 保持关闭。
4. 等待「名义参数已生效」，检查活动掩码 7、三相活动偏置和版本。需要保存原始提交回执时，可用以下 CLI 代替 Studio APPLY。示例用于新启动候选，已有配置时选与活动及结果各版本不同的新值。核对 `submitted=true`、`gain_source=nominal` 和提交版本，随后在比 `receipt_tick` 至少晚 10000 PL ticks 的快照核对掩码、活动偏置和版本。PL 没有增益系数读回。保存提交回执或 Studio 状态、活动快照、短趋势和诊断。

~~~powershell
python scripts/motor_control_client.py an706-config 1 7 711154598 58182 710853001 58182 711862256 58182 0 0 0 0 --nominal
python scripts/motor_control_client.py sample
~~~

## F2 · 三相 1024 点自动零偏

维持隔离和真实零流，点「三相零偏标定」并确认。等待「三相零偏标定完成 · 已核对活动结果」。核对 `cal_samples=1024`、`adc_quality` bit 17 为 1 且 bit 12 为 0，三个独立活动偏置的版本一起切换为新版本，`active_enable=7`。在后续合格快照确认三相 `sample_version=active_version`、`(valid_mask & 0x27) == 0x27` 且 CH4/5 换算位为 0。保存标定前后的诊断和样本。102.4 ms 为连续 10 kHz 有效样本的理论窗口，PC 趋势和约 500 Hz Trace 无法覆盖该窗口内全部原件。若失败或超时，保存现场结果，取消或 STOP 后核对活动偏置。

## F3 · 标定后采集与复核

保存约 60 s 趋势 CSV（可勾选平铺 ADC 原码）、一组 256 点固件 Trace NDJSON、诊断和前后样本。检查 Trace `count=256`。选同一活动版本稳定窗口运行逐帧核对。

~~~powershell
python verification/experiment/an706_board_feedback/20261208/followup/recompute.py --nominal-record F3_Trend.csv --nominal-record F3_Trace.ndjson
~~~

脚本按同帧原码和活动偏置算 `round_ties_to_even(((raw << 16) - bias_q16) * 58182 / 65536)`，核对各相 Q24 电流及三相之和，再输出无资格计数和统计。历史 E3 约 10–11 mA 的各相标准差为名义估算，仅供对照。真实精度和极性需独立实测。

## F4 · 再次校准

保持相同供电、隔离及零流。保存首轮三相偏置，再显式启动一次校准。保存第二轮完成、计数、活动版本、活动偏置和后续同帧结果。比较各相 Q16 偏置差、配置保持和三相新版本提交。

## F5 · 清除与停机

先「清除标定」，待确认 `active_enable=0`，再按 STOP。等待 `armed=false`、`stop_pending=false`，核对 `rt_ctrl_enable=0`、`pwm_use_permission=0`，并按 F1 检查诊断的禁止锁存、参考及控制资格。检查后续样本中 `qep_buffer_requested=false`、校准忙位清零、五路仍停用。保持物理隔离，保存完整诊断、状态和样本。诊断 JSON 可发在聊天里，由 ChatGPT 整理归档。

后续 QEP 获准后，优先退出 R02_NOMINAL，完成 STOP 和断电，保持 J15 的 AN706 接线，并切换至 AN706 R01 配套启动项。按 [AN706 R01 的 D 段](FIRST_BOARD_AN706_ZH.md#d-qep-反馈与结束)核对 J16 反馈的电平转换、参考地和 J16 输出侧物理隔离，再启用独立反馈。若需要单独定位 QEP，可按 [切换合同](FIRST_BOARD_AN706_ZH.md#切换候选)断电拔下 AN706，使用 [AN9238 REAL 平台上的独立 QEP Debug R02](FIRST_BOARD_REAL_QEP_DEBUG_ZH.md)及其配套硬件和固件。
