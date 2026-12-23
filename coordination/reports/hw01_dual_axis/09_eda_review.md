# S09 · HW-01 原理图复核索引

**R7 以[本轮原生复核记录](25_R7_review.md)和[默认装配核对](26_R7_assembly.md)为准。** [底板 01–06](HW01_R7.pdf)与 [H1 板外核线图](HW01_R7_H1.pdf)分开阅读。H1 不计入底板网表和 BOM，图中的返回待核，禁止据此制束。

| 要核对的内容 | 查阅位置 |
|---|---|
| 480 针、X3.38 恢复控扇、X3.73 接地和七个待定义脚 | [主表](01_connector_map.md)、[四座分区](04_connector_zones.md)、[S07 逐针表](07_function_pins.md) |
| 入口与两路 VCCO、原厂两种风扇极性 | [电源](19_R7_power.md)、[散热](20_R7_fan.md) |
| USB 双向插接、TF 检测、复位与 PHY | [USB](21_R7_usb.md)、[控制与基础接口](22_R7_interfaces.md)、[TF](23_R7_card.md)、[PHY](24_R7_phy.md) |
| 两轴驱动电流、八路模拟分配、板外回流 | [采样与保护](03_sampling_protection.md)、[装配规划](18_R7_fit.md) |
| 原厂硬件证据与裁剪影响 | [逐页研究](17_R7_board.md)、[R7 取舍](08_decisions.md) |

## 版本追溯

旧版的数量、页序、警告和装配方案仅对应各自版本。历史记录保留当时的失败与未决项，不能用来判定 R7 的 ERC、封装或电气状态。

| 版本 | 原图 | 复核依据 |
|---|---|---|
| 初版 | [14 页客户端导出](https://github.com/kazecode666/AXU5EV/blob/0cbdb72345c9e0e57fe21dcada0fda2a71eef3d0/coordination/reports/hw01_dual_axis/HW01_Schematic.pdf) | [原复核全文](https://github.com/kazecode666/AXU5EV/blob/9bf806b19ad231a9f0193ccd258768747a1d3fa2/coordination/reports/hw01_dual_axis/09_eda_review.md)。当时 ERC 未通过，61 件缺封装、29 个浮脚 |
| R2 | [底板与板外图](HW01_Schematic.pdf) | [电气复核](10_R2_review.md)、[差异与 ERC](11_R2_checks.md) |
| R3 | [原图](HW01_R3.pdf) | [复核](12_R3_review.md) |
| R4 | [原图](HW01_R4.pdf) | [参考依据](13_R4_references.md) |
| R5 | [原图](HW01_R5.pdf) | [复核](14_R5_review.md) |
| R6 | [七页基线](HW01_R6.pdf) | [复核](15_R6_review.md)、[默认装配](16_R6_assembly.md)、[基线逐针表](https://github.com/kazecode666/AXU5EV/blob/9bf806b19ad231a9f0193ccd258768747a1d3fa2/coordination/reports/hw01_dual_axis/07_function_pins.md) |

[评审包目录](README.md)列出本地可编辑工程和可移植副本。实机接线、上电、下载、启动与功率试验均为 NOT_RUN。
