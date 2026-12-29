# E4 五模式与故障回环验收

[任务书](../../../../coordination/tasks/e4_control_modes.md) · [R5F 控制](../../../../firmware/r5/motor_control/ax04b/e4_control.h) · [双核回环](../../../../tests/test_e4_mode_pair.py) · [RTL 验证](pl/README.md)

## 证据范围

离线验证使用固件源 `2503e940db4b74a96966135b581ac57afabb230a`、测试增量 `231f56bc8faa43a076c768cd367f050b46a6076e` 和 d5 参数指纹 `160c997c53cd8f60104f814f7cdc65dc1dc892d6533516b89693e9e629d9f999`。在 PC 上编译生产 R5F 中断、既有 ERT 生成代码、A53 命令与共享邮箱。五模式控制、轨迹及保护使用原控制器。MMIO、PL 回执、ADC、QEP 由[主机夹具](../../../../tests/motor_control_ethernet_fixture.c)提供。夹具以平衡 RL 负载和简化的电流调节器演示波形，QEP 只在明确注入计数时移动。真实数字 FOC 另以 RTL 验证。板卡、JTAG、实际 PWM、电机响应及闭环稳定性均为 `NOT_RUN`。

## 给定与采用

[61 个中断用例](../../../../tests/e4_control.c)逐个以成功状态退出。五模式连续运行仅一次零偏和运行许可，70,703 帧、70,703 次 ACK、69,442 次提交，最终无故障。双核回环另外验证命令、确认版本、P0 和采样回读。下表的反馈均为离线值。

| 模式 | 核验结果 |
|---|---|
| 电压开环 | 未对齐时直接用固定角。两轴分别覆盖 ±0.5 V 和零。0.125 V 对应合成 id 0.08554 A。0.5001 V 拒绝后仍为版本 5。更新至 −0.25、+0.125 V 和 −1.25 rad 后采用版本 6，电角度按一周归一为 5.033185 rad。电流给定字段为空。 |
| 电流闭环 | 未对齐时 id_ref −0.25 A、iq_ref +0.5 A，合成反馈 −0.24859、+0.49845 A。归零后两轴为 0。中断用例另测 ±0.5、±1.2 Apeak 边界，对齐后改用 QEP 并拒绝固定角偏移。 |
| 初始对齐 | 使能后等待手动启动。第 13 版升流中 id 0.12716 A。42,000 帧后切角、卸流，回 READY 仅留继电器。中断、在途取消和故障均不生成运动授权。 |
| 速度闭环 | +10 mm/s 在斜坡中 v_ref +5.2、v 0、iq_ref +0.16133 A。更新到 −15 mm/s 后 v_ref −15、iq_ref −0.50150 A。再给零速，v_ref 回 0。 |
| 位置闭环 | 以本次确认的行程零点为基准。−2 mm 轨迹到终点、实测仍为 0 时拒绝下一笔。人工注入每帧 −2 μm 共 1,000 帧，实测 −2 mm 及到位检查通过后才接受 +1 mm。另测重启保持 +0.070 mm，目标 −110 mm 时位置环速度参考限至 −20 mm/s。 |

未对齐时速度和位置模式均被拒绝。切换前 PAUSE，电压和电流分别卸压和卸流，无速度环接管。速度和位置先减速。READY 清除前次模式和给定，需重新手动启动。另一次[连续回环](../../../../tests/test_e4_pair.py)记录 57,050 个中断，同一双核会话内输出阶段依次为 `0 1 3 7 3 1 3 7 3 1 3 7 3 1 0`，依次以低三位表示继电器、驱动使能和 PWM 请求。验证 STOP 抢占待发触点确认、断连及重启撤权、错配拒动、心跳超时和 CH5 独立写入。回环使用合成母线与测试系数，现场 CH5 仍用原记录。

### 到位状态与新给定同拍变化

在位置控制器每 10 ms 检查到位的同一拍注入 +21 μm 偏移，超出 ±20 μm 容差。第 48 版给定为 +1 mm、id_ref +0.375 A。控制器拒绝该次移动，采样号 65553000 和 65608000 仍采用第 47 版的 0 mm、+0.125 A，Trace 保持等待。回到原位并稳定后，第 49 版保持目标 0 mm，仅将 id_ref 改为 −0.25 A 并触发 Trace。第 50 版的 +1 mm、−0.125 A 随后一起生效。

## 短窗与首故障

- 首轮连续运行中每模式启动及两笔位置更新共七窗均为 256 点。最后一窗在正常结束后逐条下载，采样号 34114500 至 34242000，步长 500，tick 341145000 至 342420000，步长 5000，对应 10 kHz。各帧的采用版本、P0、FOC 版本与 PWM 回执相符。
- 发送后第一拍核对新命令已提交、旧采用值仍有效。下一拍以接受的目标采样号和 P0 版本触发。首次启动阶段回读 55，下一拍为 63，区分 P0 与实际使能回读。
- 在 1.5 Apeak 绝对峰值保护下，A、B、C 分别注入相对零偏 −500、+500、+500 count，带符号 Q24 为 +29091000、−29091000、−29091000。延迟 600 帧并 STOP 后，故障快照仍取自原采样号。控制组缺失时仅保留有效 ADC，不补算 P0 或占空比。

