# PR #110 · E4-3A 启动反馈与双核复核

[kazecode666/AXU5EV #110](https://github.com/kazecode666/AXU5EV/pull/110) · `fix/e4-3a-ctrl-en-startup` · [现场原始记录核对](../e4_3a_field.md) · [app7 清单](manifest.json) · [操作卡](../E4_2_ZH.md) · [Studio](../../../../docs/MOTOR_CONTROL_STUDIO_ZH.md)

**结论限于离线。** app6 曾把首次有效双高判为启动异常。app7 允许从码 8 开始本轮连续计数，保留人工核灯与后续资格检查。未改电机模型、FOC、CH5 算法、PL、协议或保护阈值。

| 来源 | 复核结果 |
|---|---|
| 旧版 `a02c515` | 原 [C 用例](../../../../tests/e4_control.c)的 reset-high、reset-recover 分别在采样 1500、56500 锁存原因 23、原始码 8，复位写入均为 0。旧 Qt 断言也要求阻断。双核 C 回环复现 23/8。以上均为模拟，现场采样号见[记录 A](../e4_3a_field.md)。 |
| [R5F 源提交](https://github.com/kazecode666/AXU5EV/commit/23afd5a4bbc974aa8cb3f8271561081dd34625d8) | `23afd5a4bbc974aa8cb3f8271561081dd34625d8`。修改[准备态检查](../../../../firmware/r5/motor_control/ax04b/e4_control.h)，同步验证直接双高和原手动路径。首次高无需 RESET_ACCEPTED 或 REOPEN。复位已发出时保留 PL 翻转、超时、拒绝及故障处理。 |
| [Studio 与回归](https://github.com/kazecode666/AXU5EV/commit/99d7a0cc3336d88fffdd9a563592ec6492fa5e80) | `99d7a0cc3336d88fffdd9a563592ec6492fa5e80`。状态与独立采样一致才允许核灯。若 P300 已开始双高计数而 P2504 仍是上一槽，先撤销旧确认，保留原编号并等待同步。实际复位时不把脉冲内的原始电平当成恢复证明。 |

## 离线结果

| 覆盖 | 断言与观察 |
|---|---|
| 首次 8、未发请求的 13 → 8 | 第 99 帧拒绝核灯，第 100 帧可人工确认。旧编号和迟到点击无效。复位写入 0，无伪造的 PL 应答、REOPEN、自动配置或功率请求。 |
| 稳定 13 | 单次人工请求绑定本次低电平和非零编号。PL 接受后等待新双高，再核灯。14/15、已取得的反馈丢失、双高开始后再低、拒绝和超时均阻断，STOP 可打断脉冲。 |
| 速度与保护 | 仅反馈阶段 ±149 count / 5 ms 对应 ±29.8 mm/s，保持 FEEDBACK。±150 count 时在模拟采样 52000 锁存原因 14，实测分别为 +30000 和 −30000 µm/s，限值 30000 µm/s。反馈准备、预充、READY、RUN、相电流 25165824 Q24（1.5 A）、行程和 STOP 各按原阶段条件复核。 |
| [Qt + 双核 C 回环](../../../../tests/test_e42_flow.py) | localhost、模拟 PL。首次 8 → 人工核灯 → 掩码 7 → 三相 1024 点 → CH5 入口可用 → STOP 核对通过。同连接 REOPEN 再核灯与校准，之后模拟 −30 mm/s 停机，清锁存只回 STOP。重新开反馈按首次 8，旧 1024 无效。直接双高组总复位 0，人工组 1，均无功率请求。 |
| 记录 | [JSON 与 CSV](../../../../scripts/motor_control_studio/e42_recording.py)区分 direct_high、healthy_after_reset、reopen_high。reset_window_closed 记录人工请求前低电平的消失。仅本轮接受的复位回执和 PL 标志可产生 pl_reset_ack。原始反馈、首因、STOP 新回读、导出与重开均核对。 |

[直接双高的实际 Qt 界面](direct-high.png)来自离线用例，模拟灯态由测试代为确认。现场不得套用图中读数。

## 实际命令

在 t11 工作树运行，C 使用已有 `.runtime/e4/r13/profiles/formal`。重跑 C 时需换未占用的输出目录。[结果摘录](offline.txt)为 40 项 C 场景、72 项 Python/Qt 测试全部通过，后者含 7 项双核回环。首次合跑时切换测试组耗时异常，中止了旧进程。测试夹具改为释放已关闭的窗口并按组设置样式，最终一次合跑 72 项正常退出，用时 776.041 s。

```powershell
$py = 'D:/Project/AXU5EV/.runtime/studio/venv/Scripts/python.exe'
$cc = 'C:/ProgramData/MATLAB/SupportPackages/R2026b/3P.instrset/mingw_w64.instrset/bin/gcc.exe'
$env:PYTHONUTF8 = '1'
$env:QT_QPA_PLATFORM = 'offscreen'
$env:PYTHONPATH = 'tests;.'
& $py tests/test_e4_control.py --cc $cc --output .runtime/e4/review110/pass110 --cases reset-high reset-recover reset-erru reset-both reset-stall reset-timeout reset-denied reset-loss reset-stop reset-return reset-bounce reset-high-return reset-high-loss feedback-speed+ feedback-speed- speed+ speed- speed-run speed-ready travel current r5-current stop ready-end precharge cycle no-bus lost fault invalid stage retry-cal deny-cal reject-config cal-sum cal-mask cancel-align cancel-start rebound-pwm rebound-relay
& $py -m unittest -v test_e4_studio test_ch5_session test_e42_recording test_e42_stop test_e42_flow.Flow.test_stop_before_lamp test_e42_flow.Flow.test_board_only_restart test_e42_flow.Flow.test_trend_only_restart test_e42_flow.Flow.test_end_with_c test_e42_flow.Flow.test_independent_bus test_e42_flow.Flow.test_direct_high test_e42_flow.Flow.test_two_recordings
```

以下构建在提交固件源后执行。app7 当时未占用。脚本在已存在的目录上会退出，重建须改用新的 Run 名，复核原包只需最后一行。

```powershell
$d = 'D:/Project/AXU5EV/.runtime/e4/d3'
& ./verification/experiment/e4/firmware.ps1 -Base 'D:/Project/AXU5EV' -Candidate $d -Run app7 -Vitis 'E:/AMDDesignTools/2026.1/Vitis/bin/vitis.bat'
& $py scripts/check_a53_ro.py --e4 $d app7
```

## 双核与回退

- **配套**　Vitis 2026.1，d3 的 BIT、XSA、LTX、平台、FSBL 与参数复用。[检查脚本](../../../../scripts/e4_pair.py)核对了 R5F 8 个及 A53 4 个编译单元、导入源码和两个 ELF 中的提交及指纹。在独立目录仅交叉放置 app6、app7 的两份 compile_commands.json，双向混配均被 `source_commit()` 拒绝，返回 `Mixed E4 commits`。R5F 入口 `0x3c`，A53 入口 `0x10000000`。两核均为 `23afd5a4bbc974aa8cb3f8271561081dd34625d8`。参数指纹 `ddd786ce171a753161b5d51ccb0e9cdba322f7b889eef52635c44da94a581ede`。核对清单 26/26 项，清单 SHA-256 为 `75bf09d0a368d917c8a0170314c83170ae783d13ce12c4d9f3c1696f63c86af3`。清单内时序来自 d3 旧报告。
- **启动项**　`D:/Project/AXU5EV/.runtime/e4/d3/app7` 原始 `network/_ide/launch.json` 仅有 `MBDL4_E4_Unified_Manual`，Program Device 关闭，系统复位、RPU split、FSBL、两核入口断点启用。另获授权后按[一键说明](../../../../README.md#首次设置一键-debug)在 app7 准备一键项。编辑或复制启动项会改变 launch.json 哈希，留存原包。
- **桌面核对**　只读解析桌面 `Motor Control Studio.lnk`。起始目录 `C:/Users/lww/.codex/worktrees/t11/AXU5EV`，解释器为上述 `$py`，参数 `-m scripts.motor_control_studio`。以相同入口、独立 QSettings、offscreen 和禁止网络连接的测试替身启动，核对 window、e4、an706_panel、e42_recording 均从该目录加载，参数指纹一致，初态断开。Python 3.14.6、Qt 6.12.0。
- **整套回退**　[app6](../review14/manifest.json) 两核均为 `c919ccd6b6c01d0e5c325258eaa2cd92e0266fdd`，沿用 d3 与本机已配置的一键项。该项在本次构建前已勾选 Program Device，与原包的手动配置不同。当前 launch.json SHA-256 为 `8520d2a012f4623e0b42bef0eb6990a4a91fa93e8590ec8a75b67725c6f7e0a9`。构建前后 26 项及原清单、平台 XPFM、IDE 位流共 29 项保持一致。旧 Studio 使用同一解释器和参数，独立起始目录 `D:/Project/AXU5EV/.runtime/e4/app6-studio-d40a1d6`。已从 `d40a1d6cfef1bb99e4ce6d7970ed8b8e898e7726` 归档并离线试启，旧版仍会阻断首次双高。原快捷方式未改。App、ABI、指纹不足以区分 app6 与 app7，须按清单逐核比对，禁止混用。

## 另行安排的现场复测

**NOT_RUN**　用户限定离线，未连接板卡、操作 JTAG、下载、运行 ARM 实机程序、上电或操作驱动。实际灯态、复位脉宽与引脚、物理断能、速度停机成因、CH5 首点和复核、供电瞬态及反向电流均未验证。PL 与模型未改，未重跑 RTL、综合、布线或长仿真。

另获许可后先核对[现场记录](../e4_3a_field.md)中的未决停机和隔离条件。按[操作卡](../E4_2_ZH.md)核对两核、保护和禁止输出，开启记录后人工请求反馈。仅按自然出现的输入分支核查，禁止造故障或人为触发保护。码 8 核对无复位、100 帧及本轮核灯，稳定 13 确需复位时核对实际单次应答。满足 QEP 与真实零流条件后核对三相、CH5 入口及 STOP。保存首因和新回读，另查实物断能。功率操作未放行。
