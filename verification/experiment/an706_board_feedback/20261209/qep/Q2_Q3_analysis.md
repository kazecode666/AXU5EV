# Q2/Q3 正反向移动实机验证
用户补传正确的 Q2_Q3_EncoderForwardReverse_Trend.csv，148条，SHA-256 e954d874e1ce07b817f2f2d6bba11dc00d413df047b09c6e026113b710120e8e。原件已在聊天环境读取并独立计算，尚未提交原件，后续从本机按字节归档。
- PL tick 26169730000 至26981450000，跨度16.2344s，平均观测9.05485Hz，间隔102.1–121.0ms。ID/tick模步进148条一致。
- 148/148 QEP请求、接收器、反馈资格、position/speed/angle及ADC raw_valid有效，epoch=1，encoder_version=0，measurement_fault=13，active_enable=valid_mask=0。
- 位置count从0至最大68290，最小-14277，结束-14265；最终诊断-14264，时间不同。名义位移峰值68.290mm，反向峰到谷82.567mm，速度极值+100.8/-86.6mm/s，结束0。实际物理正方向尚未由用户明确。
- 148/148位置与count*0.001一致（浮点误差<=7.11e-15mm）；phase=count mod30000全部匹配；angle=phase*2pi/30000最大误差1.170424e-10rad。Q7数字回卷通过，不等于真实尺度、极距或电磁相位验收。速度全部为0.2mm/s量化步长，正反符号及停止归零正常；9Hz记录无法逐槽独立复算5ms测速窗口，Q5计划Trace。
- Z锁存新事件：正向count21710、tick26417865994；反向count24463、tick26614223639，差2753count（名义2.753mm）。捕获行为已观察，真实索引位置/边沿重复性待Q6低速复核，不推断故障原因。
- Q1至Q2/Q3诊断跨度326.8172s，IRQ/ACK/CONVST各增3268172，overrun及非法跳变无新增，COMMIT/rejects=0，PWM许可0。QEP反馈独立，保护0x0D不屏蔽。Q2/Q3数字功能PASS；下一步Q4独立位移参考、Q5速度Trace、Q6索引、Q8 STOP。