| 捕获 | 触发采样号 / tick | 首故障采样号 | 结果 |
|---|---|---|---|
| 启动，版本 33 | 40695500 / 406955000 | 40697000，A 相 | 提前终止，4 点，无漏帧 |
| 无短窗 | 无 | 39539000，B 相 | 独立原码 11312，ib −1.733959 A |
| 运行更新，版本 39 | 42086000 / 420860000 | 42090000，C 相 | 提前终止，8 点，主动跳过的一次诊断发布记为漏 1 帧 |

`trace-delay` 在 STOP 后继续推进 30 帧并再次 STOP，前台恢复时保留原 9 点。控制帧同采样号但 tick 不符的 1 点记作缺控制组，采集漏帧仍为 0。`current-negative` 在首故障后延迟超过 512 帧才首次读取，硬件首因寄存器仍保留有效相电流、原码与 Udc，未知 tick 不以实时值补齐。

### 取得运行许可前的过流证据

修复前，反馈检查阶段在 −1.5 A 已触发停机，却缺少同拍的 B 相及带符号电流，见 `r5-8-before/formal/feedback-current.log`。修复后仍先向 PL 写入 STOP。未取得运行许可时，只有 R5F 独立判定单相过流，且 PL 锁存的原因是过流、采样号与中断一致、27 位绝对峰值完全相符，才读取锁存相别和带符号电流。该检查不增加正常帧的寄存器读取。已有运行许可时仍沿用 PL 的首因记录。

| 中断用例 | 采样号 | 核验结果 |
|---|---|---|
| `feedback-current`，反馈检查 | 675500 | B 相 −1.5 A，Q24 为 −25165824 |
| `ch5-current`，CH5 已请求闭合继电器，尚未确认触点 | 676500 | C 相 +1.5 A，Q24 为 +25165824 |
| `precharge-current`，正式预充 | 626500 | B 相 −1.5 A，Q24 为 −25165824 |
| `feedback-old-id` | 1558000 | 确认上次故障并重新标定，PL 仍保留采样号 675500。新故障保留本次峰值，未引用上次相别 |
| `feedback-old-peak`、`feedback-old-reason` | 675500 | 分别将锁存峰值增加 1 个 Q24 计数、将锁存原因改为测量失效，均拒绝补入相别 |
| `feedback-bad-version` | 675500 | 标定版本不符。即使锁存信息一致，仍保留 R5F 配置故障 24 |

每例均校验本拍中断应答、输出撤销，再次 STOP 并经过 513 帧后才首次读取快照。前三例保留同拍 ADC 电流，tick 未知。后四例均未从被拒绝的锁存补入带符号电流或生成过期快照。

## 本地复现

原始输出位于本工作树的 `.runtime/e4/review115/`。中断日志在 `r5-11/formal/`，连续控制记录在 `pair-13/interrupts.csv` 与 `pair-13/transactions.json`，740 次请求及回包在 `pair-14/mode-wire.json`，后者 SHA-256 为 `6cb0307fed2f2822de100ecc66aa7d5aacfd15c8a9419e775b0251a9fff1bba5`。重新编译使用当前提交标识，记录哈希会随之改变。

```powershell
$cc = 'C:/ProgramData/MATLAB/SupportPackages/R2026b/3P.instrset/mingw_w64.instrset/bin/gcc.exe'
$package = 'D:/Project/AXU5EV/.runtime/e4/d5/package'
$target = '.runtime/e4/review115/repeat-' + [guid]::NewGuid().ToString('N')
$plan = @'
feedback-current feedback-old-id feedback-old-peak feedback-old-reason feedback-bad-version ch5-current precharge-current
five-modes voltage-travel current-travel voltage-speed current-speed voltage-stop current-stop current-negative
voltage-reject cal-sum feedback-sum feedback-recal formal-sum cancel-align cancel-start rebound-pwm
rebound-relay precharge-before precharge-after precharge-fault-under precharge-fault-over precharge-fault-invalid run-fault-under run-fault-over
run-fault-invalid cycle no-bus lost abort fault stop stage
invalid timeout pending+ pending- rise+ rise- exit-speed exit-speed-
trip-travel trip-invalid trip-stop speed+ speed- speed-run speed-ready travel
current r5-current ready-end trace trace-gap trace-delay
'@
$cases = $plan -split '\s+'
python tests/test_e4_control.py --cc $cc --params $package --output "$target/irq" --cases @cases
python tests/test_e4_pair.py --cc $cc --profiles $package --output "$target/pair"
python tests/test_e4_mode_pair.py --cc $cc --profiles $package --output "$target/modes"
```
