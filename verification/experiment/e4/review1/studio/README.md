# 首轮审查 · Motor Control Studio 离线复核

2026-12-25，Windows，Qt 离屏。沿用原工作树、默认参数和测试专用 `offline-only` 配置。默认包用本机编译的双核 C 服务和模拟 PL 进行 TCP 回环，其余用例在进程内模拟应答。实机、引脚和测量值均未验证。

[定向用例](../../../../../tests/test_e4_studio.py) · [趋势 CSV 摘录](trend_excerpt.csv)。摘录增加 `test` 列，各用例只保留所列字段首次出现或变化的行，忽略单独的帧号变化。中间状态可能短于趋势轮询间隔。

| 用例 | 结果 |
|---|---|
| `test_default_c_studio`（default） | `mbdl4-e4-1-r1`，App `0x45344102`，PL `0x45345001`，`e4_schema=2`。状态与采样均有新增三字段。FEEDBACK 禁止 F_Reset，跨页 STOP 后核实反馈关闭。 |
| `test_default_denied_and_stop` | 旧 App、构建名或协议各自不匹配均被拒绝。即使模拟默认包回传故障码 13 和序号 37，仍禁用 F_Reset，无复位请求。 |
| `test_reset_binds_continuous_fault`（reset） | ERRI 低 13/37 变为 ERRU 低 14/38，以及两次轮询间恢复后重现 14/4294967295，均取消待确认项。旧序号和 360 ms 过期样本无请求。重新人工确认后只发一次 `command 21 0 4294967295 14 0.0 0.0 0.0 0.0`，事件记录同一编号。 |
| `test_first_speed_validity`（speed） | 原因 22 显示“退出判据失效”。首故障速度缺失时，界面和事件显示“不可用”，CSV 有效位为 0、值为空。模拟有效零速时分别为 1 和 0。CSV 回读保留两者差异。 |
| `test_fault_and_stop_preemption`（stop） | 有效 −30000 µm/s 显示为 −30 mm/s。STOP 抢占清锁存确认，重连保留首故障，不发旧动作。 |
| `test_hold_and_exit` | READY、PAUSE、END、STOPPING 调度及 `NOT_ARMED` 后的独立停机回读通过。慢回执单独见[调度测试](../../../../../tests/test_e4_scheduler.py)。 |

只读复查[原桌面快捷方式](../../studio/README.md#桌面与复跑)的解释器、启动参数和起始目录。用相同入口、独立设置及禁止建连的测试环境离屏启动，窗口标题为“AXU5EV Motor Control Studio 3 · E4 双核控制”，`worker=None`，建连次数 0，默认参数指纹与首版一致。

复跑时按原说明准备 `.runtime/e4/ert175/formal` 和 `formal_test`。在 Studio Python 环境、仓库根目录执行以下命令。每次运行的完整记录保存在 `.runtime/e4/gui/<独立编号>/`。

~~~powershell
$env:PYTHONUTF8 = '1'
$env:QT_QPA_PLATFORM = 'offscreen'
$env:QT_SCALE_FACTOR = '1'
python tests/test_e4_studio.py E4Studio.test_reset_binds_continuous_fault E4Studio.test_first_speed_validity E4Studio.test_default_denied_and_stop
python tests/test_e4_studio.py E4Studio.test_default_c_studio E4Studio.test_fault_and_stop_preemption E4Studio.test_hold_and_exit
~~~
