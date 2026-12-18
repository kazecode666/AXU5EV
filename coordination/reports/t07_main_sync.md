# T07 · 本地 main 同步与实机工程入口

任务范围为 kazecode666/AXU5EV 的 Windows 工程 `D:/Project/AXU5EV`。本地已同步至 #96 合并点，保留全部原始修改。关联 [T05](t05_f28335_axu5ev_review.md) 和 [T06](../../simulation/MotorControl/T06.md)。

## 远端已核对

2026-12-18，#96 已合入 main，提交 `9cc189002d55745281cf980d93c978c5b1b082e0`，含 #97。相对 T06 记录的旧工作分支提交 [010c54d 的差异](https://github.com/kazecode666/AXU5EV/compare/010c54d0eb7ba9677c7a6d0e1cb1a174d9e46a97...9cc189002d55745281cf980d93c978c5b1b082e0) 共 122 个文件，涉及的 SLX 只有新增的 Motor_PL 和更新的 AXU5EV_Motor_Control_System。此前三份本地修改的 SLX 均不在差异列表。

## 工程入口

| 目的 | 仓库路径或本机路径 | 核对重点 |
|---|---|---|
| 纯仿真 | [START_SIMULATION.m](../../simulation/START_SIMULATION.m) | 与实机参数路径分开 |
| 打开实验模型 | [START_EXPERIMENT.m](../../simulation/START_EXPERIMENT.m) → [axu5ev_experiment('open')](../../simulation/experiment/scripts/axu5ev_experiment.m) | 同时打开 R5 源模型与 AXU5EV_Experiment_PL_HDL，后者有本地改动 |
| 正式实机 R5 | [AXU5EV_Motor_Control_System.slx](../../simulation/experiment/AXU5EV_Motor_Control_System.slx) | 检查同名模型是否仍来自 .runtime 快照 |
| 正式实机 PL | [Motor_PL.slx](../../simulation/MotorControl/Motor_PL.slx) | [generate_motor.m](../../simulation/MotorControl/generate_motor.m) 显式选用该文件并保存模型，T07 不执行 |
| 日常调参 | [init_params.m](../../simulation/MotorControl/init_params.m) | [motor_config.m](../../simulation/MotorControl/motor_config.m) 检查日常参数，台架保护另行评审 |
| 后续构建 | [build.ps1](../../simulation/MotorControl/build.ps1) | 会更新生成源和 Studio 参数，T07 只读检查依赖 |
| 已冻结的历史工程 | `.runtime/MotorProtection/Drive/MBDL4_CONTROL` | Vivado 对应 `hardware/project/ax02a_ps.xpr`，Vitis 对应 `vitis`，手动项 MBDL4_CONTROL_Manual |
| 已冻结的历史包 | `.runtime/MotorProtection/bundle` | 核对 [清单](../../simulation/MotorControl/manifest.json) 和 [校验脚本](../../simulation/MotorControl/verify.ps1)，#96 合并不自动更新该包 |

## 本地同步 · PASS

2026-12-18，D:/Project/AXU5EV。先读 AGENTS、当前交接、T06 并 fetch。目标含 #96 的 f445505 和 #97 合并提交 57726533dc09a1b63302a6a4de9729ff541cc0af，未引入 #98。报告以 d3e13bef40d1d996421540ba15c3274d482f5bac 为父提交，用独立索引生成。

