# 实机 PL 分立模型归档

本目录保存合并前的五个生成模型及两个工程算法库。文件保留 2026-11-30 迁移时的磁盘版本，供复查旧布局和引用关系。

实验分区生成使用 PL 总模型。MBDL4_CONTROL 正式 FOC 使用 [Motor_PL](../../../../simulation/MotorControl/Motor_PL.slx)。标定 A/B 分别保存自己的状态，两个实例采用相同的标定算法。更新两路共用的算法时需同步两处。 [PL 总模型](../../../../simulation/experiment/pl/AXU5EV_Experiment_PL_HDL.slx) · [实机模型说明](../../../../docs/AXU5EV_EXPERIMENT_WHITEBOX_ZH.md#6-pl-数值链与-hdl-生成边界)
