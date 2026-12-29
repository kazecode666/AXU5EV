# PR #115 · d5/app16 验证记录

[操作卡](CARD.md) · [交付清单](manifest.json) · [PL 与 XSim](pl/README.md) · [R5F / 双核回环](CONTROL.md) · [真实 Qt 控件与截图](ui/README.md) · [任务书](https://github.com/kazecode666/AXU5EV/pull/115)

本地工作树 `C:/Users/lww/.codex/worktrees/t11/AXU5EV`，分支 `codex/e4-polarity-control-modes`。下文 `e4/` 指 `D:/Project/AXU5EV/.runtime/e4/`。工程为 Vitis 2026.1 `e4/d5/app16`。保留主工作树原先三份修改过的 SLX、实验记录和旧包。所有实验回环只连接本机 127.0.0.1。

## 配套身份与构建

| 项目 | 核对 |
|---|---|
| 双核固件 | `2503e940db4b74a96966135b581ac57afabb230a`，`mbdl4-e4-unified-3`，App `0x45344107`，schema 7，ABI `0x45340007`。两核编译命令和 ELF 中都必须是该 SHA。后续 Studio、测试或文档提交不改变固件身份。 |
| PL | RTL `4636aa56769f2e58bdc0c4f0aad27288a48ac32e`，接口 `0x45345005`，参数标识 1120944208。`e4/d5/hardware/ax04b_an706.{bit,xsa,ltx}`，XSA 内 BIT、工作区 BIT 与输出一致。 |
| 参数 | `160c997c53cd8f60104f814f7cdc65dc1dc892d6533516b89693e9e629d9f999`。MATLAB R2026b 导出的 `.runtime/pr115/matlab/params.json` 与 Python 生成的 d5 package 参数 JSON 解析后 80 项全等。与 d4 比只有 `phase_sign` 以及新增 `u_test_limit`、`u_test_q24` 的差异。 |
| 复用 | [参数入口](../../../../scripts/e4_params.py)仅对原极性声明还原后校验旧 seal，其余逐字节核对。实验模型 1.175 ERT、T10 ADC 和 T06 算法子模块保持原件。新的手写连接替代原顶层，原 DUT 只作 XSim 对照。未手改生成 C/SV，未重新保存模型。 |
| 实现 | 复用 d5 综合检查点，新建 `impl_2`。155,892 条网络全部布通。布线后 WNS/WHS/WPWS 为 +0.093/+0.010/+4.000 ns，无失败端点。J15/J16 共 41 个引脚核对通过。余量较小，11 路 J16 输出无板外延时值。DRC、异步复位及 ADC 独立综合中一次原因未明的 `Common 17-354` 写入报错见 [PL 记录](pl/README.md)。DCP 后续读写、实现与导出均通过。 |
| Vitis | 2026.1 从 d5 XSA 导出 `platform/dual/export/dual/dual.xpfm` 和 FSBL。两核导入文件逐字节核对，R5F 8 个编译单元、入口 `0x3c`，A53 4 个编译单元、入口 `0x10000000`。两核 ELF、加载区域、启动文件及 26 项 SHA-256 核对通过。 |

### 启动项和日志

`network/_ide/launch.json` 中 `MBDL4_E4_Unified_Auto` 配置本版 BIT，`MBDL4_E4_Unified_Manual` 跳过 PL 配置。两者的设备选择与 d4 对应项相同，使用 d5 的 `platform/dual/export/dual/sw/boot/fsbl.elf` 和 app16 的 `control/build/control.elf`、`network/build/network.elf`。检查的是文件和配置，未启动调试会话。配套清单 SHA-256 为 `0731dec9e648ae1c5401534467250d343f968875faf24a5a4e24ad3faa7e5918`。

本机 `e4/d5/app16_build.log` 中有 13 条编译警告，涉及 9 个厂商平台文件。包括 `xemacps_g.c` 初始化缺项、`xbasic_types.h` 弃用提示、`xtopology_g.c` 类型转换、`xemacpsif_physpeed.c` 未用函数和 `psu_init.c` 宏重定义。逐文件与 d4 对照，内容相同。应用编译阶段未见新增警告。

## 控制路径与开销

R5F 每拍先处理保护、控制及 COMMIT、ACK，再按 `(sample_id >> 2) & 511` 写一个 PS 帧。采样号步长 500，移位后步长 125 与 512 互素。IRQ 没有增加 82 字诊断读取、循环扫环或网络发送。新增的是一次触发条件判断、匹配时锁存身份和 PS 帧扩展。按两版[结构体](../../../../firmware/r5/motor_control/ax04b/ax05a_online.h)在本机 C 编译器检查，单帧 176 → 232 B，即每拍多写 56 B，10 kHz 对应约 560 kB/s 的载荷增量。PS 静态历史 704 → 118,784 B，Trace 联合体中样本数组 131,072 → 145,408 B，点数不变。R5F ELF 的 `ps_history` 符号大小为 `0x1d000`，与 118,784 B 一致。字节数是结构大小，不是执行耗时。

61 个中断与 ERT 场景通过。五模式连续 70,703 次中断、70,703 次 ACK、69,442 次 COMMIT，停机/禁止阶段不要求每拍提交。另有 57,050 帧双核连续回环和 740 次模式请求。7 个满窗各 256 条，现场采集余量和电机跟踪均待确认。前台历史读取按一槽一轮让出控制权，超过约 51.2 ms 的历史覆盖范围仍可能丢槽，丢失如实计数。未增加实时性专项测试。

## 记录、兼容与恢复

- [记录测试](../../../../tests/test_e44_recording.py)覆盖负增益后的 PC & Trace 回读、V 与 A 列分离、中文名、ADC 可选列、真实缺口在回放及对比均断线、传输序号异常、部分文件、重连恢复与原始文件缺失。首故障按启动代号、采样号和有效组取值。驱动优先停机，已有记录可后取。
- `.runtime/pr115/post-2503.log` 中 CH5、趋势、短窗、握手及旧版回退 54 例通过。`.runtime/pr115/5-1-check.log` 对本次增补涉及的统计、标记、打包和输入复查 39 例通过，两组范围有重叠。混用 app15 ABI 6 与 app16 返回不兼容。完整旧双核按 `4601fd7` 原始源文件与 d4 包重编主机回环，可读旧极性，禁用运行并确认 STOP。
- [旧实录只读复查](../../../../tests/test_e44_field_replay.py)从 `D:/Project/AXU5EV_Experiments/03_驱动与 PWM` 读取。两份 `experiment.json` 的 boot、net_boot 和固件相同。`…140518…001/trend.csv` 共 22,808 点、58 页、采样号回绕 3 次。按单调的 PL tick 定位，`…142617…002/trace.ndjson` 有 52 点，漏 5 点，首末 tick 为 115306975000 和 115307255000，跨度 5.6 ms。旧版“PC 计时 856.39 s”包括等待，不能当作短窗跨度。相电流按原字段与原有效位读取，未再次反号。
- 旧短窗在采样号 2940791408 结束，首故障 2940791908 不在窗内。PC 相邻两点 tick 为 115301095000 与 115307960000。后一点显示“相电流超限”，悬停含旧版峰值 1.51273 A 和 1.5 A 门限，无相别。未给缺失故障拍补 tick 或向 PC 曲线加点。多选打包包含两份原件和各自的清单，4 项 SHA-256 与原件一致。源 CSV、NDJSON 的 SHA-256 仍为 `5b1a46cb839e8869fdce6959d6368259f605a4a8a4ddd575b2f29885ca8c034d` 和 `256a946a2eb8370e33bc690ca0d85530a7a8a6dc68904080253db6771c925d82`。日志 `.runtime/pr115/oldV2.log`，本地压缩包 `.runtime/e4/review115/replay/608513b47169436ebb0f596d1b2dc7f6/E4-4A.zip`。
- CH5 只迁移本机待下发提案的 profile。来源 app11、三点、量程、测量链、来源文件、拟合及独立复核不改。原件副本 `e4/app15-studio-4601fd7/P3.json`，SHA-256 `aa099aba24c79cbc832bc6cc6e439997e829df355132c4e65539dfa69f6af749`。提案只读验证与 Qt 模拟写入为离线结果，实际 CH5 下发、母线换算与三相零偏回读 `NOT_RUN`。本机 `D:/Project/AXU5EV_Experiments/CH5标定/待下发/P3.json` 已更新，新目标提案 SHA-256 `ebb60788bccaff336eecbeaa81747bb35067916453c8756188f513a6b6b5b9ad`。
- [回退清单](../review114d/manifest.json)中 25/26 个文件与当前 d4 原始哈希完全一致。唯一差异是原工作区 `app15/network/_ide/launch.json`，现值 `648881a4d860fcd19fc102184b06f34e9ad238a8ec1cd4bfdf6626ab4da05915`。核实 Auto/Manual 的 BIT、FSBL、两核及设备选择，统一路径分隔符并还原未启用的 PSU init 脚本空字段后，另存 `e4/app15-studio-4601fd7/launch.original.json`，SHA-256 与 #114 清单一致。未写入原工作区。回退须整套切换，具体见操作卡。

## 桌面与实际操作

- Windows 桌面 `Motor Control Studio.lnk` 指向 `D:/Project/AXU5EV/.runtime/studio/venv/Scripts/python.exe -m scripts.motor_control_studio`。工作目录和 `window.py`、`motor_control_client.py` 实际导入路径均为 t11。重新从快捷方式启动，窗口可响应，未建立设备连接。旧快捷方式在 `e4/app15-studio-4601fd7` 目录内，旧代码、三相正增益及旧参数指纹独立加载。
- [五模式](ui/README.md)基于本机 Qt 控件、真实双核 C 逻辑、模拟寄存器与负载。`.runtime/pr115/5-1-qt1.log` 记录五模式连续调试、正常与故障短窗。`5-1-ready.log` 记录 CH5 原三点直接复用、取消、先确认行程、切换趋势和错误回读。原系数只写一次，G24 故意加一时拒绝保存。输入 ±111 mm 保持及撤销用 [Qt 协议替身](../../../../tests/test_e4_studio.py) 单独核对。迁移后直接复制本机待下发文件到隔离测试目录，重跑四种情形通过，文件哈希未变。见 `.runtime/pr115/p3-app16-live-copy.log`。第 5.1 节只涉及 Studio 与证据。

## 复查入口

[离线构建命令](../../../../simulation/MotorControl/README.md) · [控制与回环命令](CONTROL.md) · [RTL 验证](pl/README.md) · [UI 验证](ui/README.md)。大包、原始记录和厂商文档不入库。

在 t11 用本机既有 Studio 虚拟环境复核 UI，测试写入独立 `.runtime` 子目录。下列可选实录测试需要本机两份旧记录。

```powershell
$py = 'D:/Project/AXU5EV/.runtime/studio/venv/Scripts/python.exe'
$env:PYTHONUTF8 = '1'
$env:PYTHONPATH = 'tests'
$env:QT_QPA_PLATFORM = 'offscreen'
$env:E4_PACKAGE = 'D:/Project/AXU5EV/.runtime/e4/d5/package'
$env:E4_TEST_PENDING = 'D:/Project/AXU5EV_Experiments/CH5标定/待下发/P3.json'
& $py tests/test_e42_flow.py Flow.test_app16_delivery Flow.test_voltage_fault_trace Flow.test_five_modes
& $py -m unittest test_e44_recording test_e42_recording test_e44_markers test_e44_bundle test_e42_ui.Interface.test_edit_setpoints
$env:E44_FIELD_DIR = 'D:/Project/AXU5EV_Experiments/03_驱动与 PWM'
& $py -m unittest test_e44_field_replay
```

`NOT_RUN`　连接板卡、网口实机通信、JTAG、上电与实际 PWM，驱动板触点/相序/电流方向、Udc、保护动作、电机响应及稳定性、实际实时开销、参数实测。当前没有硬件放行。
