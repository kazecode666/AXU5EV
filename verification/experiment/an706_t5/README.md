# AN706 T5 离线复审证据

[PR #78 R1 报告](r1/README.md)包含本轮回归、两档窗口缩放及操作截图。

| 范围 | 可复核证据 |
| --- | --- |
| P271 至 P4984 的原调度、AXI 独立 AW/W 和字节选通、锁失、故障、STOP、在途与复位 | [短程时序](chain_timing.csv) · [首 1 ms VCD](chain_first_1ms.vcd.gz) |
| 512 个相邻有效控制槽 | [逐槽事件](continuous_timing.csv.gz) · [节点统计和版本](results.json) |
| AN706 与原 GEM3 候选、R5 主机 ABI、Windows GUI | [回归结果](results.json) · [Studio 100%](studio_100.png) · [Studio 125%](studio_125.png) |
| 新增协议和后续边界 | [T5 接口合同](../../../coordination/reports/ax03c_an706_t5.md) · [T4 1024 帧校准证据](../an706_t4/r1/calibration_timing.csv.gz) |

RTL 的 AXI 主机与 GEM3 的 PL 寄存器模型是独立离线验证。截图来自 Windows 原生 Qt 与模拟 PL 的 TCP 回环。实板、R5F 截止实测、完全配套的 T6 位流、ELF 和最终 STA 均为 `NOT_RUN`。
