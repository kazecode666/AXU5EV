# E4-2 app3 · 首轮审查离线复核

[kazecode666/AXU5EV #108 第 9 节](https://github.com/kazecode666/AXU5EV/pull/108#9-首轮审查修改任务) · [审查基线](https://github.com/kazecode666/AXU5EV/commit/b8e7a0446e1b63fb0b0ce6f35aa01cb43aedfe77) · [操作卡](../../E4_2_ZH.md) · [原交付](../README.md) · [原清单](../manifest.json)

**结论**　4 项 P2、2 项 P3 已按下列范围修订。27 项定向用例通过。保留 Draft 等复审。只运行本机 Qt、双核 C 主机夹具及离线检查。下文供电、PL 输入输出和人工灯态均为模拟。实板连接、下载、上电、仪表、端子、触点、电流、机械及运动均为 `NOT_RUN`。未重建 PL、固件或模型，未调整控制器、保护参数或启用功率，保留 `trip_ready=false`。

## P2-1 · 先复位，核灯前 STOP

[实际窗口](reopen.png) · [记录摘录](stop_before_lamp.json) · [两条 C 回环](flow.txt) · [异常初态和抢占](qt.txt)

1. 有效码 13，模拟人工单次请求。PL 响应帧 15752，双高恢复帧 15872。此时还没有灯态确认。STOP 请求 82 的新 status / sample 为 18332 / 18342，逻辑核对通过。
2. 重开后 R5F 清掉 RESET_PL 并重新计数。两处配置及校准入口均禁用。等本轮连续 100 帧双高，再模拟人工核实同次 24 V 供电连续性和本次灯灭，开放应用，仍须先应用才能校准。全程复位写入 **1** 次，功率请求 **0** 次。此用例单独结束并归档。
3. 首次直接高、复位前低转高、稳定低编号变化、ERRU 低均拦截。99 / 100 帧分界、确认过期、QEP 代次变化均单独核对。重连不复用此前确认。无法独立确认供电时须 STOP。

## P2-2、P2-3 · 同一连接两轮分别记录

[首轮 JSON](round_1.json) · [第二轮 JSON](round_2.json) · [两轮趋势选列](trend.csv) · [重开后旧值](retained.png) · [第二轮校准完成](cal.png) · [回看导出](records.png)

| 记录 | 首状态帧 / flags | 新增 PL 复位 / 双高恢复 / 人工灯态 | QEP 代次 | 配置 / 校准版本 | 校准前 / 后 PC 有效点 | 原始与导出 |
|---|---|---|---|---|---|---|
| 第一轮 | 10842 / 0 | 1 / 1 / 1 | 1 | 1 / 2 | 6 / 10 | 49 行 × 118 列相同 |
| 第二轮 | 45002 / 4608 | 0 / 0 / 1 | 2 | 3 / 4 | 7 / 8 | 43 行 × 118 列相同 |

两轮均为 boot / net_boot = 1 / 1。第二轮最初仍读到掩码 7、1024 点及上轮版本 2。重开帧 48942 已清空 R5F 校准版本，PL 数值仍在。没有沿用旧资格。灯态确认标在 50902。本轮配置回执帧 52382，版本 3 的活动和采样回读通过后，52392 才开前窗。校准版本 4，57432 才开后窗。两轮各采满模拟 PL 1024 点，完成后直接再校准不可用。CH5 均留空，原码 3656 count，母线列空、换算无效、FOC 无资格。

窗口以 [AppliedConfig](../../../../../scripts/motor_control_studio/an706_panel.py) 为依据，按启用掩码检查活动与采样版本、零偏和 QEP 代次。三相校准后同时核对 CAL_DONE、1024 点、控制器校准版本、当帧三相与和的资格。PC 点数仅是合格轮询观测数。记录以首个有效状态为历史基线，首条若为本次获准的复位回执则按实际标志记事件。实时滚动波形跨记录保留，标记按记录隔离。JSON 原始事件和趋势下一观测点可按 R5F 帧号及 tick 核对。

## P2-4 · 回执和两份独立新回读

[判断逻辑](../../../../../scripts/motor_control_studio/e42_stop.py) · [边界用例](stop.txt) · [归档及界面用例](recording.txt) · [第二轮停机](stop.png)

| 记录 | PC / IPC / 固件号 | 回执帧 / tick | 新 status 帧 | 新 sample 帧 / tick | 趋势完成标记帧 |
|---|---|---|---|---|---|
| 第一轮 | 137 / 5 / 2 | 29782 / 148910000 | 29792 | 29802 / 149010000 | 29802 |
| 第二轮 | 279 / 9 / 3 | 61852 / 309260000 | 62342 | 61862 / 309310000 | 62352 |

两次回执均为 `stop_pending=true`，新状态均为 `false`，未 ARM。两类回读均为 STOP、目标阶段和 PL 阶段 0，RELCON、ENCON、PWM_EN 逻辑关，F_Reset 未拉低。共享缓冲请求与 QEP 资格均关，故障反馈无效。第二轮先到采样，61862 仍待确认，收到状态后在下一点 62352 标记通过。

每次 STOP 独立保存请求、回执、首个合格时序的状态和采样。采样 tick 需越过回执水位至少 10000。验证两种到达顺序、锁存 FAULT、序号回绕、旧包、重启、缺项、矛盾帧、后续 STOP 和失联。丢 status 或仅有旧记录的单项 idle_readback 时整体未知。新 status 仍待停机则待查，保留首个矛盾，不以后来正常值覆盖。引脚与触点需现场独立测量。

## P3 与桌面入口

- P3-1 静态核对[白盒说明](../../../../../docs/AXU5EV_EXPERIMENT_WHITEBOX_ZH.md)及纯仿真 Simple_Host → R5_Input_Snapshot → Model_Runtime → Host_Core → pmlsm_point_move_step。默认 10 mm、AutoStart=1、Ready=5、Replay=0，区分后续手动发送、回放和对齐旁路。未运行或改写模型。
- P3-2 [E4 入口](../../README.md)对照 app3 与 [app2 历史清单](../../review1/manifest.json)核对版本、启动项、保护来源与整套回退。保留原始报告及数据。#107 已合并，#108 仍为 Draft。
- 桌面快捷方式的解释器、启动模块、工作目录和 SHA-256 与[首轮核验](../desktop.md)一致。按该入口在独立 QSettings、Qt offscreen 下执行模块到初始窗口，确认无 worker、无已连接设备、连接键可用，window、e4、e42_stop、e42_recording、parameters 均取自 t11。App 0x45344103，PL 0x45345001，mbdl4-e4-2，参数指纹与清单相同。未人工双击、未改快捷方式或用户设置。

## 复核方式和原始数据

使用[原工具环境](../desktop.md)与已存在的 ERT 夹具。C 用例只连接本机回环。Qt 测试设置 `QT_QPA_PLATFORM=offscreen` 和 `QT_SCALE_FACTOR=1`。在工作树根目录用同一解释器运行以下定向测试。

| 文件 | 选择 | 数量 |
|---|---|---|
| [test_e42_flow.py](../../../../../tests/test_e42_flow.py) | 核灯前 STOP、同次供电两轮 | 2 |
| [test_e4_studio.py](../../../../../tests/test_e4_studio.py) | [qt.txt](qt.txt) 中列出的 E4Studio 方法 | 8 |
| [test_e42_recording.py](../../../../../tests/test_e42_recording.py) | 首帧、回执、版本、统计、回看及异常归档 | 9 |
| [test_e42_stop.py](../../../../../tests/test_e42_stop.py) | 新鲜度、完整性、首帧及跨请求隔离 | 8 |

原始记录位于 t11 的 `.runtime/e4/app3/` 下，各 JSON 的 `source_dir` 指向该目录下的原件。摘录保留文件 SHA-256、事件、基线、窗口和 STOP 全部检查。两轮导出与各自 trend.csv 逐字段相同且 SHA-256 相同。趋势摘录保留两轮全部 92 行，附加轮次，选取 24 个原始字段。日志省去本地工作树绝对前缀。截图为本次窗口抓取加步骤标注，未标注原图留本地。

开发中曾将两种场景串为一条，核灯前重开已清空历史，下一轮读到 0 而非 4608。分为两条独立回环后实测覆盖两个起点。另有两项 Qt 替身用例在直接切入 FEEDBACK 时等待按钮超时，改用真实按钮、请求和回执建立本轮状态，未放宽时间期限。初次截图发现跨轮标记及换行提示被挤压，已隔离本轮标记并保留完整提示。过程日志 flowR1.log、e4_studioRF.log 及原图留在本地。

## 对应提交

- P3-1、P3-2 说明 [`445d88210bf60cd70b509485a0d3aa2589341d80`](https://github.com/kazecode666/AXU5EV/commit/445d88210bf60cd70b509485a0d3aa2589341d80)
- P2-4 STOP 判据及测试 [`1d60d0d0a4393bb4c9fc7ec8db5ad1f7caec4119`](https://github.com/kazecode666/AXU5EV/commit/1d60d0d0a4393bb4c9fc7ec8db5ad1f7caec4119)
- P2-1 至 P2-4 联锁、记录及回环 [`c16a8fca13e67d3b8f555f933b82ce824ad15125`](https://github.com/kazecode666/AXU5EV/commit/c16a8fca13e67d3b8f555f933b82ce824ad15125)
- P2-1、P2-2 提示及校准显示 [`b2de40e0440b2c6e5672f7c52d58e7aa30bc4067`](https://github.com/kazecode666/AXU5EV/commit/b2de40e0440b2c6e5672f7c52d58e7aa30bc4067)
- P2-1 Qt 开反馈用例 [`912cd052e2eb8d1f3d81d3071ebc8a9b8566baa3`](https://github.com/kazecode666/AXU5EV/commit/912cd052e2eb8d1f3d81d3071ebc8a9b8566baa3)
