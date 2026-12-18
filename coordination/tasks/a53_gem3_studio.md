# A53 裸机接管单轴以太网与 Motor Control Studio 联调计划

**第 1–5 步已完成离线实施，见[实测构建和回退记录](../reports/a53_ro.md)。板上 NOT_RUN。** 以 `kazecode666/AXU5EV` 的 `main@9cc1890`（PR #96）为起点，在 `codex/a53-gem3-standalone` 同一 Draft PR 继续。关联 #93 的单轴实验，保留原实验入口。先按顺序完成软件任务，再单独推进多轴底板。

## 首个可见成果

用户按候选工程说明启动两核后，用 PC 上现有的 Motor Control Studio 连接 `192.168.50.10:5002`。窗口应能明确显示 **A53_0 通信 · R5F_0 控制 · 只读**，并持续看到 R5F 的真实帧号和 AN706 数据。旧 R5F 固件也能接受 TCP 连接，单看“已连接”无法证明迁移成功。

| 位置 | 首版职责 | 边界 |
| --- | --- | --- |
| PC | 沿用 Studio、现有命令格式和图表，补充通信核、构建标识和数据有效性提示 | 保留旧版连接入口，候选模式禁用写入和运动操作 |
| A53_0 裸机 | 独占 PS GEM3、JL2121、MDIO、以太网 DMA 和对应中断，运行 lwIP Raw API，处理 TCP、协议解析和响应 | 不直接写电机控制寄存器，不生成 R5F 心跳或采样值 |
| R5F_0 裸机 | 保留 10 kHz 实时任务、PL 中断、控制状态、停机和保护判定，发布一致的状态与采样快照 | 控制中断不等待网络或另一核心，不在该中断中编码 JSON |
| PL | 沿用当前单轴 MBDL4 + AN706 采集、编码器、电流环及 PWM 工程 | 本次不改模型、生成代码、控制参数、RTL、XDC 或接线 |

现有以太网服务在 R5F_0 上，A53 运行 FSBL 与接管以太网是两个步骤。首版只增加 A53_0 应用。A53_1 轨迹规划、R5F_1 分工、Linux 和上位机移植均留到有实测需求后再评估。

## 第 1–5 步，止于本机离线交付

### 1. 固定单轴基线，保留原启动入口

- [x] 先读 [仓库规则](../../AGENTS.md) 和 [当前交接](../HANDOFF.md)，核对分支、PR、工作树和本地实验资料。保护未提交的模型与实验记录。
- [x] 依据 [MBDL4 构建配置](../../firmware/r5/motor_control/build_config.mbdl4.json)、[构建脚本](../../scripts/motor_control_build.py) 和 [单轴实验记录](../../verification/experiment/issue93/mbdl4/r2/README.md)，核实当前 XSA、bit、LTX、R5F ELF、参数和手动启动配置的对应关系。缺件或版本不一致时明确记录，不能用早期纯 PS 网络工程代替。
- [x] 候选使用独立构建配置、Vitis 工作区和手动启动入口，建议产物放 `.runtime/MotorControl/Drive/MBDL4_A53_RO/`。保留 `MBDL4_CONTROL_Manual` 和原整套产物，禁止混用两套 ELF。

### 2. 先确定双核资源归属与共享内存

- [x] 用同一 XSA 建立 A53_0 与 R5F_0 standalone 域。检查 FSBL 交接、RPU 模式、启动顺序、GIC 和定时器初始化，防止后启动的一核重置另一核使用的资源。候选 R5F 不初始化 GEM3、PHY 或网络中断，也不意外启用串口控制入口。
- [x] 对照两份链接脚本和实际内存映射划分程序、栈、堆、DMA 与共享区。明确双方可见的物理地址、对齐、缓存策略和内存屏障。不能直接沿用两套默认 DDR 地址。
- [x] 最小核间接口包含版本、启动代号、发布序号、R5F 帧号、身份、状态、采样和诊断。规定每个区域的唯一写入者，采用双缓冲或一致性序号防止读到半帧。STOP 请求和确认独立编号，不跨重启重放。
- [x] 覆盖两种启动顺序。R5F 未就绪、数据超时、版本不匹配或任一核重启时，撤销有效状态并要求重新握手。区分 TCP 活跃与 R5F 数据仍在更新。

### 3. 迁移通信，先打通只读链路

- [x] 从 [原网络初始化](../../firmware/r5/ethernet/eth_platform.c)、[JL2121 适配](../../firmware/r5/ethernet/jl2121.inc) 和 [lwIP 构建适配](../../scripts/eth01_lwip_overlay.py) 提取可复用部分。核对 A53 的计时、缓存、DMA 和中断实现，避免照搬 R5F 专用计时逻辑。沿用 [原网口设置](../../integration/r5_ethernet/MOTOR_CONTROL_GEM3_ZH.md)。
- [x] 拆分 [现有协议处理](../../firmware/r5/motor_control/ethernet/motor_control_ethernet.c) 与 [R5F 实时应用](../../firmware/r5/motor_control/ax04b/ax04b_main.c)。A53 从真实 R5F 快照回答 `version`、`status`、采样和必要诊断，沿用现有请求行和 JSON 应答。独立 Echo 或固定数据不能作为交付。
- [x] 两端都限制操作权限。首版拒绝使能、启动、清故障、写参数和运动给定，保留 STOP、断开和异常失联的保护语义。STOP 只能在 R5F 确认后报告成功。普通状态轮询和 A53 自身活动均不得代替 `drive-heartbeat`。
- [x] 保留 [当前参数](../../scripts/motor_control_studio/motor.json) 的 `trip_ready=false` 及相关门禁。通信联通不授予输出权限。