|检查点|结果|
|---|---|
|切换前|codex/issue91-r1，HEAD `010c54d0eb7ba9677c7a6d0e1cb1a174d9e46a97`。本地 main `93562f86e64a73504d207c733e21a5d5c2bf831b` 为目标祖先。9 个工作树均未占用 main，无合并、变基、拣选、回退、二分、索引锁、未合并项或暂存差异|
|覆盖检查|旧 main 的实验 PL 基线与旧 HEAD 不同，未先切旧 main。旧 HEAD → 目标 122 个文件，SLX 仅新增 Motor_PL、更新 R5。逐路径检查磁盘占用（包括被忽略的文件）、父路径、链接与本地修改，无冲突。目标与原工作分支三份本地修改的基线 blob 均相同|
|备份|新建 `.runtime/T07_20261218_pre_main/`，按原路径复制三份 SLX 和实验记录下全部 12 张 JPG。inventory.json（本机 CP936）记录逐件 SHA256、porcelain 状态与相关索引项，清单 SHA256 为 `5ff19f694b4f2e3e7d91e4180a457b1a718004fddbcc86d7cb1b6e4bcdffe30b`。原件、备份均未纳入提交|
|实际切换|git update-ref 对 refs/heads/main 附带上述旧 SHA 条件，快进至目标。再次核对占用、祖先、覆盖和备份，执行 git switch --no-overwrite-ignore main|
|切换后|当前分支 main，HEAD = main = origin/main = `9cc189002d55745281cf980d93c978c5b1b082e0`。原件与备份前后 15/15 哈希一致，三份仍为未暂存修改，12 张仍未跟踪，相关索引 mode/blob/stage 不变，暂存差异为零。MotorControl 的 21 个跟踪文件均在位|

|保留的未暂存模型（相对 simulation/）|前后相同的 SHA256|
|---|---|
|experiment/pl/AXU5EV_Experiment_PL_HDL.slx|`d0949944061c03488b0f5b9d8c8c05753c5edd57d57ca147e620117b92538d11`|
|tests/encoder/AXU5EV_Encoder_Angle_HDL.slx|`c84984e5bbbefb19abfc8dd43e4b21c0762e37ac5e906de03ce31a033be69f27`|
|tests/encoder/AXU5EV_Encoder_Components.slx|`9e71735c69029b015cbe245d90f9e55135259f258dabd7d98c830a710cad4357`|

## MATLAB MCP · 当前会话无快照冲突

R2026b Update 1，PID 31384，pwd 为 C:/Users/lww/Documents。切换前后 find_system 没有已加载的用户模型，Editor 文档 0，FileName / Dirty / SimulationStatus 无对象可列。切换前另查正式 R5、Motor_PL、实验 PL 的 bdIsLoaded 均为 0。T05 快照中的正式两图仍在磁盘，与当前两图分别同哈希，但未加载且不在路径中。无需关闭窗口或换会话。

初始 path 无 AXU5EV，裸查 START_SIMULATION 仅见 Stateflow 私有 start_simulation.m，其余工程入口均未解析。按三组用途分别临时加路径并做 which -all，检查后恢复，strcmp(path,原路径)=1。下列路径相对仓库 simulation/，均命中当前仓库，无 .runtime/t05_97 命中。未执行启动脚本。

- 纯仿真按 axu5ev_simulation_paths 加路径，命中 START_SIMULATION.m、closed_loop/AXU5EV_Hybrid_ClosedLoop.slx 和 closed_loop/parameters/init_AXU5EV.m。优先从项目明确路径进入。
- 实验按 START_EXPERIMENT.m 列出的目录检查，命中 experiment/scripts/axu5ev_experiment.m。open 同时打开 experiment/AXU5EV_Motor_Control_System.slx 与 experiment/pl/AXU5EV_Experiment_PL_HDL.slx。后者有本地改动，不能拿它代替正式 FOC。
- 正式路径 MotorControl/ 下 generate_motor、init_params、motor_config、read_motor_protection 和 Motor_PL.slx 均唯一命中。另加 experiment/{parameters,pl,scripts} 后命中 axu5ev_experiment_parameters、axu5ev_experiment_generate_control 和 axu5ev_experiment_generate_pl。此时按短名查 R5 为空，生成器直接使用 experiment 下的绝对文件路径，isfile 为真，临时加入 experiment 后 which 也命中同一文件。FOC 走 Motor_PL/FOC/FOC_DUT，生成入口显式传入 plFile。
- makehdl、slbuild、sfroot 可解析。license('test',…) 对 Stateflow、Simulink、Real-Time_Workshop、RTW_Embedded_Coder、Simulink_HDL_Coder 均返回 1，仅是可用性检查。生成器所查 +XilinxVivado_2025_1/device_list.xml 中 xczu5ev-sfvc784-2-i 恰好一项。MATLAB system 可调用 Python 3.14.6。

## 工具与历史包 · 离线核对

