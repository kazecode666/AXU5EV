# HW-01 · ACU5EV 双轴电机控制底板 R12

**回归原厂设计，复用已验证接口，改进明确缺陷，只增加实际需要的电路。** 日常继续使用现有 ALINX 下载器、AN706 和 26P 排线。以 ACU5EV 控制两套研旭 MBDL4，共用一块外置 AN706。保留 A 轴和采样映射，B 轴同规则扩展，C～F 只留资源。

[底板 01–07 彩色 PDF](HW01_R12.pdf)　[独立 H1](HW01_R12_H1.pdf)　[装配图](R12_fit.png)　[改页对照与校验值](63_R12_review.md)　[默认 BOM](64_R12_assembly.md)

**Draft · 仅原理图与装配规划。** 关联 #100，基于 [R11 df6339f](https://github.com/kazecode666/AXU5EV/tree/df6339ffe9798b2c5fdc0922e317c8420ee2ee9c/coordination/reports/hw01_dual_axis)。R82、R210 不装。逻辑有效并完成清零后双轴 PWM 禁止，控制和继电器仍能动作。未放行功率试验。**返回待核，禁止据此制束。**

## 本轮审查

|入口|重点|
|---|---|
|[整板取舍和交接表](08_decisions.md)|按页列改动、保留原因、已撤问题、E4、首板及 FW-01 的责任|
|[原厂和 J16 接口](59_R12_interfaces.md)|恢复 D4 的 J8 直连、钳位与拨码，换 10P、40P 标准简牛。两轴沿用 J16 有效电路与同号排线，AN706 的 25 条数字线保持直连|
|[授权与状态表](60_R12_control.md)|三路回读改为高有效，释放 X2.34。去掉外送偏置及专用监控，保留故障整形和本轴异步关断。允许在动力隔离条件下人工诊断冷启锁存|
|[电源与热](61_R12_power.md)|保留 P25 供反馈、整形及回读，JAD.2 欠压撤双轴。按默认、双轴和短时压力分别核负载|
|[同板承托与 H1](62_R12_fit.md)|按 J9.1/.2 和针列轴线核两柱。实测护墙配合、孔位、风扇与 12 个返回端前不定孔或制束|
|[原生复核](63_R12_review.md)|396 位号，273 网，默认装 388 件，比 R11 少 17 件。原生 ERC 0 错误，唯一警告组为七个 X3 待定脚。压缩包已独立解压重开|

## 逐针与专题

[480 针主表](01_connector_map.md) · [电源树](02_power_tree.md) · [两轴采样及保护](03_sampling_protection.md) · [四座方向](04_connector_zones.md) · [启动与调试](05_boot_debug.md) · [PS GEM3](06_ps_gem3.md) · [94 条功能与板外端子](07_function_pins.md) · [历次复核](09_eda_review.md)

[原厂逐页研究](17_R7_board.md) · [R11 原入口](https://github.com/kazecode666/AXU5EV/blob/df6339ffe9798b2c5fdc0922e317c8420ee2ee9c/coordination/reports/hw01_dual_axis/README.md) · [R11 底板](HW01_R11.pdf) · [R11 H1](HW01_R11_H1.pdf) · [R11 复核](57_R11_review.md) · [R11 BOM](58_R11_assembly.md)。历史材料用于追溯，装配与授权以本轮为准。

本机工程 `D:\Project\PCB\ACU5EV-DualAxis\Carrier_R12\ACU5EV_HW01.eprj3`，本机交付包 `D:\Project\PCB\ACU5EV-DualAxis\ACU5EV_HW01_R12.zip`。Carrier_R11 和 R11 原包完整保留。厂商图、原生工程、原始导出和实验原始记录不上传。

未改核心、模块、研旭板、J16、单轴工程、RTL、XDC、固件、#99 或其他 PR。PCB、制板、制束、接板、上电、下载、误接、掉电及双轴带载均 NOT_RUN。等待审查，不合并。
