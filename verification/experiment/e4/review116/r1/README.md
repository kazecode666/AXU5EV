# PR #116 R1 · 连续运动与记录复审

**五项定向离线验收通过，Draft 待复审。** [任务书](https://github.com/kazecode666/AXU5EV/pull/116) · [操作卡](../CARD.md) · [R1 配套](manifest.json) · [事件摘录](events.json) · [上版证据](../README.md)

在 `codex/e4-continuous-motion` 的 `05c8f42` 上增量修改。Qt 使用实际控件与本地 C 双核回环，PL、负载、QEP 为夹具模拟。实板、JTAG、上电、实际 PWM、机械响应和现场放行均为 **NOT_RUN**。

## 预览与任务摘要 · P1-1

`b4d2ea9`、`a25495e`。规划从控制器已采用的目标开始，缩放与固定测量独立于计算。起点变化时保留时间视野，游标按原时间重定位并重读新曲线。若旧图仍待重绘，点击只更新预览。任务回执按版本关联，普通给定、拒绝和模式切换清除无关摘要。

[实际操作](../../../../../tests/e44_controls.py)两次在 A = 0、B = 10 mm 的去程预设下一单次 4 mm。回 A 后两次预览均为 0 → 4 mm，提交目标 4 mm，采用版本 #22、#26 的 v_plan 均为正。每组只有往复与单次各一条 PTP，编辑、缩放、固定和切页均无命令。[Qt 用例](../../../../../tests/test_e46_scope.py)另覆盖点击时未重绘、拒绝和退出。

[放大视野](zoom.png) · [固定读数](pin.png) · [单次实际采用](adopted.png)

## 电角零点 · P2-1

`6d7550e`。[诊断与历史用例](../../../../../tests/test_e4_round.py)注入保持末 −6.234 mm、降流末 −6.134 mm。两处 x_align 均为 −6.234 mm，行程零点处偏置 +74.808°，回移 +0.100 mm。003 用同次启动、对齐退出的首故障帧与保持末 QEP −6235 对应，偏置 +74.808°、回移 0 mm。重复核对 004 启动窗 256 点。异启动或仅有无关位置时偏置为未知，原记录只读。

## 取消与端点 · P2-2、P2-4

`090ed6f`、`2faccff`、`ac21924`。[R5F](../../../../../firmware/r5/motor_control/ax04b/e4_control.h)仍以原 Host 到位判据结束当前段。取消后续段后不再换向。只有处于 RUN 且实际采用版本相符的返程到位才计次。沿用 592 字节 E4Status，在双核快照预留位置保存最近到位的版本、段和采样号。零停留换向不覆盖上段的到位证据。版本为零表示此任务尚无到位回读。每段只记一次，首段去 A 单列。

[控制器用例](../../../../../tests/test_e4_mode_pair.py)和 Qt 分别执行有限 2 次、连续 0 次两组，每组都覆盖下表四种时点。Qt 数字为本次回环的采用版本。页面与落盘次数一致。每次操作只有一条 PTP 和一条取消，取消后保持同一采用版本，无新增 MOVE。

| 取消时点 | 最终保持 | 本次完成数 | 有限 / 连续版本 |
|---|---|---:|---|
| A → B 途中 | B | 0 | 27 / 33 |
| B 停留 | B | 0 | 28 / 34 |
| B → A 途中 | A | 1 | 30 / 36 |
| A 已计次仍在停留 | A | 1 | 32 / 38 |

0、20、300 ms 三组各完成两次往复，中间轮询均未读到就绪电平。保存再打开后均为到 B、返 A、到 B、返 A 最终保持，累计 0、1、1、2。另从 B 起步记录首段到 A，随后再完成两次。保持原轮询频率。锁存仅覆盖最近一次到位，长时间通信中断跨越多个端点时不补造中间拍。

![返程取消后保持](cancel.png)

## 事件帧与跳转 · P2-3

`ac21924`。实际事件 `tick / sample_id` 与趋势观测 `observed / observed_sample_id` 分开保存。优先读同拍数据。两侧观测须满足相同双核启动标识、趋势连续、每拍 5000 tick 和 500 个采样号步长的 32 位回绕关系，才在区间内换算。无依据时保留已知值，界面说明未知或 PC 观测。历史跳转支持跨页选取最近趋势点。

| 事件 | 实际 tick / 采样号 | PC 观测 tick / 采样号 | 最近趋势 tick | 趋势减事件 |
|---|---|---|---:|---:|
| 电流启动 #8 | 382120000 / 38212000 | 382160000 / 38216000 | 382160000 | +0.800 ms |
| 返 A #18 | 594465000 / 59446500 | 596035000 / 59603500 | 593585000 | −17.600 ms |

电流启动与 10 kHz 短窗首拍完全一致。487 行趋势、62 个保存标记和 2 个短窗触发，重开后共 64 个定位项。另核对采用、退出和首故障的有效采样号 0、回绕、断帧、异启动、旧记录证据不足和分页边界。

![重开后定位到返 A 附近的趋势点](round.png)

## 固件与本地证据

- 源码 `C:/Users/lww/.codex/worktrees/t11/AXU5EV`。Vitis 2026.1 沿用 `D:/Project/AXU5EV/.runtime/e4/d6/app17`，按原导入清单同步改动源，保留编译选项并更新固件标识。只构建 control、network 两个应用。重建前独立备份 `D:/Project/AXU5EV/.runtime/e4/app17-preR1-05c8f42` 共 157 个文件，已逐个比对。
- [离线审计](../../../../../scripts/check_a53_ro.py)通过。两核加载段和桌面 Studio 均绑定 `090ed6fa8052e39fbe80bfa543312b73a9924d12`。Auto、Manual、BIT、FSBL 及 ELF 路径已核实。R1 清单 SHA-256 为 `1b5393263f65ae4750df8dfe1016454e717d39fefdfe6cdc2c69fd07cd344a4e`，26/26 相符。与[上版](../manifest.json)相比只有两个 ELF 的哈希变化。
- d6 BIT、XSA、LTX、平台、FSBL、启动文件、参数和[原时序报告](../PL.md)沿用。原 WNS/WHS/WPWS 为 +0.680/+0.009/+4.000 ns。复用 e4_03（1.179），模型、控制算法、保护参数和 PS–PL 接口未变。重新生成、综合和布局布线均为 NOT_RUN。
- d5/app16、独立 Studio、P3 及原始启动配置未改。app16 在用 launch.json 与旧清单的既有差异保持原状，原件另存且哈希匹配，见[整套回退](../README.md#桌面与整套回退)。
- 从现有桌面快捷方式启动并核对实际导入目录、固件标识、2536×1384 及 1030×655 的导航与全局 STOP。未创建通信线程，验证后正常退出。

| 入口 | 结果与 t11 本地路径 |
|---|---|
| `test_e4_mode_pair.py --motion-only` | 固件标识 090ed6f，403,434 拍 COMMIT/P0 配对，其中 READY 10,918 拍。心跳和 STOP 抢占通过，保留 256 点。见 `.runtime/pr116/r1/complete.log` 与同名目录的 motion-irq.csv、arrivals.json |
| `test_e46_scope.Position.test_mission`、`test_e4_round.Round` | 共 6 项通过。E4_ARRIVALS 指向上行 arrivals.json，E4_HISTORY 指向本地 003/004 所在分类。见 `.runtime/pr116/r1/final-focus.log` |
| `test_e42_flow.Flow.test_continuous_motion` | Studio `ac21924`，测试时工作树干净。见 `.runtime/pr116/r1/joint3.log` 和 `.runtime/e4/qt_unified/e2bfd43f1cef4321b6661da2eaf30265` |
| 构建与入口 | `.runtime/pr116/r1/` 下的 build.py、vitis.log、check.txt、desktop/result.json |
