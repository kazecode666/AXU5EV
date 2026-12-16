# PR #95 R1 · MBDL4_CONTROL 三闭环离线验证

[操作说明](README.md) · [日志摘录](simulation.log.txt) · [六组原始参考](windows.hex.txt) · [逐槽事件](drive.csv) · [XSim 摘要](simulation.json)

## 生成 C 到六路 PWM

- R5 主机网络回环 12/12，Windows Qt 26/26。测试使用生成 C 与模拟寄存器，验证普通电流启动被拒绝、逐级回读、完整对齐、撤销驱动保留计数、切换电流 → 速度 → 位置、位置稳定等待和在线给定。复核 ±0.125 A、拒绝 0.31 A、正反向 ±110 mm 外向限速和 ±120 mm 停机。STOP 后模拟位移 1500 count，恢复计数没有恢复行程确认。重新确认后中断对齐，覆盖反馈丢失和断线处理函数。普通轮询未延长 25000 帧超时。实际 lwIP 网线断开、重连和中断余量 NOT_RUN。
- 两次独立会话的计数起点为 7500 和 0xffffffc0，分别正向和反向。斜坡时原始计数增加 128，第二组跨 32 位回卷。XSim 对各 42984 条启用 PWM 的参考逐帧调用生成的编码器角和控制角 HDL。参考按有符号差值模 30000 直接算 Q32，固定角 42000 条，正常角 984 条。对齐点保持时退出固定角的环形误差不超过 2 LSB。未施加手工补角。
- R5 在 0x58 低 7 位为 0x3f、当前目标已采用、位置速度有效时累计对齐帧。首次请求要到谷底才出波，随后在 IRQ 读回。核对原模型状态 1–4、DONE 上升和下一帧采用的版本。暂停只在采样后 P300–4400 接受，读回驱动关闭且共享缓冲仍开。就绪、反馈和阶段检查不能替代电机实际运动或传感器验证。
- 生产链 XSim 使用独立 ADC 和 QEP 激励，完成 1024 点零偏。取正向记录中从 5000、20000、41998、42138、42160、42979 开始的各 5 条有效载荷，覆盖升流、保持、降流转正常角、正负电流、速度、位置。每行 7 个 32 位字，高位是标志，低位是 Id。省略未使能间隙，重新分配 AXI 帧号与版本。该段使用等效的 27000−26872 计数差。完整逐帧角度回放与分段 FOC/PWM 回放分开，未声称运行了连续 4.2 s 的全链 RTL 或机电联合仿真。
- 1083 槽，25 次谷底三相同步装载，包含停止提交前的一次已排队装载。周期 5000 个 50 MHz 时钟，沿用 [PR #90 载波证据](../../../issue89/r1/pwm_summary.json)。6 次首脉冲均在谷底后第 100 个 100 MHz 时钟出现，三相同时起动，各相双向死区均 1 µs。场景 0 拒绝跳步，1–6 分别为暂停、3 ns ERRI、ERRU、失锁、CH5 失效和停止提交。撤销时允许截断最后一脉冲，不等下个谷底。复位中 STOP 立即终止低脉冲，解除故障不会自启。RTL 的短脉冲结果不代表实板最短可捕获脉宽。
- 原始目录 D:/Project/AXU5EV/.runtime/r95b，h9.log、q6.log、replay8、sim4。host9 与回放输入逐字节相同。校验值见日志摘录。

## 布线与成套构建

[布线报告摘录](paths.txt) · [成套 SHA256](manifest.json)。Vivado 2026.1 完成 153879 条网络布线，错误 0。WNS +0.312 ns、WHS +0.010 ns、WPWS +4.000 ns，各类失败端点 0。最紧恢复路径为 reset_left_reg[3] 到 auto_release_reg[0]/CLR。最紧保持路径在原 SVPWM 除法 d79_p_reg[4] 到 d80_p_reg[4]，余量很小。16 个 J16 引脚匹配，10 路输出驱动非恒定。

| 到 PWM 域 auto_release 异步清零端的起点 | 恢复余量 ns | 移除余量 ns |
|---|---:|---:|
| CONTROL 地址 | 2.838 | 5.895 |
| IO 地址 | 2.834 | 5.898 |
| STOP / 暂停数据 | 2.552 | 6.055 |
| 关闭缓冲数据 | 2.471 | 6.095 |
| 复位计数器各位最小值 | 0.312 | 4.515 |

异步禁止后由两级 PWM 下降沿同步恢复，重新等待谷底与死区。上表是内部时序余量，不能推算板外关断时间。总线偏斜最小余量 9.622 ns。CDC-15 的 4 项均在 dbg_hub。未修改 XDC。已有 ADC BUSY、QEP 和故障输入共六路异步输入例外，内部无未约束端点。

对照 T11_MOTOR、MBDL4 初版和 R1，LUTAR-1 均 11 项，含调试核 5 项和控制逻辑 6 项。组合逻辑驱动异步清零存在毛刺风险，静态时序和 RTL 仿真不能排除现场干扰。TIMING-18 分别为 1、11、11，初版新增六路 PWM、PWM_EN、RELCON、ENCON 和 F_Reset，R1 无新增。输出报告的 inf 表示缺少板外要求，不能解读为时序合格。保留 XDCB-5 和 DRC 流水线、LUT、未布线负载警告，未设虚构延时。

Vitis 2026.1 R5 应用 0x4158520a，PL 0x41584203。MBDL4_CONTROL_Manual、16 KiB IRQ 栈、源码、FSBL、XSA 内嵌 BIT 和 LTX 检查通过。保留 BSP lwIP 与 FSBL 编译警告。工程 D:/Project/AXU5EV/.runtime/r95b/MBDL4_CONTROL，交付目录同级 bundle。包内自检、仓库清单独立核对均通过，共 28 个文件。板上驱动、物理对齐、测量、上电及运动全部 NOT_RUN。

## 复现

在仓库根目录运行，选全新输出目录。构建与校验不调用硬件管理器。实际构建目录是 D:/Project/AXU5EV/.runtime/r95b/MBDL4_CONTROL。重建后使用新清单保留本次构建的哈希，原提交清单仅对应这一次封装。

~~~powershell
$d='./verification/experiment/issue93/mbdl4'
$env:MC_AN706_PREPROCESS_LIST=(Resolve-Path verification/experiment/issue91/an706_candidate_sources.list).Path
& ./scripts/motor_control_run_rtl.ps1 -Suite an706-mbdl4 -RunDir D:/Project/AXU5EV/.runtime/drive_check/sim
$gcc='C:/ProgramData/MATLAB/SupportPackages/R2026b/3P.instrset/mingw_w64.instrset/bin/gcc.exe'
python tests/test_motor_control_ethernet.py --cc $gcc --output D:/Project/AXU5EV/.runtime/drive_check/host -v
$run='D:/Project/AXU5EV/.runtime/drive_check'
& "$d/replay.ps1" "$run/host" "$run/replay"
& ./scripts/motor_control_run_rtl.ps1 -Suite an706-mbdl4 -RunDir "$run/replay_pwm" -Vectors "$run/host/windows.hex"
$env:QT_QPA_PLATFORM='windows'
& D:/Project/AXU5EV/.runtime/studio/venv/Scripts/python.exe tests/test_motor_control_studio.py --output D:/Project/AXU5EV/.runtime/drive_check/qt --candidate-root D:/Project/AXU5EV -v
& "$d/build.ps1" D:/Project/AXU5EV/.runtime/drive_check/MBDL4_CONTROL D:/Project/AXU5EV/.runtime/ax03b2/vendor_ps/design_1.bd
& "$d/firmware.ps1" D:/Project/AXU5EV/.runtime/drive_check/MBDL4_CONTROL
$audit=(Resolve-Path "$d/r1/timing.tcl").Path
Push-Location D:/Project/AXU5EV/.runtime/drive_check
try {
    & E:/AMDDesignTools/2026.1/Vivado/bin/vivado.bat -mode batch -source $audit -tclargs "$PWD/MBDL4_CONTROL/hardware"
} finally {Pop-Location}
python "$d/package.py" D:/Project/AXU5EV/.runtime/drive_check/MBDL4_CONTROL D:/Project/AXU5EV/.runtime/drive_check/bundle
& D:/Project/AXU5EV/.runtime/drive_check/bundle/verify.ps1
~~~
