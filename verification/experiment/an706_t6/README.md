# AN706 T6 无功率候选离线验收

构建基线为合并 PR #78 后的 main 04039c5014383af3f9bd0cefe0bd5e817d96848d。两套工程使用 AXU5EVB-E 的 xczu5ev-sfvc784-2-i 以及原厂 PS 预置。数据和保护结论从本轮候选的实际报告提取。[R3 技术复审](https://github.com/kazecode666/AXU5EV/pull/78#pullrequestreview-6214759779) · [中文实验操作说明](../../../firmware/r5/motor_control/FIRST_BOARD_AN706_ZH.md)

## 实现和出件

| 候选 | WNS (ns) | WHS (ns) | WPWS (ns) | LUT / FF / BRAM tile / DSP | 已布线网络 |
| --- | ---: | ---: | ---: | --- | ---: |
| 独立采集 R03 | +1.049 | +0.013 | +9.458 | 2591 / 5274 / 21.5 / 0 | 7161 |
| 完整控制 R01 | +0.770 | +0.010 | +4.000 | 78884 / 95193 / 44.5 / 453 | 153776 |

两套 TNS、THS、TPWS 及布线错误为 0。

独立采集使用 2048 深度、四探针、50 MHz 名义时钟的原生 ILA，配套 PS 初始化取自其 XSA。J16 全部 11 路控制端由网表常量驱动。完整控制使用 8192 深度的实时/PWM ILA，组合观测 50 MHz 域事件与 100 MHz PWM 数据。十路禁止输出的布线后 OBUF 输入为预期的 GND/VCC，共享反馈请求继续由原无功率逻辑处理。J15 的 25 个引脚与约束表一致，完整候选的 16 个 J16 引脚均经布线报告比对。

两套设计的内部无时钟和无约束端点均为 0。仅独立异步端口及完整候选共享缓冲请求端按实际接口语义列于 [结果](results.json)。CDC-15 警告来自 Vivado 生成的调试 Hub FIFO，bus skew 通过。完整候选用原 AN706 布线策略，约束、控制与保护源继续沿用 T4。[STA、DRC、CDC、资源、功率硬禁止报告](routed_reports.zip)

DRC 无 Error 或 Critical Warning。完整候选保留原生成核的 DSP 流水线建议、调试 IP 警告，以及方法学报告中共享反馈请求端口的 TIMING-18 和 PWM 组合 veto 驱动异步清除的 LUTAR-1。检查 PS 撤销到 PWM 清除路径的恢复时序，最小余量 +3.334 ns。物理输出的硬禁止在两套布线后网表单独核查。

独立采集先前尝试保存在本地 AN706_CAPTURE_R02。初次检查要求报表频率为整数 50000000 Hz，随后按现有 PS 预置识别报表实值 49999500 Hz。输出 R03 保留名义 50 MHz 预置和每 5000 槽启动一次转换的节拍。R03 XSA 的复位极性读回均为低有效。

## R5F 与启动

低 DDR 的 Trace 位于 0x2057f8，大小 126,976 B。IRQ 栈为 16,384 B，本次编译器记录中帧 IRQ 自身用栈 1,112 B，检查的最深调用链保守上界 2,024 B。

Vitis 平台从完整候选的带 bit XSA 构建 A53 FSBL 与 R5 standalone BSP，链接 Cortex-R5 hard-float ELF 和 map。检查了 ELF 段地址、ATCM 向量、低 DDR 的代码、数据、DMA、Trace、堆栈和保留范围。独立 ELF 加载校验与配套启动配置均以已构建文件为输入。静态栈审计包含异常汇编入栈、GIC、配置的两个回调及其直接调用链。断言异常分支和实测高水位独立标识。

首次 Vitis 构建在较长的 Windows 目录生成 A53 `translation_table.S.obj.d` 时失败，保留 `vitis_complete.log` 和未完成工作区。完成的 Vivado 工程继续留在原目录。交付目录 `.runtime/an706_control/R01` 使用从该工程导出的同一组三件套，经 SHA-256 核对后在新目录构建固件。两套 LTX 均从各自的 routed DCP 重新导出核对，回读文件与交付文件逐字节一致。

准备入口验证 XSA 内嵌 bit 的字节内容、LTX 探针与导出的平台/启动项，并生成 XSDB 命令过程。离线 Tcl 测试核对载入脚本时只定义过程，以及在显式调用后的选择、PS 初始化、bit 和 PS–PL 初始化顺序。现场 R5 继续运行由操作者确认。

### PR #79 R1 文件错配回归

