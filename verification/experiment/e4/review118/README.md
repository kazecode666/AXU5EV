# E4-5A · 伺服切换与退出验证

[kazecode666/AXU5EV #118](https://github.com/kazecode666/AXU5EV/pull/118) · [任务索引](../../../../coordination/tasks/e4_remove_idle_current_gate.md) · [操作卡](CARD.md) · [清单](manifest.json)

固件源码 `d88ea3505d60251519f0230f2ca9dc41d243da0a` · 逐拍测试 `db72e009da4076f8358190f2067a5fe68bae3494` · Studio 与离线控件测试 `eb0c6bdcfa674aca55f86735d87d31a625f81664`。

## app18 原始实测

只读检查本机 `D:/Project/AXU5EV_Experiments/03_驱动与 PWM`。本次 008、009 的 round_id 为 `dc26bcb5cd3a4e039fa4e02c12f00bee`，boot / net_boot 为 428507331 / 1339359233，双核均为 `86a90d82d4f87398efd71af8f55db0a3c7a995b5`。实验原件和 ZIP 保留本地。现场已完成对齐及电流连续接管，id_ref 0 → 0.125 → 0 A，iq_ref 0 A。速度、位置、往复 PTP 尚无此次现场结论。

| 证据 | 独立核对 |
|---|---|
| 008 全程记录 | 4,822 行。故障前最后一行采样号 2594187500，阶段 9，母线 49.0714 V，速度与 d/q 给定为 0。首次看到故障的趋势行是 2594712500，锁存号为 2594704000。 |
| 009 卸流短窗 | 10 kHz，102 帧，101 帧完整，漏帧 0，PL tick 25946530000～25947035000，相距 10.1 ms。倒数第二帧 2594703500 仍为 7，d/q 给定均为零。末帧 2594704000 输出回读 51，实际 3，PWM 首次关断。 |
| 008 首故障原件 | `fault_428507331_2594704000_001.json` 与清单内 fault_sample 一致。first_state=10，first_stage/first_target=3/1，step=4，wait=102。exit_sample=2594653000，first_sample=pwm_off_sample=break_sample=2594704000，en_off_sample=relay_off_sample=0。 |
| 原因 | break_mask=1，首故障电流有效，峰值 1933926 Q24。短窗同拍 A/B/C 分别为 −0.059456、−0.115271、−0.050695 A。**旧版关 PWM 首拍的单相电流检查触发码 22**。速度与速度参考都是 0 mm/s，d/q 给定在该帧无有效值。三相代数和 −3781943 Q24 未参与该判断。 |

[app17 故障 17](../review117/README.md) 属于另一次实测。005～007 仅用于独立的历史回看回归。两版原有退出步骤、连续计数和中断原因仍按原记录展示。

## 修改与有效引用排查

- [R5F 退级](../../../../firmware/r5/motor_control/ax04b/e4_control.h) 去除 e4_quiet、关 PWM 前后单相判断和退出连续 100 拍计数。准备预充、许可、继电器、使能、对齐、启动复查、HALT、PAUSE、再次启动、END 均不读静止电流阈值。原减速斜坡按进入减速时的参考和 e4_03 每拍 0.01 mm/s 限定，最多取原 30 mm/s 上限，参考归零可提前结束。残留不会续期。卸流提交零给定，依次确认 7→3→1，正常结束再到 0。
- 按 exit_sample 汇总。break_mask 的 2、4、8 分别提示实测速度、速度参考绝对值超过 1 mm/s 和应归零的 d/q 给定残留。break_sample 是最后新增位的采样号。正常斜坡和减速时的调节电流不刷告警。仅以同拍有效数据标数值，缺值显示项目。未开记录可见，记录中写事件和标记。真实故障优先。
- 沿 zero_ma、MC_ZERO_MA、e4_quiet、drive.peak、break_mask、0.1 A、100 mA、Q24 邻值 1677721/1677722 追到控制、传输、显示、脚本及测试。**静止电流判断的现行运行引用为零**。冻结输入 `scripts/motor_control_studio/e4_motor.json`、d6/package 的 motor.json 与 motor_params.h 及 `scripts/e4_params.py` 的字段集合保留指纹兼容。MC_ZERO_MA 只有定义，e4_quiet 已删除。MC_SUM_MA 仅验收 1024 点零偏，MC_SETTLE_N 保留驱动反馈资格用途。
- [采样和撤权](../../../../firmware/r5/motor_control/ax04b/ax04b_main.c) 的 drive.peak 用于采样、锁存核对和独立过流。A53 与以太网只传输这些诊断。[PL](../../../../hardware/axu5ev/motor_control/rtl/top/ax03c_an706_observer.sv) 的 CURRENT_LIMIT 为 25165824 Q24。旧报告与旧回看的位 1 保留原义，测试中的 99/101 mA、0.2 A 是注入值。
- 实时页和位置页共用授权。正式使能及独立对齐走 SERVO 31。电压和固定角走 SELECT→CONFIRM→ENABLE→START，绑定本次模式、草稿、版本与输出回读，中断或拒绝后不追发。PAUSE 17 一次退回 READY。顶栏 ENCON 只读，PWM 请求与逻辑回读分开。HALT 33 仍使能，可转 PAUSE 或 END 20。STOP 4 保持抢占。32 仅兼容协议和历史。
- CH5 的核验绑定本轮启动身份、配套、测量链和三相配置，实验记录仅在存在时承接证据。保留人工确认、手动预充。给定框横拖只改草稿，保留五位输入能力及原有反馈精度。

## 保留的保护与全停路径

| 层与条件 | 动作与原因 |
|---|---|
| PL 相电流与 R5F 复核，任一相绝对值 ≥1.5 Apeak | 独立封锁或撤权，保留首故障。与退出告警同拍时保护优先。 |
| R5F 已定基准相对行程绝对值 ≥120 mm | 独立硬行程保护，立即撤权。 |
| 速度和位置环 ±110 mm 软限位 | 沿用生成控制限向与目标范围检查，允许向内返回。位置死区 ±0.02 mm、到位容差 0.020000001 mm、连续 5 个位置节拍和 PTP 换段不变。见 [e4_03](../../../../generated/experiment/e4_03/r5/AXU5EV_Motor_Control_System.c) 第 1371、1388、1539 行。 |
| 电压、电流（固定角及 QEP）、对齐触及 ±110 mm | 无输出时拒绝危险启动，已请求或正在输出时 R5F 保留立即撤权。此类直接输出绕过速度限向。 |
| R5F 速度有效且绝对值 ≥100 mm/s，含对齐 | 保留立即撤权。d6 正常退级需逐拍提交和采用。PL 即时封锁同时影响继电器，没有可独立即时禁止 PWM 且保证保留 RELCON 的保护通道，不能用等待下一拍替代上述两项保护。 |
| STOP、ERRI/ERRU、PL 强制封锁、关键反馈或模型失效、心跳丢失、命令版本或输出回读不符、阶段未按期完成 | 保留手动抢占、PL 封锁、R5F 撤权和独立超时。可能释放继电器，不自动恢复。启动前单纯的权限不足只拒绝启动。 |

## 新配套与回退

- 沿用 d6、e4_03（1.179）和原始参数指纹 `bbe2f676b7a7af7929bc99b213adeddc8e9209b2879a7c76cb6d59206414be90`。无 PL、模型、PI、PWM、死区或协议变化。清单中的时序为既有 d6 结果。
- Vitis 2026.1，`D:/Project/AXU5EV/.runtime/e4/d6/app19`。运行 `verification/experiment/e4/firmware.ps1`，再用 `scripts/check_a53_ro.py --e4 <d6> app19` 核对两种启动配置、导入源及 ELF。A53_0 与 R5F_0 的 ELF 均读得 `d88ea3505d60251519f0230f2ca9dc41d243da0a`。[清单](manifest.json) SHA-256 为 `3de98cc5194ee2ee9812dd49cc6dba3798ccb2cdd620f4bd923b54409dfe18b1`，26 项文件逐一相符。
- 桌面 Motor Control Studio.lnk 仍从 t11 工作树运行 `-m scripts.motor_control_studio`，实际导入匹配 app19。回退用 [工作区说明](../../../../docs/WORKSPACE_GUIDE_ZH.md) 中的 app18 专用快捷方式，实际导入匹配 86a90d8。两套入口使用原 Studio 虚拟环境。
- app18 原清单和两核 ELF 未变。原工作区的 launch.json 在本次构建前已与冻结清单有字节差异，保留现场版本。与按原清单哈希复核的版本比较，仅 Auto 两个路径分隔符及未启用的 psuInitTclFile 不同，runPsuInit=false，FSBL 仍启用。另在回退 Studio 目录存放对照文件 `launch.app18.frozen.json`，由 app19 同一模板还原 app18 路径并比对原清单 SHA-256，未覆盖现场文件。回退前核对本机配置。

## 离线验收

| 验证对象 | 观察与判定 |
|---|---|
| [生产控制流程主机注入](../../../../tests/e4_control.c) | d6 正式参数下 69 个定向场景通过。旧 unload-post、rebound-relay、timeout、unload-timeout 已改。99/101 mA 交替、首拍 101 mA、0.2 A 持续到末次回读均无门槛拒绝或 17/22。unload-post 的退出、关 PWM、撤 ENCON 分别在 21633000、21634500、21635000。unload-timeout 的 1.2 mm/s 仅留下位 2。timeout 改为真实的 PL 版本不符，立即报 18。 |
| 三闭环逐拍核对 | 加强逐拍断言后单独重跑 servo-current、servo-speed、servo-position，均输出 `PAUSE + SERVO observed stages=73137`。覆盖 HALT 后再下使能及未完成 HALT 时直接下使能。全程有许可、CTRL_EN、RELCON、对齐和行程基准。另测旧 32 协议兼容。 |
| 退出告警与故障抢占 | warnings 的合并掩码按次为 2、4、8、8、14、14，覆盖实际速度、速度参考、d、q、持续组合、最后释放回读。前五次实际输出低四位集合 0x800a（15、3、1），READY。最后一次 0x800b（再含 0），正常结束。检查继续 10,002 拍无迟发全停。HALT 残差 6 后维持 7，零速或实测位置保持。warning-trip 同拍优先过流。 |
| 独立保护 | 1.5 Apeak 边界、±120 mm 边界与内侧、±110 mm 限向或拒绝、独立超速、STOP、驱动故障、采样失效、失联、错误阶段及版本。五模式用例 72,724 帧、72,724 次 ACK、故障 0。 |
| [实际 Studio 控件与双核 C 回环](../../../../tests/test_e42_flow.py) | localhost 模拟 PL。未开记录的 CH5 自动带出、人工取消后不发、确认后仅一次下发，版本 3、掩码 23，三相零偏与版本保持，未暗开记录。记录中同样复用并留证，G24+1 回读被拒绝。 |
| [运行与交互](../../../../tests/e44_controls.py) | 电流→下使能→速度→下使能→位置、HALT、原模式再开及 END。固定角与开环的命令序列、独立对齐、连续接管均有控制帧采用证据。READY 完成 47 和 31 两次短窗下载，4、256 帧，零漏帧。一次全程 518 行、73 个事件跳转，含 PTP 与结束。运行中左右给定联动，id、iq 各 50 次移动，0.0→0.5，波形及记录继续。未点更新前命令增量 0，输入、焦点切换、刷新、提交与回读均保留 0.125。 |
| [回读与中断](../../../../tests/test_e4_studio.py) | 请求与输出不一致时不报成功，不放行换模。无记录也可见同拍 1.2 mm/s、−1.4 mm/s、0.125 A、−0.25 A 的组合告警，重复回读不重复记录，首故障优先。取消、选择拒绝、使能中 STOP 后无迟到 START。 |
| [历史回看](../../../../tests/test_e47_review.py) | app18 008/009 实录校验。app17 独立核对 17、事件时间、导入与跳转。Windows 离屏长回放在基线 c45aff8 和本分支均曾报 0xc0000374。将测试临时对象的回收放到界面线程、长扫描前执行后，默认垃圾回收设置下独立测试通过。未改产品垃圾回收策略，不能由此确定底层异常原因。 |

本机保留 `.runtime/pr118/` 下的原始日志，包括失败尝试。一次长批次在 SELECT、CONFIRM 后中止调试使能，未发 ENABLE 或 START。去掉 ENCON 按钮反复显隐及重复权限刷新，保留采样时效限制，不排队重试。电压开环故障用例独立复测通过，再与三闭环切换用例连续运行也通过。模拟 B 相过流、STOP、短窗回看及打包均已验证。结束本轮的测试在首次看到 0 后继续等待双回读核对完成。详见本机 `r4.log`、`seq.log`、`final-flow.log`、`fault2.log`、`servo3.log`、`wire3.log`、`hist4.log`、`vitis.log` 和 `check.log`。

C 用例由 `tests/test_e4_control.py --params <d6>/package --output <独立目录> --cases …` 运行。下列为实际选取的 69 项，未运行全套无关测试。

```text
warnings warning-trip hard+ hard- servo-current servo-speed servo-position
servo-pause servo-abort servo-invalid five-modes voltage-travel current-travel voltage-speed
current-speed voltage-stop current-stop current-negative voltage-reject feedback-current feedback-speed+
feedback-speed- precharge-current cal-sum formal-sum unload unload-invalid unload-stop
unload-trip unload-post unload-timeout trace cancel-align cancel-start noise
rebound-pwm rebound-relay cycle lost abort fault stop
stage invalid timeout exit-speed exit-speed- speed-over+ speed-over-
trip-travel trip-invalid trip-stop speed+ speed- speed-run speed-run+
speed-ready travel ptp-stop ptp-fault ptp-loss current r5-current
ready-end a0 a5 a15 a45 a-90
```

## 界面证据

截图均为本版 Qt 控件与主机 C 回环，模拟反馈，不代表实际电机响应。

[未开记录复用 CH5](ch5.png) · [电流给定采用](servo.png) · [下使能后换模](ready.png) · [位置页](position.png)

## 待现场复测

板卡连接、JTAG、实机下载、上电、真实 PWM / ENCON / RELCON、急停、失联、现场相电流、ARM 实测及电机运动均 **NOT_RUN**。独立 RTL 仿真、综合、布局布线、重新生成模型 **NOT_RUN**。人工复审后再安排独立断能及信号核实、原电流工况复测、重复使能与模式切换、速度方向与反馈、位置保持、单次及往复 PTP、正常结束和归档。保持 Draft，未合并。
