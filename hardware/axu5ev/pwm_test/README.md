# T11 六路示波器测试 · 仅控制器

专用 PL 工程，无 PS 软件、ELF 或电机控制入口。独立使用核心板 200 MHz 差分时钟 AE5/AF5，MMCM 产生 100 MHz。沿用生产 pwm_timebase、pwm_three_phase 的谷底装载、互补比较和双向 100 拍死区。测试向量位于比较器前，不向 ADC 或 FOC 注入数据。见 [PR 90](https://github.com/kazecode666/AXU5EV/pull/90)。

## 测量位置

只用 AXU5EVB-E 裸板 J16。断电拆下转接板和全部驱动连接，母线不接电源。这里没有驱动器或故障输入，不能接入 MBDL4。控制线 RELCON、ENCON、CTRL_EN、PWM_EN 固定低，F_Reset 固定高。仅直接测 FPGA 端，不能在缓冲器后测。正式工程保留 ERRI/ERRU。

| J16 | FPGA | 信号 | 等占空高电平 µs | 分相高电平 µs |
|---|---|---|---:|---:|
|3|B10|A H|49|19|
|4|C11|A L|49|79|
|5|F10|B H|49|49|
|6|G11|B L|49|49|
|7|C12|C H|49|79|
|8|D12|C L|49|19|

依据 [现役约束](../motor_control/constraints/j16_ax04b_real.xdc) 和 [资源表](../PL_IO_RESOURCE_MAP.csv)。J16.1 为 GND，J16.2 为 +5 V，严禁混用。单端 3.3 V LVCMOS，高有效。只描述控制器端，不推断功率端极性。

1. 确认低压地可与保护地共地，保留示波器保护接地，所有探头地夹只接 J16.1。无法确认时停止接线。禁止测量母线、桥臂或浮地节点。[探头接地参考](https://www.tek.com/en/documents/primer/setting-and-using-oscilloscope)
2. PP215 与通道均设 10×，DC 耦合，1 V/div，20 µs/div，CH1 上升沿约 1.5 V 触发。先接 3/4，再断电换到 5/6、7/8。另一次用 3/5/7 同看三相。换接前停止并断电。
3. 人工核对文件哈希，手动选择配套 PWM_TEST.bit 和 PWM_TEST.ltx。脚本不连接、不下载。启动前确认六路低。在 Vivado Hardware Manager 已选择对应器件后手动执行下列命令，每次只选一个 run。J16_ONLY 表示已确认裸板隔离。
4. 稳态周期应为 100 µs。放大至 500 ns/div，用约 50% 电平游标量 H 下降到 L 上升、L 下降到 H 上升，均约 1 µs。三相测量比较脉冲中心和谷底同步更新，循环向量每周期换一次，六周期重复。软件中断后检查六路持续为低。

~~~tcl
source D:/Project/AXU5EV/.runtime/t11_93/PWM_TEST/scope_console.tcl
scope93::run equal 10 J16_ONLY
# scope93::run split 10 J16_ONLY
# scope93::run rotating 10 J16_ONLY
scope93::stop
~~~

命令每约 100 ms 翻转一次心跳，连续 500 ms 未变化则停波，恢复心跳不能重新启动。每次运行最长 120 s。需要立即停止可将 VIO scope_command 写零。scope_running 仅说明逻辑已运行。若控制台忙，停止发送心跳后由硬件计时关断。示波器、VIO 实际操作与六路电平均 NOT_RUN。

离线构建使用 Vivado 2026.1，在仓库根目录运行 vivado -mode batch -source hardware/axu5ev/pwm_test/build.tcl -tclargs D:/Project/AXU5EV/.runtime/t11_93/new_scope。仿真入口为 verification/experiment/issue93/sim.ps1，参数为新的输出目录。
