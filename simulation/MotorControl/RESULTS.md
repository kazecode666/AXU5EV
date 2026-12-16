## MBDL4_CONTROL 离线验证

kazecode666/AXU5EV #95，关联 #93。控制源码 c7e91e4663a8c37fc5a5c4f3d3e8f977ac1ce299，基线 ea67590527a1a0c3a9bb4eea77275e143dacba91。

- [操作和构建](README.md) · [DSP 对照](DSP.md) · [交付清单](manifest.json)
- R5 模型 1.174 和 Motor_PL 从 Simulink 导出。正式 Iq ±1.2 A，Q24 20132659。Id ±0.5 A，Q24 8388608。PI、速度、行程和对齐不变。
- 独立降额试验 check_limits.m 生成 0.25 A、10 mm/s、100 mm、41990 拍的 R5 代码及参数。Studio 离线检查对应范围和断开提示。XSim limits_tb 两组均接受正负边界，拒绝超出一个计数。拒绝零、负、1.21 A、Inf 和 NaN。降额配置未生成交付位流。
- 主机 TCP 参数检查和研究模式边界测试通过。正式固件拒绝直接电流模式。Studio 工作线程与界面测试通过，交付包离线启动通过。
- AN706_MBDL4 PASS checks=59576685 adoptions=25 pins=6 dead_ticks=100。包含 PL 参数、限幅前 Ud/Uq 及输出禁止检查。没有重建 PWM_TEST。
- Vivado 2026.1 完成 154275 条网络布线，错误 0。已约束路径建立、保持、脉宽裕量 +0.913 / +0.011 / +4.000 ns。DRC 无错误或严重警告，仍有 DSP 流水线告警。方法学报告 TIMING-18 共 11 项缺少 I/O 延迟、LUTAR-1 共 11 项异步复位、XDCB-5 共 2 项。CDC-15 共 4 项均位于 dbg_hub。未补虚构的外部时序约束，板外时序待测。
- Vitis 编译、启动配置、导入源码和 XSA 内嵌 BIT 一致性检查通过。51 项 SHA256 通过。日志、完整报告和包位于 D:/Project/AXU5EV/.runtime/MotorControl，首次中断和提前读取时序的日志保留，最终采用 drive.log、timing_final.log、fw.log、sim/summary.json。
- JTAG、下载、R5 实时性、实际母线、驱动极性、物理死区、限流、急停、行程、对齐与运动均为 NOT_RUN。等待最终 Review。

