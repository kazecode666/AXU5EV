# Motor Control Studio V2.1 · Windows 离线验收

开发基线为 `kazecode666/AXU5EV` 的 main `d82c9614d881a54b9cea64322e1f3ba139ff4e0e`，包含 PR66 复审通过的 head `969feb113c7a4d8c674dd1ecd75084d42936dc22`。[Issue #67](https://github.com/kazecode666/AXU5EV/issues/67) · [PR66 R2](https://github.com/kazecode666/AXU5EV/pull/66#pullrequestreview-6101910647) · [操作说明](../../../../docs/MOTOR_CONTROL_STUDIO_ZH.md)

## 窗口与操作检查

**PR68 R1 复验**　在 Windows 使用 `QT_QPA_PLATFORM=windows` 和 `QT_SCALE_FACTOR=1.25`，运行下方 Studio 命令，输出目录改为 `.runtime/studio/issue67/r1-suite`。结果 **13/13 PASS**。新增检查覆盖缺少单通道有效列、非法有效位、重复列名、无效但非空的数值、空值、错误后保留原视图，以及底栏七列正负数切换时的位置、宽度与文本容纳。另用本机已有 Studio CSV 读出 3 个独立样本。REAL 回环标定窗口在相同尺寸下可读出 −0.7 和 0.2 A 两个纵轴刻度，dq 空图标明原因；原反馈、给定及曲线取值沿用。[修订前](real-calibration.png) · [修订后 · 125%](r1-real-calibration.png)

基线和 V2.1 均运行在 Windows 桌面，使用项目现有 SELFTEST / REAL 本机 C 服务及模拟 PL。V2.1 截图取自带标题栏的原生窗口。用窗口尺寸和 Qt 缩放模拟常见屏幕的可用空间，未切换物理显示器分辨率。

| 场景 | PR66 | V2.1 | 操作与结果 |
| --- | --- | --- | --- |
| 断开启动 | | [启动画面](startup.png) | 设备身份待连接，七项反馈均为空，STOP 禁用。 |
| SELFTEST 实时运行 | [基线双图](before-live.png) | [1366 级窗口](live.png) · [1920 级窗口](wide.png) | 显式选择、确认、CLEAR、ARM、START 后核对 CURRENT、当前故障字和双图。底栏同时显示有效零速度及非零电流。 |
| REAL 标定 | | [125% 反馈标定](real-calibration.png) | 从工具栏定位到左栏并读取快照。A/B 零偏分列，dq 曲线留空，底栏 Id、Iq 为“—”。小窗口可单独滚动左栏。 |
| 实验记录 | | [打开 PC 趋势 CSV](records.png) | 图上方显示来源和页码，图下方显示视野统计。底部在线反馈仍来自当前连接。 |
| 底层诊断 | [基线 REAL 表格](before-diagnostics.png) | [125% REAL 表格](diagnostics.png) | 手动取快照，检查普通行、选中行、列宽和原始字开关，底栏仍可见。 |
| 实验准备 | | [准备页](prepare.png) | 切换页签后仍能读取七项在线反馈及顶部 STOP。 |

两组 100% 客户区分别为 1350×706 和 1904×1016 逻辑像素。125% 使用 1080×570 逻辑像素客户区；留出了系统标题栏和桌面任务栏空间。迭代中检查了波形工具栏、输入框、下拉、复选框及表格选中态，调整紧凑窗口下的控件间距、样本身份显示和短纵轴的刻度密度。

## 设计依据与本地 Skills

- ServoStudio 2 用户手册图 3-1 将运行信息和电流、速度、位置留在主窗口底部。Studio 将同一帧的反馈放在四个页签之外，横向排列，操作消息独占一行。[ServoStudio 2 User Manual](https://www.antrimon.com/files/pdf1/cdhd2_ddhd_servostudio2_fw2-v1.pdf)
- WorkBench 区分常驻 Watch 与诊断工具。这里将低频手动快照、历史曲线和持续更新的反馈分别标明来源。[Kollmorgen WorkBench Diagnostics](https://webhelp.kollmorgen.com/akd2g/english/Content/AKD2G-S%20Install/e/fsm/AKD2S_install_20_08_02b%20Diagnostics.htm)
- SigmaWin+ 将波形跟踪和报警调查组织成独立的调试任务。这里将暂停、时间窗、恢复视野、统计放在图旁，同时保留诊断页的分组与原始字。[Yaskawa SigmaWin+ 7](https://www.yaskawa.com/products/motion/sigma-7-servo-products/software-tools/sigmawin-plus-7)

| 实际查阅的 Skill | 在本项目中的应用 |
| --- | --- |
| py-hosttool、instrument-gui | 延用单连接 GEM3 worker、既有协议及采样来源，保留显式控制和离线分析的边界。 |
| pyqt6-ui-designer | 查阅本机技能审计缓存中的 SKILL.md、design_tokens、qss_patterns 和 component_library。此技能未在当前注册目录中发现。沿用原生边框及 Qt Widgets。 |
| pyqt-styling、pyqt-widgets | 集中管理浅色 Palette、QSS 与曲线配色；用现有布局、菜单、SVG 和数值控件改善四页交互。 |
| pyqt-threading、pyqt-testing | 趋势 CSV 每次在本地文件线程读取有限行数，主线程绘图；通过 Qt 事件循环、Windows 窗口及 C 回环检查操作和数据生命周期。 |

## 功能验证

在仓库根目录用已有 Studio 虚拟环境和本机 GCC 执行。重复执行时为两个夹具选择新的输出目录。

```powershell
$env:QT_QPA_PLATFORM = 'windows'
.\.runtime\studio\venv\Scripts\python.exe tests/test_motor_control_studio.py --output .runtime/studio/issue67/submission -v
.\.runtime\studio\venv\Scripts\python.exe tests/test_motor_control_ethernet.py --cc C:/ProgramData/MATLAB/SupportPackages/R2026b/3P.instrset/mingw_w64.instrset/bin/gcc.exe --output .runtime/studio/issue67/network -v
```

| 检查 | 结果 | 覆盖范围 |
| --- | --- | --- |
| Studio | 11/11 PASS | SELFTEST/REAL 按钮与回执、Trace 下载批次间 STOP、暂停仍写趋势、断线重连、准备路径、波形重启后的游标与手动视野。 |
| 全局监视与离线分析（含于 Studio 套件） | PASS | 四页切换、暂停、有效零、分组、null/非有限、空快照、重复 tick 及过期、重启、REAL dq 无效；趋势分页前后翻阅、回退分段、坏文件保留视图、PNG 写出及历史记录与底栏隔离。 |
| 标定与诊断（含于 Studio 套件） | PASS | A/B 独立预览、负数半整数舍入、范围和零值、双向换算；诊断端点一致、倒退、计数清零及身份变化。 |
| GEM3 以太网主机回环 | 4/4 PASS | 控制与 Trace、REAL 拒绝运行命令、时序窗口及所有权、提前 STOP。 |
| 既有趋势文件 | PASS | 本机早期 Studio 趋势 CSV 在记录页读出 3 个独立样本，断开状态的在线栏保持空白。归档仅含回环界面截图。 |

底栏直接消费原通信 worker 的 sample 事件，过期检查和绘图共用既有 100 ms 界面定时器；CSV 读取线程只接触本地文件。底栏和换算工具均无网络发送入口。此次未做网络吞吐或端到端响应时间测量。

优先交付趋势 CSV 分页回看、当前视野 PNG、两路增益预览及可比诊断计数差分。差分使用手动快照端点，缺少独立启动标识时无法识别一切中间重启，程序只报告满足帧身份一致性检查的端点增量。双记录叠加、双游标、实验旁车、QSettings 和通信速率估计留待后续实验需求。实板、功率运动、Vivado/Vitis 与 SDF 均为 `NOT_RUN`。
