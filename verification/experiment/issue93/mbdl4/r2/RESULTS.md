# Issue #93 · PR #95 R2 针对性回归

[实机操作说明](README.md) · [测试摘录](tests.txt) · [R1 仿真与时序](../r1/RESULTS.md) · [R1 路径](../r1/paths.txt)

本次只修改 R5 外层保护、网络处理、Studio 和交付脚本。原算法、PI、生成 C、PL、XDC、PWM_TEST 均未改变。R1 已验证的同步装载、死区、角度回放和布线结果沿用，未重复执行。实际 JTAG、实板网络和 IRQ 时延、传感器标定、驱动输出、功率与运动均为 NOT_RUN。

## 固件与主机

主机运行生产 C 和 TCP 服务，PL 寄存器由测试程序模拟。h2.log 三项、h3.log 两项均通过。

- 在已确认的零点两侧，比较原始计数与零点的两个无符号模差，任一小于 110000 count 才在范围内。无需推断 Iq 正负对应的物理方向。正负 109999 count 仍在运行，再走 1 count 触发原因 12，检查驱动请求清零、拒绝在线给定和重新启动。另在对齐完成并暂停后移动到正负边界，清故障后仍不能准备电流模式。反向编码器回卷时对齐触边也停机。测试通过注入计数验证保护分支，不模拟机械动态。
- 正常对齐、暂停、正负 3.14 rad 微调均拒绝，随后正常模式可启动。固件编译时排除人为叠加路径。运行期间拒绝 trace-read，阶段 63 时发 STOP，检查回执、驱动位、原点与对齐失效及后续帧无输出。普通分片 TCP 和记录下载回归通过。

## Studio

q3.log 三项通过。实际 Qt 工作线程与实际 TCP 客户端连接本机模拟对端，脚本控制响应内容与延时。等待和拒绝后都收到控制心跳，暂停成功后切回普通查询。正式运行时拒绝历史下载，微调输入和按钮均禁用。另检查原 SELFTEST 下载中 STOP。

| 场景 | 从请求 STOP 到测试观察结果 | 结果 |
|---|---:|---|
| 在途请求延迟，队列有旧给定 | 346 ms | STOP 先执行，旧给定丢弃 |
| 在途请求逐字节缓慢响应 | 435 ms | 超时关闭连接，STOP 未发出 |
| 在途请求断线 | 94 ms | 停机状态未知，STOP 未发出 |
| STOP 无回执 | 592 ms | 关闭连接并报告未确认 |
| STOP 回执仍有输出 | 276 ms | 关闭连接并报告未确认 |

上表为单次本机回环测量，包含线程调度与事件轮询。350 ms 是单条请求的网络时间预算，不是整机响应上限。服务端断线处理和 25000 帧心跳超时仍保留，不能替代硬件保护。

## 构建与交付

Vitis 2026.1 构建通过，MBDL4_CONTROL_Manual 配套应用 0x4158520b 和 PL 0x41584203。R5 源码一致，IRQ 栈 16384 字节，XSA 内嵌 BIT 一致。BSP 的 lwIP 及 FSBL 编译警告保留。BIT、LTX、XSA 与 R1 归档 SHA256 逐一一致。R1 的 WNS/WHS/WPWS 为 +0.312/+0.010/+4.000 ns，保持余量小，11 条 LUTAR-1 和 11 条 TIMING-18 仍需现场关注。

[本次清单](manifest.json) 共 48 个文件，含 Studio 源码与图标。包内自检和仓库独立清单均通过。包内 Studio 离线创建窗口通过，未建立连接，准备驱动按钮禁用。原始测试记录和 fw.log 位于 D:/Project/AXU5EV/.runtime/r95c。实机使用方法见[操作说明](README.md)。

## 复现范围

在本次 PR 仓库根目录，使用 R1 的 GCC 与 Studio Python，选择全新项目内输出目录。测试脚本参数保留 --cc 或 --candidate-root 及 --output。

- tests/test_motor_control_ethernet.py 使用 -k mbdl4 -k stream_commands_and_trace
- tests/test_motor_control_studio.py 使用 -k mbdl4 -k selftest_widgets_and_stop
- 从已校验的 R1 hardware 复制 ax04b_an706.bit、ltx、xsa、ax04b_build_profile.txt、ax05a_dq_schema.txt 和 reports 到新 MBDL4_CONTROL/hardware。用上级目录 firmware.ps1 指向新 MBDL4_CONTROL，再用 package.py 指定同一工程及全新交付目录。重建使用新清单，不能覆盖历史包。
