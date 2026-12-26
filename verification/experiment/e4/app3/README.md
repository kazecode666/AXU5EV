# E4-2 app3 · 离线交付与复核

[kazecode666/AXU5EV #108](https://github.com/kazecode666/AXU5EV/pull/108) · [交付索引](../../../../coordination/tasks/e4_2_preparation.md) · [操作卡与现场表](../E4_2_ZH.md) · [桌面、截图与回看](desktop.md) · [配套清单](manifest.json) · [CH5 方法及表格](CH5_ZH.md)

**仅禁驱动，现场 NOT_RUN，正式功率包 NOT_GENERATED。** 无板卡探测、JTAG、下载、改线、上电和运动。没有运行模型生成器、改变整定或重建 PL。历史实测按原版本引用。

## 工程与回退

工作树 `C:/Users/lww/.codex/worktrees/t11/AXU5EV`，`codex/e4-2-preparation`。候选根 `D:/Project/AXU5EV/.runtime/e4/d1`。对照 [#107](https://github.com/kazecode666/AXU5EV/pull/107) 合并点 640c6dd，首个任务提交 3465d15。使用原有工作区，主目录 codex/sim-layout-local 三份未提交 SLX、实验记录及原工程保留，未操作用户模型或窗口。[历史核对与建议](../../../../coordination/reports/e4_2_history.md)

| 对比 | [app2 清单](../review1/manifest.json) | [app3 清单](manifest.json) |
|---|---|---|
| 应用目录 / 手动项 | d1/app2 · MBDL4_E4_Manual | d1/app3 · MBDL4_E4_2_Manual |
| App / build | 0x45344102 · mbdl4-e4-1-r1 | 0x45344103 · mbdl4-e4-2 |
| 禁驱动包 | 驱动复位被拒，配置要求 23 或 31 | 稳定 13 人工单次复位，默认 7，可选 15，兼容 23/31 |
| 清单 SHA-256 | b321c786d502da5ebc5e6161c7e0d00ce5e3a7d70ddc2a1fc7b5790b4e459c46 | f98f9c82d9d72655ab9688505b3dd9624506d6d2ee0d1bb78abdd05fd23d223e |

1. 原版脚本在改动前核对 app2 通过。app3 用 Vitis 2026.1 新建两核应用，[配套检查输出](pair.txt)覆盖 A53_0 network 4 个编译单元、R5F_0 control 8 个，ELF 入口分别 0x10000000、0x3c，加载段分离。构建日志留在本机 D:/Project/AXU5EV/.runtime/e4/app3.log。相对 app3 路径为 network/build/network.elf、control/build/control.elf、network/_ide/launch.json。programDevice=false，两核 stopAtEntry=true。
2. 复核本地两套清单各 26 个文件 SHA-256，app2 清单与原归档逐字节相同。除两 ELF 和启动项以外，23 项同路径同哈希。复用 d1/hardware 的 BIT、XSA、LTX，platform/dual 与 FSBL。核对 29/29 个 FOC 输入、综合定义、E4 实时端点、J15 25/25、J16 16/16 和旧禁驱动布线报告 WNS 1.437 ns、WHS 0.010 ns、WPWS 4 ns。没有新跑综合布线或 XSim。功率版 STA、实际响应与 ARM 延迟待测。
3. 两版硬件类型 3，PL 0x45345001，参数标识 1590645093，1.175 ERT，保护 disabled、trip_ready=false，门限 0。指纹 `1f79a86de68fe304924a74213ba2862a67b3c7ba6ebd0cf35e65452223ada0a9`。Studio 默认参数文件与 d1/e4_motor.json 字节一致。应用能力按 App + build + schema 识别。ABI 0x45340002，邮箱结构及序列化字段大小不变。协议 1、e4_schema=2 复用指令 21 的 mode、revision 和 position_mm 槽。flags 新用 4096 表示 PL 接受，首因 23 表示启动反馈异常。版本 JSON 可附 firmware_commit。旧 R5 被 A53 拒绝，旧 App、构建、PL 哈希、保护或协议错配被 Studio 拒绝。
4. 固件源 `3d7d1d64a299a6630c11dec4b26b590fce3ec4ff`。构建时核对相关源码无已跟踪差异，两个应用的编译清单均含相同 E4_SOURCE_GIT，网络 ELF 中存在该字符串。另用 [C 夹具](../../../../tests/test_motor_control_ethernet.py) 加同一宏核对 version → [Evidence](../../../../scripts/motor_control_studio/e42_recording.py) 读取完整提交号通过。下方界面回环用无该宏的宿主夹具，firmware_commit 为 null，源码戳不可用时保留未知。
5. 需回退时停机、隔离，恢复 app2 清单、两 ELF、原启动项及 [640c6dd 对应 Studio 和原卡](https://github.com/kazecode666/AXU5EV/blob/640c6ddaf3b2694df65ce81558fc8a320230f417/verification/experiment/e4/E4_2_ZH.md)。按[桌面说明](desktop.md)恢复入口。禁止跨包组合，不覆盖 app3，不能用 app2 做新版验收。

## 分层证据

| 层次 | 本次复核及边界 |
|---|---|
| 现场依据 | [E3](https://github.com/kazecode666/AXU5EV/pull/106) 上电记录 09:04:01、#45699–45704，Fault_I 亮、ERRI 低 ERRU 高（对应 E4 码 13）。09:13、#55432–55438 单次复位后灯灭。用户多次确认启动现象。E3 无外部脉宽证据。另一时刻 DC1+ 约 11.9 V 不用于 CH5 拟合。 |
| PL 原有能力 | [观察器](../../../../hardware/axu5ev/motor_control/rtl/top/ax03c_an706_observer.sv#L145-L179)及[旧测试台](../rtl/e4_control_tb.sv#L205-L226)已有 5000 个 50 MHz 拍的限时低、禁止重触发及 STOP 打断，末级 POWER_BUILD 独立门控。见[既有禁驱动 RTL 结果](../rtl/README.md)。原 PL 支持三相独立校准，参见 [R03](../../issue89/README.md)与[AN706 回归](../../../../coordination/reports/ax03c_an706_t4_r1.md#联合数字链回归)。掩码组合本轮在主机逐一验证。 |
| R5F 与真实 ERT、模拟 AXI | [15 项结果](control.txt)覆盖禁驱动、复位未恢复、STOP、恢复后复发、反馈丢失、ERRU 异常、PL 拒绝、初始无反馈、校准三相和/掩码异常、预充、运行周期、无母线、短退出和校准超时。ERRU 异常零写入，PL 不翻转只写一次，异常留首因。三相和越界或活动掩码错配为 20。 |
| A53 与 R5F 主机回环 | [双核记录](dual.txt)核对故障编号更替、错误和旧确认、重复无效、只写一次、回到双高、STOP 与重连。7→15→23→31→7，重配作废旧校准，每次再完成 1024 点。CH5 为无效、无效、有效 0 V、有效 0 V、无效。有效和无效两种资格在 [Studio 测试](../../../../tests/test_e42_recording.py)另查先有效再无效。功率条件仅用 offline-only，缺 CH5 拒绝。 |
| 实际 Studio 3 | [桌面核对及 6+3 项 Qt 测试](desktop.md)与[实际界面全流程](flow.txt)。[49 行趋势选列](trend_excerpt.csv) · [实验摘录](experiment_excerpt.json)。码 13 与故障 1 人工提交后写一次，模拟 PL 接受和双高，仍等人工灯态，CH5 空白，掩码 7，1024 点后留 FEEDBACK。无自动 CLEAR、ARM、预充或驱动，STOP 后新帧和导出回看通过。夹具中模拟灯态确认不作实物证据。 |

[R5F 判据](../../../../firmware/r5/motor_control/ax04b/e4_control.h#L215-L280)将初次获取有效反馈及脉冲后等待恢复的诊断期限各取 5000 个控制帧（约 500 ms，工程选择，待现场评估）。稳定启动锁存可以等待人工核实。已取得反馈再失效、异常 ERRU、恢复后复发立即中断。此计时与 PL 脉冲的 5000 个逻辑拍、心跳候选、校准 2048 帧各自独立。软件无法判定真实零流、灯态、触点或隔离，必须由操作者另查。连续性以采到的帧为限。

沿用 [#107 六项复审](../review1/README.md)。启动取消不补开 PWM，STOP 抢占，END/PAUSE 先于到期心跳，退级提交帧重查，首故障速度保留有效性，校准独立计时，人工复位仍绑定连续故障。预充人工确认后不重复套用旧稳定窗和计时，保留采样与越界保护。触点另确认，PAUSE 保持 RELCON、无位置保持，RUN 可直接 END，异常立即撤权。未改算法、10 kHz / 1 kHz / 100 Hz、10 kHz PWM、1 µs 死区、五态对齐或手动 Start。

## 复查命令与范围

在 t11 下执行。使用既有 .runtime/e4/ert175 的 formal / formal_test 主机输入，MinGW gcc 和桌面 venv。本机已执行的重建仅为 [firmware.ps1](../firmware.ps1) 的 Run app3，参数及新目录示例见[构建说明](../../../../simulation/MotorControl/README.md)。下列仅供开发复查，现场用桌面入口。

~~~powershell
python scripts/check_a53_ro.py --e4 D:/Project/AXU5EV/.runtime/e4/d1 app3
$gcc = 'C:/ProgramData/MATLAB/SupportPackages/R2026b/3P.instrset/mingw_w64.instrset/bin/gcc.exe'
$py = 'D:/Project/AXU5EV/.runtime/studio/venv/Scripts/python.exe'
$env:PATH = "$(Split-Path $gcc);$env:PATH"
$out = ".runtime/e4/app3/check$([guid]::NewGuid().ToString('N'))"
python tests/test_e4_control.py --cc $gcc --output "$out/control" --cases disabled reset-timeout reset-stop reset-return reset-loss reset-erru reset-denied reset-stall cal-sum cal-mask no-bus precharge cycle short-cal missing-cal
python tests/test_e4_pair.py --cc $gcc --profiles .runtime/e4/ert175 --output "$out/ipc" --review
$env:QT_QPA_PLATFORM = 'offscreen'
& $py -X utf8 tests/test_e4_studio.py
& $py -X utf8 tests/test_e42_recording.py -v
& $py -X utf8 tests/test_e42_flow.py
~~~

交付检查覆盖 14 份变更 Markdown 的 428 个相对链接（含 19 处章节锚点），核对文件路径、目标章节及六张图的来源。逐项比对清单、实验摘录与本机原目录，核实导出的 49 行 × 118 列，确认标定表测量栏留空。未修改历史报告、未提交工作区大包、原始仪器数据或厂商资料。除明列的主机与界面定向检查外，未复跑旧试验。[后续安排](../../../../coordination/tasks/e4_2_preparation.md)仅供规划。
