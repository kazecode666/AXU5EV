# E4-1 首轮复审 · 2026-12-25

[kazecode666/AXU5EV · Draft #107](https://github.com/kazecode666/AXU5EV/pull/107) · [基线 b67448a](https://github.com/kazecode666/AXU5EV/commit/b67448aea24c522e1a3319bc31023021c143756e) · [配套清单](manifest.json) · [E4-2 操作卡](../E4_2_ZH.md)

本轮只做离线修订。使用原控制器、ERT、PL、保护候选值和三环频率。当前无母线包 `D:/Project/AXU5EV/.runtime/e4/d1/app2` 禁驱动，正式功率包 `NOT_GENERATED`。板卡连接、JTAG、下载、上电、引脚和运动实测均为 `NOT_RUN`。保留 Draft 等待复审。

## 六项修订

| 审查项 | 修改与定向证据 |
|---|---|
| P1-1 启动取消 | [R5F 主机记录](control.txt)覆盖 ALIGN_START 和 START 的请求、排队、P1 已采用、P300 已读到 7 四个时点。8 次 END 均未补开 PWM。仅请求时取消启动票据并从 3 降级。阶段 7 已发且最终 PWM_EN 低时立即发 STOP，之后新增提交数为 0。另见下方四组 RTL 边沿。 |
| P1-3 心跳与排队 | [单连接工作线程](../../../../tests/test_e4_scheduler.py)使用进程内模拟通信，持续延迟 90 ms。[实际发送记录](scheduler.txt)中 PAUSE、END、STOP 各在前一回执后下一次发送，入队至发送分别为 90.6、90.6、90.8 ms。READY 和 STOPPING 都有采样及专属续期，最大心跳间隔 183.4 ms。SETPOINT、START、ALIGN_START 未重放，STOP 抢在 END 和到期心跳前，断开时优先发 STOP。目标仍为 80 ms，R5F 失联在第 5000 帧撤权。 |
| P1-4 驱动复位 | [双核 C 服务](dual.txt)中 ERRI 低 → ERRU 低 → 双高 → ERRU 低 → STOP 关闭缓冲 → 重新开启后 ERRU 低，四次低故障编号依次 1、2、3、4。错码、旧编号、空编号、重放和默认包伪造请求均无复位写入。仅匹配的一次写入观察器 0x134。复查双高后仍未 CLEAR、未 ARM。[Qt 测试](studio/README.md)另查过期和两次轮询之间的同码重现。 |
| P2-1 退级当帧 | [R5F 主机记录](control.txt)在连续 100 帧满足条件后，禁 PWM 和释放继电器的实际提交帧分别为 48464、48674。两次均注入 0.2 A（Q24 3355443，退出门限 0.1 A）。最新测量与给定复核失败，立即撤权，锁存原因 22，退级提交数均为 0。正常 PAUSE 保持 RELCON，运行中 END 仍依次减速、卸流、禁 PWM、撤 ENCON、释放继电器并关闭 CTRL_EN。 |
| P2-2 首故障速度 | [采样 3183000](control.txt)前帧速度 1000 µm/s，PL 过流先于当帧测速，立即禁止并锁存无效。另两次退级失效锁存有效零速，超速用例锁存同帧 30000 µm/s。[双核状态及采样](dual.txt)跨 STOP 保留首因。[趋势摘录](studio/trend_excerpt.csv)区分无效、有效零速及负速度。 |
| P2-3 校准时限 | 沿用 PL 的 2048 帧窗口并在配对时核对 XSA 的 `CAL_WINDOW_FRAMES`。R5F 独立计龄，PL 报错仍立即退出。[仅主机短时限副本](control.txt)设置退出 1000 帧，1024 点后第 1025 帧收到完成回执并成功建立基准。模拟持续忙且不报错，第 2049 帧锁存原因 20 并关闭缓冲。[发布校验](params.txt)拒绝错误点数、过短静稳、退出不大于静稳或心跳为零。 |

**P1-2 已撤回。** 预充前仍检查有效采样、窗口和人工电压，两侧读数 48/45 V 被拒。人工确认 48/48 V 后，母线变为有效 46 V，等待 100001 帧，仍须人工 CLEAR、申请许可并单独请求吸合。触点未确认时使能被拒。51 V 越界立即锁存原因 19。上述值均取自离线激励，不能据此放行台架。

## 证据边界与版本

- [XSim 结果](rtl.txt)及[边沿摘录](cancel.csv)使用 AXI 主机替代 R5F。两个排队案例均在 P3029 标记 END。阶段 7 已采用时，对齐在 P311、普通启动在 P660 标记 END。后者 P662 撤销 RELCON 和 ENCON，P669 的 PWM_EN 和六路仍低，P671 关闭 CTRL_EN。四组连续监视均无首次开启。仅加速未授权输出时的零流累积，沿用[首版完整校准及正常出波证据](../rtl/README.md)。
- 取消时序以 **PL 收到 STOP** 为界。R5F 读 PWM_EN 和写 STOP 是两次 MMIO。未测两次访问之间恰逢首沿的情形，也未测从按键到引脚的总延迟。各层的模拟时刻不能拼接为同一次实验。
- 故障连续性按 10 kHz 的有效反馈帧判定，码变、恢复、采样号或时间戳不连续会撤销编号。有新帧待处理时拒绝复位。完全落在相邻采样点之间的恢复和重现可能无法区分。PL 原有反馈联锁、5000 拍受限低脉冲、单次限制和 STOP 打断保留。逻辑测试不能证明外部脉宽。
- E4 App `0x45344102`，构建名 `mbdl4-e4-1-r1`，共享 ABI `0x45340002`。快照 1864 B，邮箱 2112 B。线协议仍为 1，E4 扩展 `e4_schema=2`。指令 21 以 IDLE 模式传递 `selected_revision=reset_epoch`、`position_mm=reset_fault`，后者在此指令中是原始码。速度仅在 `first_speed_valid=1` 时有效。旧双核身份及旧版 Studio 配对均不得混用。
- [成套复核](pair.txt)确认 A53_0、R5F_0 分别重建 4、8 个编译单元，手动启动项 `MBDL4_E4_Manual`。与[初版清单](../manifest.json)相比，BIT、XSA、LTX、FSBL、参数和原时序报告摘要未变，未重跑综合与布线。复核 J15 25/25、J16 16/16，WNS +1.437 ns、WHS +0.010 ns，`trip_ready=false`。回退须一并使用原 `app1`、配套文件及 `b67448a` 的 Studio。

## 定向复跑

在分支根目录运行。沿用[已封存的两套输入](../README.md#复跑受影响的主机用例)，新输出目录每次单独命名。桌面入口、Qt 环境及六项界面复跑见 [Studio 记录](studio/README.md)。定向测试首次扩展双核断言时误在顶层读取 `measurement_fault`，改为读取 `sample` 内字段后通过，原日志保留在本机 `.runtime/e4/review1/ipc2.log`。

~~~powershell
$cc = 'C:/ProgramData/MATLAB/SupportPackages/R2026b/3P.instrset/mingw_w64.instrset/bin/gcc.exe'
$env:PATH = "$(Split-Path $cc);$env:PATH"
$p = '.runtime/e4/ert175'
$out = ".runtime/e4/recheck_$([guid]::NewGuid().ToString('N'))"
python tests/test_e4_control.py --cc $cc --params $p --output "$out/irq" --cases disabled cancel-align cancel-start rebound-pwm rebound-relay precharge cycle speed+ current short-cal missing-cal lost
python tests/test_e4_pair.py --cc $cc --profiles $p --output "$out/ipc" --review
python -c "import sys,json;sys.path.insert(0,'tests');from test_e4_parameters import check_timing;check_timing(json.load(open('$p/formal_test/params.json')))"
$env:QT_QPA_PLATFORM = 'offscreen'
& 'D:/Project/AXU5EV/.runtime/studio/venv/Scripts/python.exe' tests/test_e4_scheduler.py
python scripts/check_a53_ro.py --e4 D:/Project/AXU5EV/.runtime/e4/d1 app2
~~~

按照 [RTL 复跑](../rtl/README.md#复跑)中 `formal_test` 的设置准备环境变量，再运行以下命令。重建应用时使用新的运行名，保留 `app1` 和 `app2`。

~~~powershell
./scripts/motor_control_run_rtl.ps1 -Suite an706-e4 -E4ZeroReplay -E4Cancel -RunDir "$out/rtl"
./verification/experiment/e4/firmware.ps1 -Base D:/Project/AXU5EV -Candidate D:/Project/AXU5EV/.runtime/e4/d1 -Run "r$([guid]::NewGuid().ToString('N').Substring(0,6))" -Vitis 'E:/AMDDesignTools/2026.1/Vitis/bin/vitis.bat'
~~~
