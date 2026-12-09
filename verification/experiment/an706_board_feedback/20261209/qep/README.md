# QEP 无功率实机联调 · Q1
AN706 R01，J15保留ADC，J16恢复原编码器接口，按用户确认的输出及动力隔离条件执行。Q1静止功能PASS，动态方向、比例、实际Z通过、绝对零点及电磁相位尚未验证。
- Q1_EncoderStationary_Trend.csv：324条，35.7205s，9.0424Hz，SHA-256 6fe22b6ba5548afa0117a238683e8697c3b8dcd63ec0679ef583f3e780bad5a9。原件已在聊天环境独立读取，本分支暂未包含CSV原件，后续从用户本机按字节归档。
- 324/324 raw_valid、qep_buffer_requested、qep_receiver_ready、qep_feedback_qualified、position_valid、speed_valid、encoder_angle_valid；epoch=1，qep_count/position/speed/angle均0，ID/tick步进无异常，active_enable/valid_mask=0。Z_seen=true，z_count=0，z_tick=4741347106（PL时基约94.82694212s），全文件保持；未主动通过索引，不认定真实Z通过。
- 两端诊断words[25]非法跳变计数均0，words[24]累计位置均0。IRQ与ACK各增1705759，PL时差170.5759s，CONVST增1705758，冻结端点与实时端点差1槽；overrun保持136589，commits/rejects均0，PWM使用许可0。
- rt_fault从0x04变0x0D，分路可判定、ERRI低有效判故障、ERRU未判故障、聚合保护有效；未确定物理原因，不屏蔽保护，不宣称驱动板损坏。独立QEP资格有效。后续仅在输出和动力物理隔离、无实际异常时手动移动，真实功率前另行确认。
- 时间窗实际仅10/20/60s；显示窗选60s，记录时长独立控制，不为此新增功能。
- 两份80字诊断从聊天恢复并回读，非设备原始JSON导出字节。Q2/Q3先验证小幅手动正反移动及停稳，不改变电流配置、不修改代码。
