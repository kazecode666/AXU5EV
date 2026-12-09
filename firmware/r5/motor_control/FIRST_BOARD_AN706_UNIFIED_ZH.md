# AN706 R03_UNIFIED 无功率联合反馈与接口联调准备

适用于 [Issue #89](https://github.com/kazecode666/AXU5EV/issues/89)。联合反馈使用同一候选采集三相名义换算和 QEP。现场步骤须在 Review 后取得用户授权。无母线阶段保持直流母线断开、确认储能已放电并物理隔离电机动力。R01 的 QEP 和 R02_NOMINAL 的三相数据分别保留为历史证据，R03 的联合物理验收待执行。

## R03 配套检查与联合反馈

工作区为 `.runtime/an706_control/R03_UNIFIED/vitis`，启动项为 **Motor_Control_GEM3_AN706_NoPower_R03_UNIFIED**。R5_0 ELF 取自该工作区 `ax04b_realtime/build/`，A53 FSBL 和 PS 初始化沿用 R01 平台。核对本候选的 bit、LTX、XSA 与 R01 已验收指纹逐项一致，再核对选用的 R5 ELF、链接 map、启动项和 PS 初始化。保留每次配套检查、Vitis 下载及 XSDB 回执。[R01 指纹清单](../../../verification/experiment/an706_t6/results.json)

从 `D:/Project/AXU5EV` 的审查版 checkout 启动独立 PowerShell，先执行只读检查。输出目录须为新目录。保留 `prepare_control.tcl` 和 `nominal_startup.json`，核对路径、启动项及 R5 应用身份后再安排现场启动。

```powershell
$r03 = (Resolve-Path .runtime/an706_control/R03_UNIFIED).Path
$prep = ".runtime/issue89/check_R03_$(Get-Date -Format yyyyMMdd_HHmmss)"
python -E scripts/check_an706_nominal.py --unified --control $r03 --output $prep
if ($LASTEXITCODE -ne 0) { throw 'R03_UNIFIED 配套检查失败' }
(Resolve-Path "$prep/prepare_control.tcl").Path
```

1. **隔离和启动。** 断电核对 J15 的五路 AN706 接线与模拟参考地。J16 的控制输出线在驱动器端物理断开，尤其是 PWM1–6、RELCON、ENCON、F_Reset。随后只接经验证的编码器及所需故障反馈和参考地。`CTRL_EN` 同时打开 U2/U3，物理隔离须由断开接线保证。按 R01 指南 B 段的手动装载顺序，用 R03 配套启动项将 R5_0 停在入口。在同一 Vitis Debug 会话的 XSDB Console `source` 本次生成的 R03 `prepare_control.tcl`，再调用 `an706_load_control_pl`。核对 FSBL、bit、隔离解除及 PS–PL 复位结果，确认 R5_0 仍停在入口，再手动 Resume。任一回执或路径不匹配即停止。[R01 启动及 QEP 接线](FIRST_BOARD_AN706_ZH.md)
2. **候选身份和初态。** Studio 连接后读取 `version`、`status`、`sample` 和 `diagnostics`。确认应用 `0x41585207`、AN706 profile 3、ADC schema 2、`an706_nominal=true`、`qep_feedback=true`。确认禁止锁存、未 ARM、无活动参考、反馈请求关闭，`rt_ctrl_enable=0`、`pwm_use_permission=0`、`active_enable=0`。schema 2 的 `words[78]` 为 CH4 活动配置版本。实际输出引脚无回读。
3. **真实零流下换算和校准。** 保持动力隔离及稳定辅助电源，确认三相实际零电流。按 `Ia/Ib/Ic` 对应 CH1/2/3，保持 U/V/W 与 PWM 接线原顺序。应用名义三相参数，活动掩码 7，增益幅值为 Q24 58182，默认三相正号。经独立实测确认方向后才变更该相符号，并记录已确认的三相有符号 Q24 值。同一 Studio 窗口重新连接 R03 时保留三相增益草稿。重开 Studio 或切换候选后回到 R03 时按三相正号初始化。生效增益与极性未回读。每次应用前逐相核对确认框中的 Ia、Ib、Ic，有疑问时选择「否」（默认选项），核对草稿后再应用。符号作用于扣除 Q16 零偏后的换算量。记录提交及生效回执，触发原三相 1024 点零偏标定，保存完成状态、采样数、活动版本及有效掩码。CH4/CH5 暂存系数为 0 且换算关闭，原码可留证。联合观测时 `foc_vdc_valid` 应保持 false。需要启用母线物理量时，CH4 和 CH5 须各有参考、增益和有效性验收，实际母线资格另行验证。[三相零偏操作及回读](FIRST_BOARD_AN706_NOMINAL_ZH.md)
4. **联合观测。** 保持 J16 输出线物理断开，明确启用编码器反馈。核对 `qep_buffer_requested=true`、接收器与 `qep_feedback_qualified`，同时记录三相配置版本、名义系数来源及同帧数值资格。采集静止及安全中间行程内手动小幅正反移动的数据，保存方向参照、位置、速度、编码器电角度、`qep_count`、`z_count` 和 `z_tick`。确认同帧三相及 QEP 均有效，编码器角只在资格有效时显示。编码器电角度未对齐，与控制用角分别解释。正方向默认 +1，位移从本次合格反馈建立的相对起点计算，Z 原始锁存另外保留。若物理方向与定义不一致，先保存证据，再在审查候选中统一校准方向链。冻结 R01 位流采用正向配置，逆向参数只用于独立离线验证和后续审查。
5. **结束和异常。** 记录结束前诊断并执行 STOP，核对 `armed=false`、`stop_pending=false`、反馈请求撤销以及 `pwm_use_permission=0`，底栏角度、位置和速度应失效。需清除三相配置时另发 CLEAR 标定并确认五路换算停用。若故障反馈、启动资格或接线状态异常，保持隔离、停止本段并记录原始回执。所有改接线均先停机并断电。

## T9.3 · MBDL4 无母线接口联调

V0.3 的 U1 处理六路 PWM，U2 处理 RELCON、ENCON、F_Reset，U3 处理编码器和 ERRI/ERRU。`PWM_EN` 控制 U1，`CTRL_EN` 共享 U2/U3。J2.7 RELCON、J2.8 ENCON 高有效。J2.9 F_Reset 在驱动侧空闲高，低后回高的上升沿清锁存。J2.19/20 的 ERRI/ERRU 低有效。驱动板 `ERR=ERRI AND ERRU`，RELCON 还受 ERR 互锁。预充电阻跨继电器触点，触点断开时仍须靠物理隔离保证母线无能量。接口板已有空载静态电平传输记录，驱动器侧执行留待独立验证。[V0.3 接口证据](https://github.com/kazecode666/J16-MBDL4-Module/blob/aa2191131ead9e4bc395a70cc2ecf94da2c199dd/docs/interface_evidence.md) · [空载静态记录](https://github.com/kazecode666/J16-MBDL4-Module/blob/aa2191131ead9e4bc395a70cc2ecf94da2c199dd/docs/writing/interface_board_static_test_record.md) · [原 DSP 指令及故障合同](../../../references/legacy/PMLSM_Hardware_Interface_Map.md#driver-enable-and-fault-interface)

**先评审单项 RELCON 候选。** R01、R02_NOMINAL、R03_UNIFIED 的六路外部 PWM、PWM_EN、RELCON 和 ENCON 均硬禁止。本轮准备的是独立测试方案，尚无放行 RELCON 的配套映像。候选审查需验证下列最小边界。

- 上电、下载、复位及空闲均撤销 RELCON。保留六路 PWM 和 PWM_EN、ENCON 硬禁止，F_Reset 保持空闲；`CTRL_EN` 只按经审查的反馈准备条件开启。
- 母线物理隔离且储能确认放电，电机动力断开，辅助电源条件和隔离接线核对完成。开启反馈后先确认同步有效的 ERRI/ERRU 均为高且驱动器处于正常前置状态。任何低电平、反馈失效或状态不明均保留禁止，原联锁保持有效。
- 仅接受一次明确命令，输出时限经审查且由本地逻辑约束。STOP、复位、通信丢失或超时、故障及反馈失效均撤销；恢复健康后保持禁止，下一次需人工明确请求。独立候选需在离线测试中逐项证明撤销及重连无自动启动。R03 的 QEP 联合反馈能力不改变此条件。
- 单项现场验证先保存禁止、请求和撤销的回执，并另外留存驱动器执行证据。若无可归因证据或出现异常，撤销、断电并记录 `NOT_RUN` 或未验证。下一次获准重新试验前核对隔离、故障原因和复位初态。

| 项目 | 驱动器侧可验收证据 | 状态 |
| --- | --- | --- |
| RELCON | 可归因的吸合及释放记录，优先经厂家定义的辅助触点或状态反馈。可记录继电器动作声作为现场观察，触点状态单独核对 | `NOT_RUN` |
| ENCON | 厂家定义的驱动允许反馈、状态指示或驱动器内部状态的明确变化；电平与 ACK 只记为接口证据 | `NOT_RUN` |
| PWM_EN | 本板 U1 OE 只表明转换器是否驱动。驱动器侧需有可核验的输入识别或实际禁止证据；无仪器或独立反馈时保留未验证 | `NOT_RUN` |
| F_Reset | 在辅助电源、允许条件及可清除的锁存状态均确认后，核对驱动器故障指示和相应 ERRI/ERRU 锁存变化。保留 RESET 前后报警及状态，清除后各使能仍禁止 | `NOT_RUN` |

## T9.4 · 软件行程保护

沿用 `Travel_Safety_Manager` 和原故障锁存。当前生成 C 中，实际反馈位置到达 ±110 mm 时阻止继续向外的最终速度参考，允许向内回退；直接 Iq 测试路径不经过这一级速度软限位。到达 ±120 mm（含边界）且位置有效时锁存硬行程故障。正常恢复需真实反馈有效、位置回到硬边界内、外部故障健康、PWM 请求为 0 且显式清除；PI_Reset、Init_Reset 和回到界内本身不构成清除条件。GEM3 的 ±110 mm 位置给定校验独立于实际位置行程保护。这里的软限位与硬限位均由软件实现，现场仍需物理隔离并避开机械端点。[生成控制代码](../../../generated/experiment/ax04b_r1_01/r5/AXU5EV_Motor_Control_System.c) · [原 MIL 限位和故障测试](../../../references/legacy/mil/PMLSM_MIL_Model_Notes.md#fault-injection) · [原生成控制行程测试](../../../simulation/tests/experiment/ax04_validate_travel_control.m)

后续若需现场验证行程逻辑，先确定可测的机械基准及安全中间行程，单独评审临时测试阈值与候选。断开动力后用手动移动覆盖正负边界、向内回退、取反后的坐标一致和 STOP，避开真实机械端点。记录测试配置、实际位置及锁存/恢复回执；结束后退回经审查的生产配置并复核其参数及身份。R03 联合纯反馈验证只记录实际编码器观测，软件行程触发的现场验证为 `NOT_RUN`。
