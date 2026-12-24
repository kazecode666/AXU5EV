# Studio 3 · 共用三页与 E3 同帧复核

2026-12-24 · [kazecode666/AXU5EV · Draft #106](https://github.com/kazecode666/AXU5EV/pull/106) · `codex/e3-mbdl4-interface`

| 范围 | 提交 |
|---|---|
| 本轮起点与协作要求 | `4d30e36572386669ea72493aeef399d25de516a8` |
| 上一版 [Studio 验收](STUDIO.md) | `226d401fa81163271e206a7c727a9f9a00880daf` |
| 复用[整口版构建与时序](RESULTS.md) | `7739dc8ea05bf476a4280d8a80c35272cd2fd16a` |
| 同帧处理、判读与时序测试 | [9018210de0e534ae4949887c33d5fd32ca2069b7](https://github.com/kazecode666/AXU5EV/commit/9018210de0e534ae4949887c33d5fd32ca2069b7) |
| 共用界面、权限与切换测试 | [c751c2cc6c448578bf8f03826238e905c8cb9b45](https://github.com/kazecode666/AXU5EV/commit/c751c2cc6c448578bf8f03826238e905c8cb9b45) |

**本轮仅做离线验证。** 据 PR 正文，操作者在此前版本已连接 `mbdl4-e3-control-1`，双核采样推进、参数匹配、armed 和 stop_pending 均为 false，e3_status 为 0，缓冲关闭。新版现场启动及连接、共享缓冲切换、六路 PWM 禁止实测、接口波形、驱动响应、现场 STOP 与恢复均为 **NOT_RUN**。未操作现场 Studio、Vitis、快捷方式或实验记录。待当前会话结束后再由操作者切换，见[操作卡](CONTROL_ZH.md)。

## 界面对照与定向验证

[同尺寸并排对照](../../../docs/studio-v3/README.md) · [E2 实时](../../../docs/studio-v3/p2-e2-main.png) · [E3 实时](../../../docs/studio-v3/p2-e3-main.png) · [E2 设备](../../../docs/studio-v3/p2-e2-device.png) · [E3 设备](../../../docs/studio-v3/p2-e3-device.png) · [使能拒绝](../../../docs/studio-v3/p2-e3-rejected.png) · [分项回看](../../../docs/studio-v3/p2-e3-history.png)

Windows 下用 Studio 虚拟环境、Qt 离屏窗口和本机编译的 C 测试服务。E3 测试用独立 INI 与输出目录，套接字由进程内夹具替代。六张截图均为模拟数据，标准布局，窗口 1920 × 1080。另在 1366 × 768 核对 STOP 可见。

| 测试 | 结果 | 核对项 |
|---|---|---|
| [E3Studio](../../../tests/test_e3_studio.py) | 5/5 通过 | 共用工作区、四项操作与拒绝、跨页 STOP、异常初态和未确认停机、ENCON 回执丢失 |
| [StudioTests](../../../tests/test_motor_control_studio.py) | 2/2 通过 | 只选 test_a53_read_only、test_e2_dual_studio，保留 E1 只读及 STOP、E2 原权限 |
| [PublicationTests](../../../tests/test_e3_publish.py) | 8/8 通过 | 同帧后推进、停滞、STOP 与断开、两种超时预算、联锁与票据、状态变化、重启与失联 |

- 同一窗口 E2 → E3 → E2，复用分栏、通道与收藏。E3 顶栏快捷操作只进入左侧确认。切页、折叠控制、还原布局、过期或断开会清除待确认操作。验证没有通过 ARM、旧使能、标定及诊断请求发出控制命令。E2 返回后有原编辑器，无 E3 操作重放。
- 右栏默认显示 12 个只读联锁项。缓冲关闭时两路反馈无效，过期为未知。搜索 Udc 同时找到以 V 为单位的实测值和标称值。核对搜索 ia、收藏、排序、加入波形、暂停与恢复。设备页可在高级诊断展开身份和参数指纹，更新快照只读本机缓存。
- 单独检查缓冲、RELCON 正常撤销、ENCON 提前 STOP 与到期、F_Reset 人工核实均经过控件和工作线程。每次开缓冲及动作前的六个票据字段逐项比对紧邻的 sample。ERRI 低时无使能命令。开缓冲回执在途时切至设备页点 STOP，下一条为 STOP，未发 RELCON。ENCON 回执丢失时仅发一次，状态未知并提示独立断能。
- 在共用记录列表重读首版格式的模拟记录，声音备注和综合分类保存后可读。导出日志与原文件逐字节一致，接口和驱动实测保留 NOT_RUN。实测结论须另有独立证据，不能由回执、声音或低速曲线推断。

## 同帧碰撞与保护边界

[R5 发布](../../../firmware/a53_ro/publish.c)通常每 10 个控制周期更新一次，约 1 ms。轮询和操作先后读到同一发布时，旧版会按采样停滞中止。本轮将例外限制在 [E3Session](../../../scripts/motor_control_studio/e3_session.py) 的空闲读。沿用[共享控制流程](../../../scripts/e3_encon.py)和[连续帧检查](../../../scripts/e3_feedback.py)。

1. 同一连接，双核启动代号和停机代号不变。中间 status 仍处于禁止态，缓冲关，输出空闲，无授权和待停机。帧号、完整 sample、IRQ、位域及原因一致。距上次取样请求起点不足 2 ms 才允许等待。日志记为 `SAME_FRAME`，保留原比较基准，不计反馈次数，不生成动作票据。
2. 可打断等待 1 ms，仅补读一次 sample。取上次取样请求起点加 20 ms 和当前请求原截止时间的较早值，覆盖 Windows 调度延迟、等待及补读。只把剩余预算传给客户端，返回后再查期限、代号、状态、输入、帧推进与 IRQ 一致性。过期即拒绝。STOP 和断开可唤醒等待，网络在途请求仍受超时限制。
3. 复核成功才用新样本继续。命令与取票采样之间不插入其他请求。缓冲打开后不进入此等待，重复帧仍会中止。没有重发开缓冲或动作，没有改变撤销和输出窗口。新帧迟到、回退、帧与 IRQ 不符、状态变化、重启或失联均不能产生动作。停机未确认时保留未知状态。

[逐请求时序 CSV](publish_trace.csv) 使用虚拟微秒，零点为上一轮轮询 sample 返回。us 是模拟回包时刻，tick 是控制器计数，command 4 是 STOP。两次生成的 CSV 逐字节一致。

| 情形 | 相对时刻与判据 | 结论 |
|---|---|---|
| advance | 0 和 350 µs 均为帧 3142、tick 15710000。1450 µs 读到帧 3152、tick 15760000 | 1550 µs 仅一次 e3-open。两份后续反馈后 STOP，17050 µs 确认缓冲关 |
| stall | 1450 µs 仍为帧 3142 | 1550 µs 收到 STOP 回执。无开缓冲或动作，无新帧确认，结果未知 |
| stop | 450 µs 等待中提出 STOP | 550 µs 收到 STOP 回执。无补读或动作，后续核对停机 |

## 仅供开发复跑

从仓库根目录使用装有 Studio 依赖的 Python 和本机 GCC。各次使用新目录。未改动固件、PL、协议和启动项，未重建 bit 或 ELF，未重跑全量回环。

~~~powershell
$env:QT_QPA_PLATFORM='offscreen'
$run = Join-Path (Get-Location).Path ('.runtime/e3/' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $run | Out-Null
$env:E3_STUDIO_DIR = Join-Path $run 'gui'
python tests/test_e3_publish.py -v --trace "$run/publish_trace.csv"
python tests/test_e3_studio.py -v
python tests/test_motor_control_studio.py --output "$run/compat" -v StudioTests.test_a53_read_only StudioTests.test_e2_dual_studio
~~~
