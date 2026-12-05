# Studio V2.2 · 系统诊断字段

诊断由一个手动 GEM3 `diagnostics` 请求取得。PL 冻结 80 字、R5 读取最近实时帧和累计计数、独立 PWM 从机回读三者各有时序边界。底栏和诊断页的在线位置和速度继续取原有业务轮询。身份以固件 `version` 为准。词义以 [AX-04B 帧合同](../../../../integration/ps_pl/AX04B_INTERFACE.md)、[AX-05A 在线接口](../../../../integration/ps_pl/AX05A_ONLINE_ZH.md)、[驱动接口定义](../../../../references/legacy/PMLSM_Hardware_Interface_Map.md) 和对应 RTL/C 为依据。

| 分区和显示项 | 来源与单位 | 有效性、时效和缺失显示 |
| --- | --- | --- |
| 功率缓冲使能 PWM_EN、继电器控制 RELCON、驱动使能 ENCON、驱动复位 F_Reset_n | 冻结 word 78 [7]、[8]、[9]、[10]。前三项高有效，复位低有效 | 需 word 77 扩展标识 `0x41583501`。各位独立显示 PL 输出逻辑。前三项为高或 REAL 的 F_Reset_n 为低时，页首显示上次读回的异常并提示停止实验。缺扩展显示“无输出逻辑回读”，物理引脚和继电器状态待测 |
| 控制与反馈缓冲 CTRL_EN | 冻结 word 78 [11]。R5 收到请求后的寄存器状态 `rt_ctrl_enable` 单列 | 高电平同时开 U2 控制输出及 U3 反馈输入。请求与冻结输出不同时，提示可能存在时间边界或门控，保留两值 |
| PWM 快速禁止、参考有效、参考请求 | word 78 [6]、[5]、[4:0]。低五位依次 PWM、RELCON、ENCON、F_Reset、缓冲禁止请求。R5 参考请求另取 `rt_drive_flags[1,4,5,6,7]` | PL 需同一扩展标识。R5 需 `status[6]` 已见实时帧。参考包许可位、最终输出及 R5 请求分别查看 |
| 驱动故障 ERRI、ERRU | `rt_fault[0:1]` 来自 R5 最近实时帧。低有效输入在置位时被判故障 | `status[6]` 须有实时帧。REAL 输出冻结 ID/tick 对上且请求/输出一致后，明确缓冲关闭的故障判定或呈现缓冲开启时的输入判定。不同身份或不一致时保留原始判断并提示来源差异。SELFTEST 的外部输入不参与判定 |
| STOP 原因 | `stop_reason`，R5 `StopReason` 枚举 0–10 | 同一请求的 R5 读回。未知值显示“未知代码 (n)” |
| 累计编码器计数、Z 已见、Z 锁存计数和时间、非法跳变 | 冻结 words 16、2[10]、17、18–19、20。位置计数为 signed int32，tick 按 50 MHz 转秒 | 计数来自接收器数字值，word 2[9] 表示接收器就绪。Z 未见时留空锁存值及时间。非法增量要求两个冻结端点帧身份合理、计数单调且 R5 端点可比 |
| 编码器电角、FOC 控制角 | 冻结 words 32–33 和 51–52，signed Q32 rad | 编码器使用 word 2[11]。FOC 要求 word 41[2:1]=01 且 42–44 与 3–5 同身份。REAL 的数字就绪和角度有效位不代表已验证物理输入 |
| FOC 参考值编号 | 冻结 word 45，FOC 捕获的参考传输版本 | 和 FOC 控制角同一匹配规则。无匹配时显示“—” |
| 位置、速度 | 在线 `sample.position_mm/speed_mm_s`，mm 和 mm/s | PS 组和各自有效位，采用全局栏相同的 0.75 秒、重复 tick、断线与重启规则。显示在线来源，REAL 物理反馈未确认 |
| ADC A/B 原码、零偏、OTR、零偏样本数及标定编号 | 冻结 words 6–7、11–12、2[3:4]、13–14、15。原码 count，零偏 signed Q16 count | 原码按 2[0:1] 分路，零偏按 2[5:6] 校准完成分路。OTR 是该帧状态，协议无累计 OTR 次数。13–14 是校准积累 |
| 相电流 A / B / C | 冻结 words 8–10，signed Q24 Apeak | `word2 & 0x1ff == 0xe7`，覆盖成对捕获、两路校准、有效、无 OTR 和无饱和。C 相以 Ic = −(Ia + Ib) 计算。无效留空 |
| PL 诊断读数对应的采样、R5 最近处理的采样 | `rt_sample_id/rt_tick`，PL 冻结 words 3–5；两处 50 MHz tick 转秒 | 各自分列，R5 未见首帧时显示等待 |
| IRQ、精确 ACK、COMMIT、overrun、reject | 现有 R5 请求读回 `irq_frames/exact_ack_count/commits/overruns/rejects` | 累计和增量分列。首个端点、身份不同、tick 或计数不单调时增量无效。无独立启动 ID 时无法证明两次手动读取间一定没有重启。overrun 计数新增未应答事件，旧未读银行仍保留 |
| PWM 周期、上下管开通死区 | 独立 PWM 从机 `pwm_period/pwm_deadtime`；`0x40` 整周期，`0x44` 低/高半字分别为上管/下管，100 MHz 名义时钟 | 无周期读回时留空。有效周期是配置值，与实际功率输出无关 |
| 内部 PWM 使用许可 | 独立 PWM 从机 `pwm_use_permission`（`0x24`），bit 6 总许可，bits 0–2 为 A/B/C 上管，bits 3–5 为 A/B/C 下管 | 有 PWM 配置读回时解码，缺配置或越界返回“未知”。总许可关闭时六路均受禁止，部分许可列出具体桥臂。和 PL 引脚 PWM_EN、快速禁止及比较值生效分别显示 |
| PWM 比较、采用和逻辑占空比 | 独立 PWM 从机 `pwm_receipt_coherent/pwm_adopted_sequence/pwm_compare` | 回读一致、完成且比较不超半周期才展示。按 `compare/(period/2)` 算死区前的内部逻辑占空比，物理占空比待测 |
| Ud、Uq | PL 冻结 words 75–76，signed Q20 V | 需 DQ 扩展、FOC 同帧捕获有效及 PWM 采用资格位 word 41[0]。为计算电压，端电压待测 |
| 高级诊断和复制 | 完整 `diagnostics` JSON（含 80 字）、会话 identity 及最后命令 reply | 同一会话保留最新手动快照及最后回执，各自独立。可复制。断线或检测到采样时代重置后清空相应证据 |
