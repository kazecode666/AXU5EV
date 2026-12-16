# Issue #93 · MBDL4_CONTROL 初版离线验证

本页保留初版记录。当前版本请使用 [R1 操作说明](r1/README.md) 和 [R1 验证及复现命令](r1/RESULTS.md)。

基于 kazecode666/AXU5EV 的 afb21b73f6b3f698154868263ef83fa3d4f34161（PR #94 合并后 main）。本次未修改或构建 PWM_TEST。历史候选和用户原工作区不参与写入。

| 核对项目 | 结果 |
|---|---|
| XSim 2026.1 | PASS。1083 个 P0 槽，含 32 位编号回绕和真实节拍 1024 帧零偏。25 次 P2500 谷底同步采用，逐次对比生产 SVPWM 和三相活动比较值。所有六路出现脉冲，各相双向死区 100 拍 |
| 新增保护验证 | PASS。跳步、STOP、ERRI、ERRU、失锁、CH5 失效、停止提交、禁止自动恢复、运行中拒绝复位、停机手动复位和全局复位 |
| R5 主机网络回环 | 12/12 PASS。含生成 C、相邻命令、延迟采用、拒绝旧 ARM、正负 0.125 A 的 Q24、拒绝 0.31 A、25000 帧超时、行程边界 |
| Studio Windows Qt | 26/26 PASS。真实输出标识、默认取消、实际阶段按钮、旧版本回归 |
| Vivado 2026.1 | PASS。153787 条可布线网络全部完成，0 布线错误。WNS +1.179 ns、WHS +0.010 ns、WPWS +4.000 ns。三类失败端点均为 0。16 路 J16 位置及电平匹配，10 路驱动输出均有非恒定逻辑 |
| Vitis 2026.1 | PASS。应用 0x41585209、启动项 MBDL4_CONTROL_Manual、源码比对、16 KiB IRQ 栈、GEM3 与 PL 中断、XSA 内嵌 BIT 及 LTX 检查。BSP 的 lwIP 和 FSBL 有编译警告 |
| 封装 | PASS。本机 D:/Project/AXU5EV/.runtime/t11_93_drive/MBDL4_CONTROL，仓库与包内脚本分别完成 SHA256 核对。[清单](manifest.json) |
| 实机 | NOT_RUN。未连接 JTAG、下载、测量、上电、运行驱动或电机。R5 实际 IRQ 余量、J16 电平和时序、母线比例、相电流方向、复位脉宽、触点、对齐及运动均待现场确认 |

[仿真摘要](simulation.json) · [去掉重复校准槽后的事件](drive.csv) · [24 个检查点的比较值与最终计数](simulation.log.txt)。最后的停止提交场景在撤销前还有一次已排队的正常装载，逐周期断言同样覆盖。完整原始仿真记录保留在 D:/Project/AXU5EV/.runtime/t11_93_drive/sim2。载波基线沿用 [PR #90](../../issue89/r1/pwm_summary.json)。

首次导出时检查脚本把层次端口与底层驱动一起计数。修正为只统计实际驱动单元后，从同一布线结果重新执行 mc_an706_audit_veto 和 mc_an706_export，未改 RTL 或约束。DRC 无错误或严重警告，保留 DPIP-2、DPOP-3/4、PDCN-1569 和 RTSTAT-10 警告。methodology.rpt 有 11 条 TIMING-18（J16 输出未定义板外延时）、11 条 LUTAR-1（含异步故障和 PWM 清零路径）及 2 条 XDCB-5。不得用内部时序通过推断外部时序，评审需检查异步撤销路径及较小的保持余量。原始报告见交付包，构建日志见 D:/Project/AXU5EV/.runtime/t11_93_drive 下的 b1.log、export.log、fw.log、h6.log、q6.log。

## 复现

在仓库根目录运行，选全新输出目录。构建与校验不调用硬件管理器。实际构建目录是 D:/Project/AXU5EV/.runtime/t11_93_drive/B1/MBDL4_CONTROL。重建后使用新清单保留本次构建的哈希，原提交清单仅对应这一次封装。

~~~powershell
$d='./verification/experiment/issue93/mbdl4'
$env:MC_AN706_PREPROCESS_LIST=(Resolve-Path verification/experiment/issue91/an706_candidate_sources.list).Path
& ./scripts/motor_control_run_rtl.ps1 -Suite an706-mbdl4 -RunDir D:/Project/AXU5EV/.runtime/drive_check/sim
$gcc='C:/ProgramData/MATLAB/SupportPackages/R2026b/3P.instrset/mingw_w64.instrset/bin/gcc.exe'
python tests/test_motor_control_ethernet.py --cc $gcc --output D:/Project/AXU5EV/.runtime/drive_check/host -v
$env:QT_QPA_PLATFORM='windows'
& D:/Project/AXU5EV/.runtime/studio/venv/Scripts/python.exe tests/test_motor_control_studio.py --output D:/Project/AXU5EV/.runtime/drive_check/qt --candidate-root D:/Project/AXU5EV -v
& "$d/build.ps1" D:/Project/AXU5EV/.runtime/drive_check/MBDL4_CONTROL D:/Project/AXU5EV/.runtime/ax03b2/vendor_ps/design_1.bd
& "$d/firmware.ps1" D:/Project/AXU5EV/.runtime/drive_check/MBDL4_CONTROL
python "$d/package.py" D:/Project/AXU5EV/.runtime/drive_check/MBDL4_CONTROL D:/Project/AXU5EV/.runtime/drive_check/bundle
& D:/Project/AXU5EV/.runtime/drive_check/bundle/verify.ps1
~~~
