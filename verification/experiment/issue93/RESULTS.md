# T11 离线结果 · 2026-12-15

基线 2fac2876d85d9fccbea6f57565bd4de9dab543b0。实体波形、驱动、功率、运动、实机网络和 IRQ 时延均 NOT_RUN。所有硬件文件存放于本机。以下校验入口只读，使用仓库内的校验值，适用于本次构建。

~~~powershell
& ./verification/experiment/issue93/verify.ps1 scope D:/Project/AXU5EV/.runtime/t11_93/PWM_TEST
& ./verification/experiment/issue93/verify.ps1 motor D:/Project/AXU5EV/.runtime/t11_93/T11_MOTOR
~~~

第二行加 -Studio 可只启动现有界面，不连接设备。匹配的 Vitis 工作区为 D:/Project/AXU5EV/.runtime/t11_93/M2/T11_MOTOR/vitis，手动启动项 T11_MOTOR_External_Outputs_Disabled。本轮未执行该启动项。

| 验证 | 实际结果 |
|---|---|
| PWM_TEST 顶层 XSim | [计数](scope_result.txt) · 10,000 拍/周期，双向各 100 拍死区；谷底更新，非法换模式、STOP、复位和超时后禁止重启通过 |
| VIO 控制台 | python verification/experiment/issue93/console_test.py 通过。Tcl 模拟接口验证命令字和结束清零，未操作实物 |
| PWM_TEST 布线 | WNS +5.832 ns，WHS +0.029 ns，TNS/THS 均 0，六路封装引脚和 LVCMOS33 逐项核对通过。[哈希](scope_manifest.json) |
| AN706 联合链 | [事件记录](chain.csv) · AN706_T11 PASS checks=213085 adoptions=4。P300 IRQ、P334 会合、P2500 采用，故障撤销与 STOP 通过 |
| R5 主机回环 | 11/11。新增用例验证配置、无反馈拒绝启动、正常顺序、跳步拒绝、状态轮询超时、重新连接不自动启动 |
| Studio | Windows Qt 25/25。首次 offscreen 24/25，窄屏数值格式断言失败；按原回归环境使用 Windows 后端通过，保留原断言 |
| T11_MOTOR 布线 | WNS +0.896 ns，WHS +0.011 ns，TNS/THS 均 0。布线后逐个 OBUF 检查，六路 PWM、PWM_EN、RELCON、ENCON 接 GND，F_Reset 接 VCC。CDC-15 四条 Warning 均在 dbg_hub，bus_skew 无违例 |
| Vitis 2026.1 | 新建独立平台。MOTOR_CONTROL_R5_BUILD_PASS，OFFLINE_STARTUP_CHECK_PASS。ARM R5_0 0x41585208，来源文件、链接表、XSA 内嵌 bit 匹配。[哈希](motor_manifest.json) |

## 构建记录与限制

- 首次 PWM_TEST XDC 循环未生效，Vivado DRC 拒绝位流。改成逐引脚静态约束后重建。第二轮启动日志在载入脚本前出现 Common 17-1257（创建目录 C 失败），后续工程和导出均在 D 盘完成。DRC 有 PDCN-1569 三条、RTSTAT-10 一条。纯 PL 无 IPI，Project 1-1924 提示缺少软件交接数据，XSA 仅存硬件位流，不能作为 R5 平台使用。实际操作选 BIT 和 LTX。
- 电机工程首轮发现按周期清零的角度标志会中断预演，停掉该轮后改成检查无效帧和错过角度更新事件，从新目录完整构建。外部输出仍然关闭，内部请求位仅用于诊断。
- Vitis 生成的 BSP、lwIP 与 FSBL 有头文件弃用、未使用函数、宏重定义、xemacps_g.c 缺少 S1GDiv0 初始化和 xtopology_g.c 指针转整数警告。未修改厂商代码。以太网和上电初始化行为待实测。
- [操作说明与参数来源](README.md) · [PWM_TEST 操作](../../../hardware/axu5ev/pwm_test/README.md)。