- E:/AMDDesignTools/2026.1 下 Vivado/bin/vivado.bat -version 和 Vitis/bin/vitis.bat --version 均显示 2026.1、SW Build 6511674。Vitis 版本查询退出码 1，已核对批处理第 192 行跳到 echoData，打印后第 475 行固定 exit /b 1。只确认版本可读。
- 构建默认读取 `.runtime/ax03b2/vendor_ps/design_1.bd`，SHA256 `e0cdaaa65d2b1f8f517757fc6501b65ac6986d9dddcd2f40866d6994977e22e2`。原件 design_info 为 2020.1、xazu5ev-sfvc784-1-i、zynq_ultra_ps_e_0。[build.tcl](../../hardware/axu5ev/motor_control/build.tcl) 用其 PS 预设，目标与历史 XPR 均为 xczu5ev-sfvc784-2-i。未导入或升级 BD。[AN706 列表](../../verification/experiment/issue91/an706_candidate_sources.list) 的 21 个路径均存在。
- 在仓库根运行 `& ./simulation/MotorControl/verify.ps1 -Folder .runtime/MotorProtection/bundle`，返回 MBDL4_CONTROL_VERIFIED。仓库与包内清单核对 54/54，应用 0x4158520d。另对 Drive/MBDL4_CONTROL 下 BIT、LTX、XSA、R5 ELF、FSBL、psu_init.tcl、launch.json、startup_validation.json 逐项比对仓库清单，8/8 相同。
- 历史 XPR 的 MC_HASH=663686924，MC_ID/IQ=8388608/20132659。Vitis 的 ax04b_realtime/_ide/launch.json 仍为 MBDL4_CONTROL_Manual，psu_cortexr5_0、FSBL 初始化、stopAtEntry=true、programDevice=false、resetSystem=true。该启动项会复位目标，未启动。历史 startup_validation.json 记录 AN706、sources_match 和 matching_embedded_bit 为真，仅代表当时的配套关系。
- .runtime/studio/venv/Scripts/python.exe -B 离屏创建 QApplication，导入 Studio window 和 parameters 成功。Python 3.14.6，PySide6/Qt 6.12.0。当前 motor.json 自校验通过，trip_ready=false，指纹 7b364626acfac27e0b2da219eed2be9bacfda3f9bd00293bda2c433b36528847 也存在于历史 ELF。对清单内 scripts 的 Python/JSON 文本统一换行后，仅 parameters.py 与当前不同。#96 另改正式入口、保护来源和打包校验，历史包没有这些新流程。相同默认指纹不能证明 #96 已重新构建。

## T08 建议

1. 可先做离线参数、拒绝路径和主机/Qt 回归，见 [T06](../../simulation/MotorControl/T06.md)。建议正式生成使用新目录 `D:/Project/AXU5EV/.runtime/T08_MotorControl_01`（检查时不存在）。与冻结 MotorProtection 及本次备份分离。重复检查 Git、工作区、同名模型和路径，尤其禁止加载快照版 Motor_PL。
2. 本轮检查的首次写入集无暂存、未暂存或未跟踪差异，MCP 无未保存编辑。generate_motor 会保存正式 R5 SLX 和 Motor_PL.slx。build.ps1 会更新 generated/experiment/MotorControl/r5 的 C/H（含 motor_params.h）、FOC/AX04_FOC_FOC_DUT.sv、firmware/r5/motor_control/build_config.mbdl4.json 和 scripts/motor_control_studio/motor.json。保留的三份 SLX 不在此集合。未来修改应在获准的开发分支审阅。
3. [固件脚本](../../verification/experiment/issue93/mbdl4/firmware.ps1) 设置 MOTOR_CONTROL_AN706_CANDIDATE，[构建程序](../../scripts/motor_control_build.py) 由其派生 hardware 与 vitis 目录。配置中旧 .runtime/MotorControl 字段不可直接当作新候选位置。以后核查新包时须另核新清单、应用、PL 和 Studio，保留历史清单。
4. 真实保护依据仍缺，默认禁止功率启动。T07 的模型动态仿真、代码生成、构建、综合布线、ARM 执行、上板、下载、功率及运动均为 NOT_RUN。未改 PI、对齐、保护配置或入口行为。等待 ChatGPT Review。
