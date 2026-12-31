# PR122 R1 · ACK 续发与 Studio 错拍回读

[kazecode666/AXU5EV #122](https://github.com/kazecode666/AXU5EV/pull/122) · 2026-12-31 · `codex/e4-heartbeat-reply-timeout` · 审查基线 `3f50ab9dd2d704776bb79ba96eef819af90013a5`。

**结论**　当 ACK 开窗后 lwIP 在内部续发、网卡暂时拒绝输出时，旧前台可能一直等到下次慢定时器。该路径在原脚本和本机 d6 配置下均可复现，正式代码均通过。#9802 缺当时的报文、窗口、ACK 与驱动进度，仍不能唯一归因。实机、板端抓包、复位、下载、上电及运动均为 **NOT_RUN**。保留[首轮记录和现场复测卡](../README.md)。

| 提交 | 范围 |
|---|---|
| `ae7901f72908a1dfedb86450e78908234f4e22a1` | P1、回调替身、原脚本与本机 d6 配置入口 |
| `60c1b2f57269d277e2844e0a919268985ccd76ed` | Studio 运行许可配套与旧记录显示 |
| `bcfad7820da3371d6b11a3e918e0c8bad1e08e3e` | P2、P3 及 Qt 测试 |

## P1　先复现，再验收

从 PR 注释之间提取的[完整脚本](PR122_ack_repro.py)为 UTF-8 无 BOM、LF、末尾一个 LF，10395 B，SHA256 `0d5b710b7d866123c618330aa68dd5a90c409cd9c72bc821e7b84abeb0bb63bb`。工作区与 Git 中的内容一致。[原始输出与 BSP 文件摘要](ack.txt)保留基线 --check 退出 1、临时 --trial 退出 0、正式 --check 退出 0，以及 d6 前后退出 1/0。仅临时试验使用 --trial。正式验收直接读取检出代码。

| 合成输入 | 基线 done_ms | 临时方案 / 正式版 done_ms | 正式版至 350 ms 应用额外补推 |
|---|---:|---:|---:|
| 2726 或 6022 B，正常，start=260 | 1 | 1 | 0 |
| 两种长度，受阻一次，start=260 | 490 | 2 | 1 |
| 6022 B，受阻一次，start=120 | 130 | 2 | 1 |
| 6022 B，受阻 15 次，start=260 | 600 ms 内未完成 | 16 | 15 |
| 6022 B，持续受阻 | 600 ms 内未完成 | 600 ms 内未完成 | 349 |

初始窗口 1460 B，+1 ms 确认并开窗，每模拟毫秒调用前台 15 次。故障首轮在 350 ms 仍仅 1460 B，unsent=1，应用观察的输出错误和补推均为零。修复后可恢复组逐字节有序、每组只执行一次，尾部 ACK 后 tx_written 和 tx_acked 等于总长。持续受阻仍只有 1460 B。done_ms 衡量合成网卡接受全部负载，超出 350 ms 的观察仅用于定位定时器。PC 单独用生产客户端测试原总时限。

### 本机实现与选择

本机 `d6/platform/dual/psu_cortexa53_0/net/bsp/libsrc/lwip220/src/lwip-2.2.0/src/core`。除原脚本简化 NO_SYS 配置外，[ack_d6.py](ack_d6.py)复用其 harness 和 compare，以 BSP 的 lwipopts.h、xlwipconfig.h 和本机 core、IPv4、ethernet.c 重编。仅使用主机 arch/cc.h 和合成网卡。d6 的 NO_SYS=1、定时器启用、MSS=1460、TCP_SND_BUF/TCP_WND=8192、MEM_ALIGNMENT=64、TCP_SND_QUEUELEN=16×8192/1460。两组配置在修改前后分别逐行一致。未改 BSP。

- tcp_in.c:548–553 完成输入处理后自行调用 tcp_output。tcp_out.c:1373–1378 在 tcp_output_segment 返回非 OK 时保留当前 unsent，置 TF_NAGLEMEMERR 并返回。此处可有不同错误。找不到路由的早退等分支不一定置位。tcp_write 的空间、队列和分配失败也可置位（336、349、809 行）。标志不等于某个错误码。
- 正常窗口不足一般走 output_done 清位（1431 行），需要立即空 ACK 时有直接返回分支。没有待发段或只有 unacked 不触发补推。tcp.c:1423–1434 慢定时器轮询能再尝试输出，解释了两种起始相位的差异。
- [NetService](../../../../../firmware/r5/ethernet/eth_platform.c)只在当前 peer 有待发段、标志置位且尚未安排补推时记下当前毫秒，复用原 retry_output。跨毫秒再用 push_output，已排空即撤销。保留实际错误计数。首次内部受阻不会虚增应用 ERR_MEM。15 次受阻中只有随后的 14 次由应用看到。原 COPY 游标、重传职责、STOP 和断连快照不变。
- [回调测试](../../../../../tests/e4_link.c)另测正常窗口等待、只有未确认字节、写失败保留游标、前台直接 ERR_MEM、同毫秒重复轮询、UINT32_MAX 回绕、栈自行排空、STOP 插队、跨回复 ACK、断开和替换会话。旧会话快照保留，未重写已 COPY 负载。

## P2 与 P3　界面回读

[Qt 前后对照、操作回归及保护](studio.txt) · [测试源](../../../../../tests/test_e4_studio.py)。在修改 Studio 之前用同样的两个新用例捕获两处原始断言失败。

- **P2**　采样仍在 RUN 9，最新心跳已到 STOPPING 10。原页显示“本轮可用”和旧对齐成功。现在以独立有效的控制回读为准，停机中显示“当前不可用”。仅在短心跳缺峰值时，从当前连接中独立新鲜、标定版本与切角状态匹配的 sample 取峰值和保持末/降流末计数、位置、速度。显示副本以控制字段优先。沿用断开及连接时清空 latest、客户端核对双启动号和 350 ms 有效期。测试覆盖错拍、标志、切角前后、过期、完整状态优先和实际换连接。
- **P3**　退出 122500、告警拍 123500、当前采样 124000。旧显示仅有阈值。现在同拍实测优先，其次按退出事件和告警拍精确查有符号峰值。控制回读缺峰值时，仅从同标定版本、同 exit_sample 和 break_sample 的有效采样取表。先到心跳立即告警，后到采样随原刷新补成 1.6 mm/s，反向次序验证 −1.8 mm/s。无匹配不借用当前速度。事件沿用原去重，新的 PWM 上升沿清除实时提示。核对实时页、位置页及历史标记同拍且无重复。未改动线长或新增查询。
- [混合回环](mixed.json)实际主机编译双核与生产客户端，等效 600 s、墙钟 33.095 s，心跳 7500、sample 6000、诊断 600，14100/14100 完成，0 超时。IRQ 心跳及采样最大间隔 83 / 103 ms。零速 838 B、速度给定 843 B、PTP 1078 B，完整 status 2596 B。单独核对失联 5000 拍、断开撤权无重放、无读操作续期和 Trace 期间 STOP 抢占后 256 条仍连续。

**保留失败记录**　补充 Qt 组首次运行 3/4。test_hold_and_exit 在 CLEAR 后未观察到 ARM。该次本机记录 18:34:42.267 提交，.562 显示“许可状态待核实”，.587 才交付 CLEAR 已接受。无法仅据此区分反馈过期或其他使许可失效的条件。未改许可、时限或用例。独立复跑通过，同顺序整组复跑 4/4。两次模拟操作心跳最大发送间隔 375.265 / 311.326 ms，与单笔请求超时是不同指标。保留离线窗口调度波动这一限制。

## d6 配套及回退

[构建与入口](build.txt) · [新清单](manifest.json) · [72feabb 清单](../manifest.json)。Vitis 2026.1，d6、e4_04（1.185）、package23、原 PL、schema 9 及 ABI 不变。核对 Auto / Manual、BIT、FSBL、导入单元 4+8 和两个 ELF 的载入段。双核标识均为 `ae7901f`。参数指纹 `b1341ecd022728707d3b52e715b5356ec6d7b4dd8d30680211df000d62bfc6ba`。相对 `D:/Project/AXU5EV/.runtime/e4/d6` 的位置如下。

- 当前 `app23/network/build/network.elf` 和 `app23/control/build/control.elf`，启动项 `app23/network/_ide/launch.json`。桌面入口仍从 t11 导入。未启动板端程序。
- 首轮原工作区整体保留在 `app23.72feabb`。关闭 IDE 并保留当时的 app23 后，整套恢复为 app23，配 d6 同级 `app23-studio-3f50ab9/Motor Control Studio app23 72feabb.lnk`。162 个脚本文件与基线逐字节一致。按两入口的实际解释器和目录交叉验证四组身份、状态及 STOP，错配两组本地拒绝 PREPARE。
- 本版、72feabb、f8252c0、app22 各 26/26 清单重读通过。本版与 72feabb 只有两 ELF 哈希变化。原 app23.f8252c0 与 .ide 副本、app22、e4_03、原 package 和旧 Studio 入口均保留。

## 核心复核命令

仓库根目录，使用 Studio Python 3.14、MinGW GCC（已在 PATH）、PowerShell。输出目录选未使用的本地路径。基线检出时从正文提取同一脚本，先 --check，再 --trial。正式验收只跑 --check。按本机禁止批量删除的要求，运行原脚本时由本地 sitecustomize 把 tempfile.TemporaryDirectory 的 delete 设为 False，保留临时产物，不修改脚本、测试条件或断言。

```powershell
$bsp = "D:/Project/AXU5EV/.runtime/e4/d6/platform/dual/psu_cortexa53_0/net/bsp"
$lwip = "$bsp/libsrc/lwip220/src/lwip-2.2.0"
$base = "verification/experiment/e4/review122"
$r1 = "$base/r1"
$env:PYTHONPATH = "tests;."
$env:E4_PACKAGE = "D:/Project/AXU5EV/.runtime/e4/d6/package23"
$env:QT_QPA_PLATFORM = "offscreen"
python "$r1/PR122_ack_repro.py" --repo . --lwip $lwip --check
python "$r1/ack_d6.py" $bsp
python -m unittest -v test_e4_link test_e4_fragments
python -c "from test_e4_fragments import Fragments; Fragments().exercise(6022, [(.001,1460),(.5,4562)], TimeoutError)"
python -m unittest -v test_e4_studio.E4Studio.test_alignment_heartbeat_phase test_e4_studio.E4Studio.test_short_exit_warning test_e4_studio.E4Studio.test_short_heartbeat_evidence test_e4_studio.E4Studio.test_exit_warning_and_pwm
python -m unittest -v test_e4_studio.E4Studio.test_stop_after_fragment test_e4_studio.E4Studio.test_disconnect_history test_e4_studio.E4Studio.test_fault_and_stop_preemption test_e4_studio.E4Studio.test_hold_and_exit
python -m unittest -v test_e4_studio.E4Studio.test_hold_and_exit
python tests/test_e4_control.py --params $env:E4_PACKAGE --output .runtime/r1-control --cases lost trip-stop warnings warning-trip
python "$base/mixed.py" .runtime/r1-load 600
$dll = (Get-ChildItem .runtime/r1-load -Recurse -Filter motor_control_3.dll).FullName
python "$base/owner.py" $dll owner
python "$base/owner.py" $dll trace
python scripts/e4_params.py verify $env:E4_PACKAGE
```

构建使用原有 `verification/experiment/e4/firmware.ps1 -Base D:/Project/AXU5EV -Candidate D:/Project/AXU5EV/.runtime/e4/d6 -Run app23 -Vitis E:/AMDDesignTools/2026.1/Vitis/bin/vitis.bat`，须先保留旧工作区。两组快捷方式工作目录分别调用 `python <首轮目录>/pairing.py <72feabb夹具目录> <ae7901f夹具目录>`，仅本机主机 DLL 与替身连接。
