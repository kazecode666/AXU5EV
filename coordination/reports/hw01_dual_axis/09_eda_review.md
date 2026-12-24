# S09 · HW-01 原理图复核索引

**R9 以[本轮原生复核记录](41_R9_review.md)和[默认装配核对](42_R9_assembly.md)为准。** [底板 01–07](HW01_R9.pdf)与 [H1 板外核线图](HW01_R9_H1.pdf)分开阅读。H1 不计入底板网表和 BOM，图中的返回待核，禁止据此制束。

| 要核对的内容 | 查阅位置 |
|---|---|
| 480 针、X3.38 恢复控扇、X3.73 接地和七个待定义脚 | [主表](01_connector_map.md)、[四座分区](04_connector_zones.md)、[S07 逐针表](07_function_pins.md) |
| JAD 欠压、许可与回读 | [AVCC 余量](35_R9_power.md)、[实际 OE 与后续 PL](36_R9_grant.md) |
| 入口与两路 VCCO、B-E J18 与新板 JFAN | [电源](19_R7_power.md)、[散热](38_R9_fan.md) |
| USB 双向插接、TF 检测、复位与 PHY | [USB](21_R7_usb.md)、[分源](40_R9_domains.md)、[TF 和 PHY](39_R9_io.md) |
| 两轴驱动电流、八路模拟分配、板外回流 | [带载判据](40_R9_domains.md)、[采样与保护](03_sampling_protection.md)、[装配规划](37_R9_fit.md) |
| 原厂硬件证据与裁剪影响 | [逐页研究](17_R7_board.md)、[R9 取舍](08_decisions.md) |

## 版本追溯

旧版的数量、页序、警告和装配方案仅对应各自版本。历史记录保留当时的失败与未决项，不能用来判定 R9 的 ERC、封装或电气状态。

| 版本 | 原图 | 复核依据 |
|---|---|---|
| 初版 | [14 页客户端导出](https://github.com/kazecode666/AXU5EV/blob/0cbdb72345c9e0e57fe21dcada0fda2a71eef3d0/coordination/reports/hw01_dual_axis/HW01_Schematic.pdf) | [原复核全文](https://github.com/kazecode666/AXU5EV/blob/9bf806b19ad231a9f0193ccd258768747a1d3fa2/coordination/reports/hw01_dual_axis/09_eda_review.md)。当时 ERC 未通过，61 件缺封装、29 个浮脚 |
| R2 | [底板与板外图](HW01_Schematic.pdf) | [电气复核](10_R2_review.md)、[差异与 ERC](11_R2_checks.md) |
| R3 | [原图](HW01_R3.pdf) | [复核](12_R3_review.md) |
| R4 | [原图](HW01_R4.pdf) | [参考依据](13_R4_references.md) |
| R5 | [原图](HW01_R5.pdf) | [复核](14_R5_review.md) |
| R6 | [七页基线](HW01_R6.pdf) | [复核](15_R6_review.md)、[默认装配](16_R6_assembly.md)、[基线逐针表](https://github.com/kazecode666/AXU5EV/blob/9bf806b19ad231a9f0193ccd258768747a1d3fa2/coordination/reports/hw01_dual_axis/07_function_pins.md) |
| R7 | [底板](HW01_R7.pdf) · [H1](HW01_R7_H1.pdf) | [复核](25_R7_review.md)、[装配](26_R7_assembly.md)、[原版目录与 S07](https://github.com/kazecode666/AXU5EV/tree/e76b74546ed0236f0e1d064611cf9a25c7bddda3/coordination/reports/hw01_dual_axis) |
| R8 | [底板](HW01_R8.pdf) · [H1](HW01_R8_H1.pdf) | [复核](32_R8_review.md)、[装配](33_R8_assembly.md)、[原目录与逐针表](https://github.com/kazecode666/AXU5EV/tree/e6158d7aa95689b5bc25deb6fbfa61db5b9142c5/coordination/reports/hw01_dual_axis) |

[评审包目录](README.md)列出本地可编辑工程和可移植副本。实机接线、上电、下载、启动与功率试验均为 NOT_RUN。
