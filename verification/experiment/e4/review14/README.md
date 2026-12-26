# PR #108 第 14 节 · 正常结束、重开与握手

[kazecode666/AXU5EV #108](https://github.com/kazecode666/AXU5EV/pull/108) · `codex/e4-2-preparation` · [操作卡](../E4_2_ZH.md) · [状态与保护](../review13/control.md) · [Studio 使用说明](../../../../docs/MOTOR_CONTROL_STUDIO_ZH.md)

审查基线 `90a24b96d4ab5d04f94413e00b802156e1da4981`。四项修复及两核构建来源均为 `c919ccd6b6c01d0e5c325258eaa2cd92e0266fdd`。后续提交补充离屏测试字体、复核脚本、证据和说明。保留 Draft 等待复审。**现场 NOT_RUN**，未连接板卡、下载或上电。没有改变 PL、控制算法、保护值或模型。

## P2-1 正常 END 直接重开

[原版协议失败](missing_tick.txt)中 PRECHARGE 直接结束已受理，缺少 `receipt_tick`，只能记为未知。[旧判据](lag_before.txt)把终态夹带的码 8 判为矛盾。两处缺陷分别修正。

- [C 响应](../../../../firmware/r5/motor_control/ethernet/motor_control_ethernet.c)仅为受理的 E4 END 和原 STOP 返回 R5F 本次反馈 tick。没有 PC 补值。命令模拟器同步收窄。[核对逻辑](../../../../scripts/motor_control_studio/e42_stop.py)先校验启动对、请求、回执和新帧。状态 10 仍续心跳，心跳回复不作独立状态。
- 受理时已直接回到 0，沿用回执后至少两槽的采样门槛。退级后，以本轮 `exit_sample` 和正向、整槽的 `relay_off_sample` 为界，采样号必须在释放之后。32 位计数按半区间比较，回绕到 0 仍可用。没有可信释放边界时，从首次终态再等两个 IRQ 帧，覆盖状态与上一槽采样并存。旧采样另存，当前目标、驱动或锁存异常仍保留。相同启动对的独立新 status 和 sample 均合格才通过。
- [12 项定向用例](stop.txt)包含旧码 8 → 新双回读、释放点为 0、采样号和帧号回绕、缺 tick、首个新帧矛盾、同槽旧采样伴当前目标异常。缺字段、换启动对、中断或矛盾不能恢复资格。

[双核 C 回环](../../../../tests/test_e4_reopen.py)用真实生产协议、R5F IRQ 状态机和模拟 PL。每条 JSON 保存从首次握手开始的逐笔请求和原始响应字段，以及 Studio 生成的 check。表中编号为协议请求号，采样号与 tick 单位不同。

| 入口与记录 | END 请求 | receipt_tick | 释放采样号 | status / sample 请求 | 新采样号 |
|---|---:|---:|---:|---:|---:|
| [PRECHARGE](end3.json) | 33 | 7910000 | 无继电器动作 | 34 / 35 | 851000 |
| [READY](end8.json) | 100 | 248810000 | 24932000 | 101 / 102 | 24941000 |
| [速度 RUN](end9.json) | 104 | 254060000 | 25908000 | 126 / 127 | 25921000 |

[三例结果](reopen.txt)均为 END 一次、无 PAUSE 或 STOP、启动对 (1,1)。第二轮新双高第 99 帧核灯被拒，第 100 帧才可确认，三相采样版本均回读 33。首次准备含复位拒绝负例，PL 实际复位计数首轮 1、再开 0。RUN 的 105–125 笔可见退级及心跳。

[真实 Qt + C](qt.txt)用独立设置、localhost 和模拟 PL。点击开启反馈、人工复位、确认灯灭、应用、校准、CH5 和基准，进入 PRECHARGE 再点 END。[Qt 请求及回读](qt_end.json)中 209 为 END，210 为 sample，211 为 status。重开后重新核实供电连续和灯灭，第二次应用后掩码 7。计至第二轮读回，END 1、STOP 0、核灯 2、配置 2，无继电器或使能请求。测试结束主动断开另走既有停机流程。

仅在该离线用例进入 PRECHARGE 时，在进程内临时替换两处台架审核读取函数，随即恢复并检查无许可、STOP 可用。未创建审批文件，协议回复、状态机与核对均未经替换。其他停机及记录路径见 [Qt 模拟传输 5 项](gui.txt)、[双核抢占和错配](pair.txt)、[慢回复调度](scheduler.txt)。首次长流程在表格重建后读到“未知”，测试改为等新状态和同一预期值，整组重跑通过。

## P3-1 旧布局

[修改前](layout_before.txt)与[真实 Qt 复核](layout.txt)。先按 app3 可见成员恢复，再归并别名。无 experiment、manual=False、单独删除 vdc_v 且仍含隐藏 e4.ch5，升级、重连、重启及命名布局恢复均不补回，可以搜索重加。保留 ib_a 原例、明确收藏、排序、新版空列表及首次默认项。全部用独立设置。

## P3-4 供电连续与仅驱动板重上电

[操作卡](../E4_2_ZH.md)和开启反馈时的就近说明区分两条路径。正常停机且 24 V 连续，核对通过后保持连接，重新等 100 帧双高，独立核灯和应用。确知仅驱动板 24 V 曾中断而 AXU5EV 未重启，先断开重连清除历史，再按首次流程处理。[第二个 Qt + C 用例](qt.txt)模拟 STOP 后断开和码 13，启动对仍为 (1,1)，无自动脉冲，人工确认后第二次复位，重新双高及核灯。低电平不能作为重上电证据，同次复发或供电存疑均 STOP 留证停查。

[正常结束提示](idle.png) · [第二轮人工确认](lamp2.png)。截图为 1710 × 1020 离屏实窗，标注条在窗口外。

## P3-5 ABI 错配与握手

[握手实测日志](handshake.txt) · [旧 ABI 提示](abi.png) · [等待超时提示](timeout.png) · [测试源码](../../../../tests/test_e4_handshake.py)

- app6 A53 仅检查公共头。两次稳定读取同一非零 boot 且发布序号不同的 app4 ABI `0x45340003`，第 2 笔返回 `R5_ABI_MISMATCH`。不接受旧载荷。独立 STOP 请求可发送，旧端不能确认时报告 `STOP_UNCONFIRMED`。
- 用 app5 固件源码 `b4d17da11791fe952e33f39401316df386b42719` 编译原版 A53 服务，模拟 app4 R5F 持续发布公共头。旧服务连续 49 次只返回无效帧，Qt 5.116 s 给出检查提示。单独持续未就绪为 5.045 s。两者均未开放功率。此处模拟旧 ABI 头，未运行旧 ARM 二进制。
- E4 总期限取 5 秒，从 TCP 建连开始计，覆盖正常短时等待，单次请求仍限时。等待中可断开。暂时未就绪后启动正确配套可继续，STOP 可用，功率仍受限。5 秒是上位机默认值，现场启动耗时待测。双核提交不一致或丢失的负例与恢复见 [pair.txt](pair.txt)。

## 构建、复核与回退

[Vitis 2026.1 构建](build.txt) · [二次核对](check.txt) · [app6 清单](manifest.json) · [编译单元、启动项及回退校验](package.json) · [桌面入口](desktop.txt)

- `D:/Project/AXU5EV/.runtime/e4/d3` 原硬件、平台、FSBL 和参数复用，未重跑综合或布局布线。[原实现报告](../review13/implementation/README.md)中 WNS 0.230 ns、WHS 0.011 ns、WPWS 4.000 ns。app6 重新编译 R5F 8 个单元、A53 4 个单元，两份 ELF 加载段均检出上述固件提交。清单 SHA256 为 `dfcb30e891d5cd60e2d2a5d755fb9e12fa6fad9feed1715a32b995ab0faf8222`。
- `app6/network/_ide/launch.json` 的 `MBDL4_E4_Unified_Manual` 不自动编程，RPU split，一次系统初始化，A53 FSBL 到 XFsbl_Exit，先 R5F_0 control 后 A53_0 network，两核均停在入口。App `0x45344105`、PL `0x45345003`、ABI `0x45340004`、schema 4、参数指纹与上轮相同。必须分别核对两核提交。桌面原快捷方式的解释器和起始目录实测加载 t11 的 Studio。
- 回退时保持 d3 硬件和平台，切回 app5 的启动项及两份 ELF，使用同级 `D:/Project/AXU5EV/.runtime/e4/app5-studio-90a24b9` 和原解释器、模块参数。勿混用。[修改前校验](app5.txt)及[原清单](../review13/manifest.json)保留。重建后两套清单各 26 个本地文件均逐项核对通过，共用 23 项不变。旧 Studio 归档 65 个文件与展开目录逐字节一致。未改个人设置、原始记录或未提交模型，未做实机回退。

## 定向复查

仓库根执行 `python verification/experiment/e4/review14/verify.py` 即可无网络重放四组归档，校验旧、新清单及逐笔核对结果。下面的主机用例沿用[前轮离线环境](../review13/README.md)的正式参数目录、桌面解释器 `$py` 和已加入 PATH 的 MinGW `$gcc`。旧版 A53 对照需本地已有其 Git 提交。输出选新目录。

```powershell
$env:QT_QPA_PLATFORM = 'offscreen'
$env:QT_SCALE_FACTOR = '1'
$env:PYTHONUTF8 = '1'
$d = 'D:/Project/AXU5EV/.runtime/e4/d3'
& $py tests/test_e4_reopen.py --cc $gcc --profile "$d/package" --output .runtime/e4/replay14
& $py tests/test_e42_stop.py -v
& $py tests/test_e42_flow.py -v Flow.test_end_with_c Flow.test_board_only_restart
& $py tests/test_e42_ui.py -v Interface.test_review_list
& $py tests/test_e4_handshake.py -v
& $py tests/test_e4_studio.py -v E4Studio.test_hold_and_exit E4Studio.test_precharge_end E4Studio.test_ready_end E4Studio.test_run_end E4Studio.test_fault_and_stop_preemption
& $py tests/test_e4_scheduler.py -v
& $py tests/test_e4_pair.py --cc $gcc --profiles .runtime/e4/r13/profiles --output .runtime/e4/replay14pair
& $py scripts/check_a53_ro.py --e4 $d app6
```

构建用[原脚本](../firmware.ps1)在上述源码提交运行，Base 取 `D:/Project/AXU5EV`、Candidate 取 `$d`、Run 为当时尚不存在的 app6，Vitis 指向 `E:/AMDDesignTools/2026.1/Vitis/bin/vitis.bat`。复建必须换新应用目录。

**边界**　[既有对齐负例](../review13/failures/README.md)的 5° / 15° 卸流超时和 45° / −90° 超速仍在。J16 的 11 个输出外部延时、实际脉宽、灯态、触点、断能、保护余量、通信静默及行程余量仍待现场核实。台架审核与现场功率放行均缺，当前无母线准备也须另获授权。
