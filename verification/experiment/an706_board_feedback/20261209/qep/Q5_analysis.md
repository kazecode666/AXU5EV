# Q5 正反向速度 Trace 验证
原件在聊天环境独立读取，尚未提交原件，后续本机按字节归档。
| 文件 | SHA-256 |
|---|---|
| Q5_ForwardSpeed_Trace.ndjson | 0c94fed62714c2b3df392bedbddebf9ee6a6c4ccabc68d2d2da938816003758a |
| Q5_ReverseSpeed_Trace.ndjson | b3a1c85b6a5628e596ebf8b12a6caf6c46735a2d96d7152f97226af3cc9ab724 |

两组各256条，capture_id 2/3，full=true，duplicates=0，discontinuous=false，missed=4845 为抽取记录跳过槽，非ADC丢帧。首末跨度0.510s，255个间隔均2ms，500Hz，ID/tick一致。512/512 ADC raw_valid、QEP请求/接收器/反馈资格/位置/速度/编码器角度有效，epoch=1，active_enable=valid_mask=0，measurement_fault=13，reference_permitted=false。
| 指标 | 正向 | 反向 |
|---|---:|---:|
| 首末tick | 94834600000–94860100000 | 96068285000–96093785000 |
| 首末count | -71295→-36712 | 1339→-57333 |
| 位移mm | 34.583 | -58.672 |
| 速度范围mm/s | 54–84 | -129.2至-91 |
| 位移/时间mm/s | 67.80980392 | -115.04313725 |
| 速度梯形积分mm | 34.5878 | -58.7686 |
| 时间平均速度mm/s | 67.81921569 | -115.23254902 |
| 相对平均速度差 | 0.01388% | 0.16464% |

两组256点速度方向一致，255相邻位置差方向一致；全部位置=count*0.001、phase=count mod30000、角度误差<=1.19e-10rad、速度符合0.2mm/s量化。2ms位置差速度与相邻R5F速度平均值RMSE分别0.612/0.755mm/s，仅作不同窗口数字一致性参考，非严格5ms逐槽复算，非独立物理速度精度。未捕获启动/停止过渡，先前Q2/Q3已观察归零。
Q4→Q5诊断跨度308.0511s，IRQ/ACK/CONVST各增3080511，overrun保持136589，非法跳变0，COMMIT/rejects=0，PWM许可0。ID模差1540255500匹配tick。最终count=-102943，Z锁存24463、tick96060356472；本次两Trace内Z锁存各自恒定，之间有新事件且最终与反向Trace相同。Q5数字速度功能PASS，下一步Q6低速同向重复经过索引（不强制双向锁存相同，物理边沿待核实），Q8 STOP。
