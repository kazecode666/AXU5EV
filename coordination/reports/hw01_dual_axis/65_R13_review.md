# R13 复审修订　四项复核记录

[kazecode666/AXU5EV · Draft PR #101](https://github.com/kazecode666/AXU5EV/pull/101) · [原版 8411547](https://github.com/kazecode666/AXU5EV/blob/84115479e5e17543cb7cca43ff0630b62ac80af2/coordination/reports/hw01_dual_axis/65_R13_review.md) · [修订图纸 `241b232eac4565be9213a316dbbbb12c80f25e85`](https://github.com/kazecode666/AXU5EV/commit/241b232eac4565be9213a316dbbbb12c80f25e85)

**与原版 R13 相比，电气差异为零。** [底板彩色 PDF](HW01_R13.pdf) · [六页同尺度对照](HW01_R13_compare.pdf) · [独立 H1](HW01_R13_H1.pdf)。对照取自两版原生 PDF 的同尺度局部，前四页左旧右新，后两页上旧下新。

|任务|改动页|核对结果|
|---|---|---|
|P2-1|[01](R13_01_after.png) · [02](R13_02_after.png)|ENCON 由 X2.44/.49 到 05 UA2/UB2.4 和 07 UES.1/.3。ERRI 由 X2.62/.67、ERRU 由 .64/.69 分别关联 05 反馈和 07 UEA/UEB.1/.3。六处均标 `05/07`。按原生网名核用电页，V3V3 为 03～07，V1V8 为 01、03、04、07，VCCO65_1V2 为 01、07。|
|P2-2|[06](R13_06_after.png)|标题改为「01 X3 ↔ JAD / AN706 数字接口 · LVCMOS33」。JAD.2 仍取 V5（5.10 V），.39/.40 为 D3V3_MOD。保留 R82 不装、禁止并源。|
|P3-1|[05](R13_05_after.png)|按 A、B 顺序，F_RESET 对 X2.50/.55，PWM_EN 对 .68/.73，CTRL_EN 对 .70/.75。让开下拉支路，六个针号均在输入网标左侧同排，未移至请求输出端。|
|P3-2|[07](R13_07_after.png)|保留 A1 与整片器件。UEA/B → UOKA/B → UPASS 的两轴八网图上导线总长缩短 26.8%，UINV → UFA/B → UOE 的两轴八网缩短 25.2%。两轴均核到 UPASS.7/.3 → UFA/B.13、UFA/B.8 → UOE.5/.13、UOE.6/.11 → UA1/UB1.22。|

长度取 07 原生导线各正交段之和，按轴统计 I_S、U_S、EN_OK、ERR_OK 及 C_CLK、P_CLK、C_LOCK、P_LOCK。检查正常比例和 A3 缩印，核准跨页、引脚、折点和异网间距。B 轴时钟线已避开 C176。五页分框、字号和图幅不变，03、04、H1 原生文件及 100 dpi 成图均与原版相同。逐针审查 07 请放大矢量图。

## 原生验收

嘉立创 EDA 专业版保存五个改动页，关闭重开并导出，再独立解压重开。工作副本及解压件分别与原版比较。

- 原生网表的 396 个元件记录相同，273 个网名及逐网位号与针号集合完全一致。1,802 针中 1,499 已连接、296 明确 NC、7 个 TBD。参数、封装、装配属性无变化。
- 默认 BOM 101 行、388 件，文件逐字节相同。R82、R210 仍不装。原生 ERC 0 错误，1 组 CHECKFLOATPIN，仍仅 X3.79/81/82/85/86/87/88。
- 独立重建 273 网和 1,499 个已连接针脚均相符。通用离线检查仍报 FAIL，303 个悬空项逐一对应原有 NC 和 TBD。X1 的 40 个地脚、80 个预留脚及 VBUS 等网的电源标识沿用原版。工程无 PCB 页。
- 修订包 CRC 正常，11 个文件与工作副本、解压件逐字节一致。导出的八页文字及 100 dpi 渲染与拆分评审件一致。原始工程、网表和 BOM 均留本机。

本机根目录 `D:\Project\PCB\ACU5EV-DualAxis`。原版 `Carrier_R13` 与 `ACU5EV_HW01_R13.zip` 保留，修订工程为 `Carrier_R13_Rev1\ACU5EV_HW01.eprj3`。本次仅复审图面，PCB、制束及实机操作为 NOT_RUN。

|文件|SHA-256|
|---|---|
|ACU5EV_HW01_R13_Rev1.zip|`4bf20d7bf48e106bde002596fc3af0eed786aea18d40cc662b8c9934538de5ce`|
|HW01_R13.pdf|`d0259de8d20467dc6d3a5cab85fe907f55c4587d5c661ef1d406b8369908c858`|
|HW01_R13_compare.pdf|`4832969f2413c935b4a7009cf07811d2f010744589ee38345039cb9821fa5fba`|
|HW01_R13_H1.pdf|`0e221b23672e6fb95ac938361b8ae5a36cf4a4fda6892cc779e616ec89b48115`|