### 4. 让 Studio 识别新旧固件

- [x] 在 [握手逻辑](../../scripts/motor_control_studio/worker.py) 和 [窗口](../../scripts/motor_control_studio/window.py) 增加明确的候选标识。建议 `version` 增加 `transport_core`、`control_core`、`build_id` 和 `read_only`。真实控制器身份及参数由 R5F 提供，A53 补充通信端身份。
- [x] 继续检查协议和数据版本、AN706、QEP、MBDL4、PL 接口及[参数匹配](../../scripts/motor_control_studio/parameters.py)。基线应用 ID 为 `0x4158520d`，PL 接口 ID 为 `0x41584205`。若只读候选需要独立应用 ID，显式登记配套规则，不能伪造输出能力或放宽旧版校验。
- [x] 区分旧版 R5F 连接、A53 等待 R5F、双核数据有效和数据失效。只有正确身份加持续推进的 R5F 帧号才能显示迁移成功。重连清空旧数据有效标记，不自动恢复操作权限。

### 5. 在本机测试、构建并交付

- [x] 扩展 [协议测试](../../tests/test_motor_control_ethernet.py) 与 [Studio 测试](../../tests/test_motor_control_studio.py)。覆盖旧版兼容、新版握手、错误参数或 PL 身份、快照撕裂与停更、重启重连、写命令拒绝、STOP 未确认。测试替身仅用于离线测试。
- [x] 使用本机 Vitis 2026.1 **实际构建并核验 A53 ELF 和配套 R5F ELF**。检查平台导出及构建日志、ELF 架构和入口、加载段、链接映射、共享区与 DMA 边界，核实 A53 包含网络实现、候选 R5F 无网络初始化路径。记录命令、产物相对路径和结果。
- [x] 在同一 Draft PR 更新变更、主机测试、构建证据、两核手动启动说明和回退步骤。分开报告离线验证与上板状态，未运行写 `NOT_RUN`。不发起 ChatGPT 独立审查，不合并。

## 后续实机验收，由用户另行安排

| 阶段 | 操作与通过条件 |
| --- | --- |
| 6. 单轴只读联调 | 保持功率级断开，按候选说明启动，使用 Studio 连接原地址。核对两核标识、构建版本、只读状态和持续递增的 R5F 帧号。记录真实采样与诊断、断开重连结果，确认旧版不会被标成 A53。 |
| 7. 单轴控制回归 | 只读通过后另开任务，逐项恢复有授权的控制命令。先验证 STOP、断链、超时、重启和保护逻辑，再对比网络负载下的 R5F 最坏执行时间、超期计数和丢帧。保留原手动 Start 与保护条件。 |
| 回退 | 任一环节异常时停止候选试验，按原流程恢复整套匹配的单轴产物和原 R5F 网络入口，重新核对身份。不让两个网络服务同时占用 GEM3。 |

本次规划与下一次离线实施均不连接板卡，不进行 JTAG 下载、复位、运行、介质写入或功率上电。板上验证、实际时序和闭环效果均待实测。

## 第二项工作单独立项，先做双轴底板接口表

以 ACU5EV 核心板为基础，先核对现有 J15/J16 与实际引脚、Bank 电压和资源占用，尽量保留第一轴与 AN706 球号。把电平转换集成到底板，近期兼容 MBDL4。外置 AN706 每轴采 Iu、Iv、Iw、Vdc，双轴正好 8 通道。保留以太网，暂不引入 CAN、RS-485 和机械限位。

长期按同一平台的六套三相驱动预估 24 路模拟量，另行评估同步采样、I/O、PL 资源与实时预算。未来 SiC 驱动板的六路 PWM、使能、ABZ 和 TZ1 先列为待核实接口，待取得实物资料后再定电气方案。底板、第二轴控制和新驱动板适配均不并入本 PR。

## 原实施指令（已执行）

> 在 kazecode666/AXU5EV 的 codex/a53-gem3-standalone 分支和现有 Draft PR 上继续，先读 AGENTS.md、当前交接及 coordination/tasks/a53_gem3_studio.md。执行第 1–5 步，将 A53_0 裸机以太网并入现有单轴实验，完成 Studio 只读识别、主机测试，并在本机用 Vitis 构建和核验 A53 及配套 R5F ELF。保留原单轴入口和用户未提交文件，不改控制算法或 PL，不连接或下载开发板，不发起 ChatGPT 独立审查，不合并。
