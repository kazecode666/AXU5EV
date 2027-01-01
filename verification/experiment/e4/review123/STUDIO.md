# PR #123 · Studio 复现、回归与配套

[离线复核](README.md) · [使用说明](../../../../docs/MOTOR_CONTROL_STUDIO_ZH.md) · [正式源码](../../../../scripts/motor_control_studio/charts.py) · [窗口测试](../../../../tests/test_e4_layout.py)

## 菜单及速度预设

桌面 Python 3.14.6，PySide6 和 Qt 6.12.0，Windows。测试使用正式 Studio 窗口、独立 QSettings、本机替身传输与测试状态。截图中的连接、仪表值和告警均来自替身，未与现场设备通信。

- [改前探针](qt6-before.txt)退出 1，单独重开、移动后重开均在第二轮只剩三项。[整窗异常](qt6-stack.txt)还影响关闭时保存。统计动作由菜单创建，清空重建时共享动作已失效。改由持久的 Charts 持有同一动作，信号只连接一次。[改后探针](qt6-after.txt)退出 0，两路正式源码各 10 轮通过。保留的 old-owner 是故意失败的负对照。参见 [Qt 菜单清理规则](https://doc.qt.io/qt-6/qmenu.html#clear)。
- Windows 原生整窗验证 [移动前](ui/before.png) → [图 4 到 3](ui/first.png) → [再次打开](ui/reopened.png) → [图 3 到 2](ui/second.png)。四图为复现用的自定义组合。另做 10 轮布局、信号和右键菜单，20 次触发恰好 20 次切换。验证暂停、滚轮跟随、游标、颜色及显隐、轴限、均分、自动缩放、最大化还原、移除再添、PNG 导出和分栏。操作没有发送设备控制动作。
- [速度模式、模式波形、速度响应](ui/speed.png)均在先隐藏 iq 和 iq_ref 后恢复三图 (3, 2, 12)。显式选择预设时按路由后的通道应用默认显隐。保留同一组曲线对象。逐项遍历预设，手动补回 id、id_ref、x_ref、x_target、v_plan、v_ref_pos。下图取 [sign.csv](sign.csv) 序号 1 的离线时间线，六条曲线逐点与输入核对，共用时间轴。实测样式为实线，参考与目标为虚线。

![独立对象正反向速度对照，合成数据](ui/speed-sim.png)

- 读取桌面 lastWorkspace 副本 (1, 0, 3)，核对顺序、可见项、归属、分栏和颜色。当时没有用户命名布局。另在隔离设置下构造旧顺序 (3, 12, 1) 和新自定义 (2, 3, 12)，修改路由和显隐，保存、切换、关闭重开 Studio 窗口并交替恢复。未修改用户设置。模拟心跳和给定更新保留自定义顺序。020 本地故障定位、暂停回看和历史 CSV 也验证了菜单。未把原件、设置或真实曲线截图加入仓库。
- [测试输出](qt6-tests.txt)保留独立 Windows 原生组、离屏组与旧分页用例的失败。冻结版 85f286e 同样把「时间段 2」放在提示中。原断言查标题，现同时核对完整页标题与文件提示。未改变分页实现。其他历史记录回归读取 003/004。
- 本地调试时，替换 QMenu.exec 的测试桩未能驱动弹出菜单，改用定时器操作实际菜单。合成输入最初缺采用版本，参考信号按原规则无效，补齐测试数据后逐点核对。保护夹具用 GCC 8.1 时旧代码的 %llu 格式告警被当成错误，改用项目可用的 GCC 14.2，保留编译检查。独立对象用两版 GCC 重跑得到完全一致的四组、四项变体、符号对照、模式和汇总 CSV。

### 复跑

仓库根目录使用桌面解释器，按[对照说明](RESULTS.md)生成离线时间线。以下环境变量仅用于测试。缺少原件、旧设置副本或时间线时，对应用例会跳过，须单独记录。Windows 组使用 windows 平台插件，离屏组使用 offscreen。

~~~powershell
$env:PYTHONPATH = 'tests;scripts'
$env:QT_QPA_PLATFORM = 'offscreen'
$env:E4_PACKAGE = 'D:/Project/AXU5EV/.runtime/e4/d6/package23'
$env:E4_LOCAL_LAYOUT = '<lastWorkspace JSON 副本>'
$env:E4_RECORD_020 = '<020 原件目录>'
$env:E4_FIELD_RECORDS = '<003 和 004 的共同上级目录>'
$env:E4_SIM_TRACE = '.runtime/pr123-replay/sign-timeline.csv'
python verification/experiment/e4/review123/axu123_qt_probe.py . --check
python -m unittest -v test_e4_layout test_e46_scope.Scope.test_live test_e46_scope.Scope.test_archives test_motor_control_studio.StudioTests.test_csv_review_pages_and_png test_e4_studio.E4Studio.test_alignment_heartbeat_phase test_e4_studio.E4Studio.test_short_exit_warning test_e4_studio.E4Studio.test_fault_and_stop_preemption
$env:PYTHONPATH = 'tests;.'
$env:E4_TEST_PENDING = '<既有 P3.json 只读输入>'
python -m unittest -v test_e42_flow.Flow.test_servo
~~~

最后一项复用[已有双核主机回环](../../../../tests/test_e42_flow.py)，将 P3 复制到独立测试目录，所有指令、短窗读取与记录仅涉及本机模拟端点。同步[运行中断言](../../../../tests/e44_controls.py)，检查给定更新后仍为三图，六个默认信号可见，d 轴、位置目标和规划通道保持隐藏。

## 现有配套和回退

- 桌面 Motor Control Studio.lnk 仍从 t11 的 AXU5EV 工作目录，用 D:/Project/AXU5EV/.runtime/studio/venv/Scripts/python.exe 运行 `-m scripts.motor_control_studio`。本轮生产改动仅在 charts.py。协议、固件身份、参数、PL 和模型均不变。新启动的桌面进程读取当前工作树。
- 当前 [R1 配套](../review122/r1/README.md) 为 d6、e4_04 1.185、package23、schema 9、PL hash 968149401、ID Q24 8388608，双核 app23 `ae7901f72908a1dfedb86450e78908234f4e22a1`。参数验证通过，指纹 `b1341ecd022728707d3b52e715b5356ec6d7b4dd8d30680211df000d62bfc6ba`，生成源 15/15 匹配。
- **[R1 清单](../review122/r1/manifest.json) 25/26 匹配**。唯一差异是已存在的 app23/network/_ide/launch.json。当前 SHA-256 为 `af01c8c720205531032560021cd866646a023d6b70cd14d1a05f787b282f0316`，清单为 `3e26b0e1bb447d531d6e0448043224031f980bdcb6b7df5aa7292d9772607e8a`。与同摘要的旧配置对照，Auto 中 BIT 和 FSBL 路径分隔符不同，禁用的 psuInitTclFile 字段有值，runPsuInit 仍关闭，FSBL 仍开启，Manual 相同。BIT、XSA、FSBL 与两个 ELF 哈希均匹配。保留原状，未改 IDE 或清单。启动项实际执行 NOT_RUN。
- 若只回退 Studio，退出新版后使用 D:/Project/AXU5EV/.runtime/e4 下的 `app23-studio-85f286e/Motor Control Studio app23 85f286e.lnk` 搭配原 app23。快照 162 个脚本文件与 `85f286e668215a0de6be2e829d2c8f2a3936bff9` 一致。早期 app23.72feabb 仍按[原清单](../review122/manifest.json)核对 26/26，配套 app23-studio-3f50ab9。其余旧版本未动。本轮未切换任何板端工作区。
- [两代主机固件与三个入口交叉检查](pairing.txt)复用[配套脚本](../review122/pairing.py)与本机 DLL。匹配身份通过，错配在本地挡住 PREPARE，六组 STOP 均接受。该测试只检查身份与命令路径。**原固件仍可能误接管，未授权现场启动。**
