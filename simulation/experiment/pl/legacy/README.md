# AN9238 两相采样 HDL 模型

[AXU5EV_Experiment_PL_HDL_AN9238.slx](AXU5EV_Experiment_PL_HDL_AN9238.slx) 逐字节取自 `c84ba4111abd5756ac4a2f9e9908a159539bcad7` 的 `simulation/experiment/pl/AXU5EV_Experiment_PL_HDL.slx`。该提交是合入 AN706 前最后一次保存统一 PL 模型的提交。模型保留两相采样与零偏校准、C 相重构、Encoder、Angle Selection、FOC 和 Duty Compare。

在 MATLAB 中，从仓库根目录执行以下命令。模型保留原工作区，参数和公共 HDL 生成依赖从实机路径显式加载。

```matlab
addpath('simulation/experiment/scripts')
axu5ev_experiment('generate_pl_legacy', ...
    fullfile(pwd,'.runtime','experiment','an9238_legacy_build'), ...
    fullfile(pwd,'.runtime','experiment','an9238_legacy_sources'));
```

生成目录须为新路径。只提取旧电流边界时使用 `axu5ev_experiment_pl_boundary('Current_Preprocess')`。默认 `generate_pl` 使用独立的 [AD7606 模型](../AXU5EV_Experiment_PL_HDL.slx)。T10 的逐拍检查与运行记录见 [Issue #91 验证](../../../../verification/experiment/issue91/README.md)。
