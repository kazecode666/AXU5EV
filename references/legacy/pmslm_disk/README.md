# PMSLM 磁盘来源

AX-00 当时独立采集了 MIL/DSP 库和 PMSLM 工程磁盘快照。原始清单见[迁移记录](../../../coordination/reports/migration_inventory.csv)。磁盘快照的 13 份文件可按下述两组取齐。

- 本目录独有 [MIL 库](PMLSM_MIL_Library_Sim.slx)、[三环设计](design_PMLSM_three_loop.m)、[S 曲线](pmlsm_scurve_profile.m)。
- 其余 3 个模型、5 个初始化脚本和 2 份说明与 [mil](../mil) 逐字节一致，共用该目录。M1B 直接读取其中的控制库和 MBDL4 模型。初始化脚本按自身位置查找同目录依赖。

仅在独立历史会话，从仓库根显式添加两处。不要与现役闭环同名脚本混用。需还原扁平快照时，复制上述 3 份和 mil 的 10 份到新的本地目录。

```matlab
legacy = fullfile(pwd,'references','legacy');
addpath(fullfile(legacy,'mil'),fullfile(legacy,'pmslm_disk'));
```