默认校验以已验收清单为基准。11 个磁盘文件和 A 从 XSA 提取的 PS 初始化均逐字节计算 SHA-256，覆盖两套 bit、LTX、XSA 及 B 的 ELF、map、FSBL、PS 初始化、Vitis 启动项。同时校验已审查报告压缩包的 SHA-256，将两套本地报告与归档中的 31 份条目比较，唯一排除的是本机 `Host` 表头。文件匹配且通过结构检查后才生成启动脚本。新生成或改写路径的 Vitis 文件可能有不同的 SHA-256，须按新候选复审。[已验收清单](results.json) · [R1 审查意见](https://github.com/kazecode666/AXU5EV/pull/79#pullrequestreview-6216522417)

离线回归 6/6。已验收原件通过，待审查模式只生成清单，另四种错配均拒绝且没有输出启动文件。错配包括 bit 单字节改变、保持原探针映射仅换 UUID 的 LTX、AN9238 REAL R03 的有效 A53 FSBL，以及改动的完整候选 STA 报告。原工程、原有哈希和验收结果沿用 R1 审查基础。

Windows Studio 的 SELFTEST/REAL 实验准备回归通过。实际 Qt 页面仍提供两项旧候选，并显示 AN706 应使用独立启动脚本。现场 XSDB 和 ILA 操作继续列为 `NOT_RUN`。

```powershell
$capture = '.runtime/adc/AN706_CAPTURE_R03'
$control = '.runtime/an706_control/R01'
$oldFsbl = '.runtime/experiment/final/GEM3_Control_REAL_IO_R03/vitis/ax04b_platform/export/ax04b_platform/sw/boot/fsbl.elf'
$scratch = ".runtime/an706_checker_test_$(Get-Date -Format yyyyMMdd_HHmmss)"
python verification/experiment/an706_t6/check_bundle_regression.py --capture $capture --control $control --other-fsbl $oldFsbl --output $scratch
```

## 数字回归

- AD7606 独立 XSim 3,131,711 项检查、28 次决策，最晚成功 5.42 µs（P271）。[采集逐帧记录](capture_frames.csv)
- 独立工程采集封装 XSim 包含完整 30 ms 上电等待，连续通过 8 槽、64 个不同位置的锁存字、5000 tick 槽间距、编号和计数，以及 J16 全程规定常量。[候选封装仿真](an706_capture_candidate_tb.sv)
- 完整链 XSim 2,041,152 项检查、82 槽，含失效、故障、STOP、在途撤销及截止。长回归 12,865,304 项检查、512 相邻有效槽，每槽均有同帧 FOC 和内部 PWM 采用。[联合链记录（与 T5 导出逐字节相同）](../an706_t5/chain_timing.csv) · [512 槽事件](continuous_timing.csv.gz)
- 50/100 MHz 名义时钟、P0→P2500 的 50 µs、10 kHz 槽节拍及 P300 IRQ→P4984 提交窗口沿用。93.68 µs 为预算。采样身份及同帧捕获方法见 [T4 时序](../../../coordination/reports/ax03c_an706_t4_r1.md)。
- GEM3 C 主机回环 7/7。Windows Qt 100% 全量 16/16，125% 的 AN706 专项流程通过。覆盖取消前后事件顺序、提交后计数重置、再次 Apply 与版本未知时锁定 Apply。正常标定仍核对 1024 帧。绑定版本未知时，先从最新生效读回同步三相零偏，保留增益草稿。[先提交再取消](an706-abort-after-commit.png) · [结果未知时锁定 Apply](an706-abort-sync-required.png)
- 使用基线标定面板运行同一新增回归时，等待「标定结果已生效」超时；T6 面板通过相同断言及后续 Apply 回读。

实板、实际 ADC 五路增益和精度、物理 QEP、现场初始化及 IRQ 截止实测均为 NOT_RUN。完整控制候选与独立采集的 bit、LTX、XSA 以及匹配的 ELF、FSBL、PS 初始化保存在中文指南列出的本机目录。旧 AN9238、QEP Debug 和历史实验记录继续使用各自目录。

## 离线重建

用 Vivado 和 Vitis 2026.1，从仓库根目录执行。`$vendorBd` 指向现有 AXU5EVB-E 原厂 PS 预置 BD，`$capture`、`$control`、`$verification` 指向新的本地输出目录。Windows 上为 `$control` 选择较短的绝对路径。请从对应 T6 源码运行。

```powershell
vivado -mode batch -source hardware/axu5ev/an706/build_capture_candidate.tcl -tclargs "$capture/hardware" $vendorBd
$env:MC_AUTO = '1'
$env:MC_PWM = '1'
$env:MC_ENCODER = '1'
$env:MC_AX04B = 'AN706'
$env:MC_AX05A = '1'
vivado -mode batch -source hardware/axu5ev/motor_control/build.tcl -tclargs "$control/hardware" an706_candidate $vendorBd
$env:MOTOR_CONTROL_CONFIG = (Resolve-Path firmware/r5/motor_control/build_config.gem3.an706.json).Path
$env:MOTOR_CONTROL_AN706_CANDIDATE = $control
vitis -s scripts/motor_control_build.py
python scripts/check_an706_candidates.py --capture $capture --control $control --output $verification --record-unreviewed
```

重建后的结构检查收据为 `AN706_UNREVIEWED_MANIFEST_WRITTEN`，输出目录仅包含新的 `candidates.json`。它用于提交新候选审查，仓库已验收清单继续用于默认启动校验。
