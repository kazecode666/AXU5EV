# Issue #83 · Studio 离线验收

审查基线为 `e9a5acd133c92cf61fc054eafc2dce9fbc0a4f75`。Windows 原生 Qt，Python 3.14.6，PySide6 6.12.0，pyqtgraph 0.14.0。100% 运行全套 17 项，125% 运行 2 项 AN706 专项，均通过。测试使用内存样本、归档记录回看及 127.0.0.1 C 回环。测试编译仅生成主机回环 fixture，Vivado/Vitis 构建为 `NOT_RUN`。

- 负码、有效零码、未标定但原码有效、无效数据留空；含 QEP、标定、STOP 和旧 profile 回归。
- 当前视野仅对有效样本统计，重复帧丢弃，tick 重启清除上一时基，PC 趋势回看分段。新平铺列可选，原 `adc_lanes` 和旧 CSV/NDJSON 格式可继续使用。
- 八路快照根据已有字 6–9 解包，错误码、CONVST、冻结帧身份及过期状态正确显示，恢复现有控制和通信计数与端点比较。
- [100% 全套日志](windows-100.txt) · [125% 专项日志](windows-125.txt) · [100% 带符号原码 Trace](trace-count-100.png) · [125% 名义输入电压 Trace](trace-voltage-125.png) · [100% 诊断快照](diagnostics-100.png) · [125% 滚动诊断快照](diagnostics-125.png)

从本 PR 的 worktree 根目录运行现有虚拟环境的 Python 模块入口。Issue #82 快捷方式和其当前审查版安装仍按原交付使用。

```powershell
& 'D:/Project/AXU5EV/.runtime/studio/venv/Scripts/python.exe' -m scripts.motor_control_studio
```

离线复现时在“实验记录”打开[修正后的原始 Trace](../../an706_board_feedback/20261208/raw/corrected/AN706_MBDL4_PowerOn_Raw_Fixed_Trace.ndjson)，选择 ADC 原码或名义输入电压预设。测试入口如下，125% 使用相同依赖，只运行两个 AN706 用例。

```powershell
$python = 'D:/Project/AXU5EV/.runtime/studio/venv/Scripts/python.exe'
$env:QT_QPA_PLATFORM = 'windows'
$env:QT_FONT_DPI = '96'
$env:QT_SCALE_FACTOR = '1'
$env:STUDIO_EXPECTED_DPR = '1'
& $python tests/test_motor_control_studio.py --candidate-root D:/Project/AXU5EV --output .runtime/issue83/review100/run --screenshots .runtime/issue83/review100/screens -v
$env:QT_SCALE_FACTOR = '1.25'
$env:STUDIO_EXPECTED_DPR = '1.25'
& $python tests/test_motor_control_studio.py --candidate-root D:/Project/AXU5EV --output .runtime/issue83/review125/run --screenshots .runtime/issue83/review125/screens StudioTests.test_an706_raw_observation_offline StudioTests.test_an706_feedback_diagnostics_and_trend -v
```

复验使用新的输出目录。AN706 实机、实际标定和任何功率动作均未在本次改动后运行。
