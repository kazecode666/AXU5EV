# PR #90 R1 · PWM 记分板复跑

Vivado XSim 2026.1 在 100 MHz 下直接实例化生产 `pwm_three_phase`。记分板按时钟编号和固定事务计算每一路的期望值，逐拍检查 U/V/W 三相的上、下管数字输出、同相互斥、载波相位和事务回执。物理引脚及栅极波形为 `NOT_RUN`。

## 测量结果

共记录 96,237 个采样点，覆盖 9 个完整的 10,000 拍载波周期。稳态连续两个周期的实测高电平脉宽和全部采样中实测的逐相换向死区如下。每拍为 10 ns。

| 相 | 高管脉宽（拍） | 低管脉宽（拍） | 低管关→高管开 | 高管关→低管开 |
| --- | ---: | ---: | --- | --- |
| U | 900 | 8900 | 100 拍，5 次 | 100 拍，5 次 |
| V | 4900 | 4900 | 100 拍，6 次 | 100 拍，8 次 |
| W | 6900 | 2900 | 100 拍，7 次 | 100 拍，8 次 |

- 序号 2 在第 20,000 拍的谷值边沿提交。此谷值和随后的整个周期仍用序号 1，第 30,000 拍才同时采用三相新值。
- 第 33,457 拍（相位 3457）撤销许可。此前仍有实际输出，第 33,457 拍六路已全关。第 33,600 拍恢复许可，六路保持全关至第 40,000 拍谷值重新获准，再从零累计 100 拍开通延时。另检查异步快速禁止及复位。
- 比较值 0 和 5000 分别覆盖 0% 和 100%，两个方向都有切换案例。死区附近短请求包含 98、100 和 102 拍。前两者不产生相应输出脉冲，102 拍请求留下 2 拍。统计文件记录每路完整脉冲的起点和宽度、各周期累计导通拍数、每相双向边沿间隔范围及末尾未闭合脉冲。
- 缺相反例屏蔽 W 相双路观测，记分板在第 100 拍捕获高管缺失。错误死区反例只将仿真实例的低侧死区从 100 改为 99，U 相高管在第 500 拍关断，记分板在第 599 拍捕获该相低管提前开通。两次均在 XSim 中触发预期的 `Fatal`。

[完整逐拍 CSV（gzip）](pwm_samples.csv.gz) · [可复算统计与解压后 SHA-256](pwm_summary.json) · [XSim 和 Studio 日志摘录](execution.txt)

## 复跑

在仓库根目录运行。负向用例的 PowerShell 命令在捕获对应 XSim `Fatal` 时返回成功。

~~~powershell
$out = ".runtime/issue89/r1_$(Get-Date -Format yyyyMMdd_HHmmss)"
& scripts/motor_control_run_rtl.ps1 -Suite pwm-carrier -RunDir "$out/none"
& scripts/motor_control_run_rtl.ps1 -Suite pwm-carrier -RunDir "$out/missing-phase" -PwmMutation missing-phase
& scripts/motor_control_run_rtl.ps1 -Suite pwm-carrier -RunDir "$out/short-deadtime" -PwmMutation short-deadtime
python verification/experiment/issue89/summarize_pwm.py "$out/none/pwm_samples.csv"
python verification/experiment/issue89/summarize_pwm.py verification/experiment/issue89/r1/pwm_samples.csv.gz
$env:QT_QPA_PLATFORM = 'windows'
& .runtime/studio/venv/Scripts/python.exe tests/test_motor_control_studio.py --output "$out/qt" --candidate-root D:/Project/AXU5EV -v
~~~
