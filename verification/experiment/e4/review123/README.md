# PR #123 离线复核

完整任务、方案比较及验收要求见 [PR #123 正文](https://github.com/kazecode666/AXU5EV/pull/123)。基线为合并 PR #122 的 `837187b8b83a947805f0df5e1d74b6f528792e08`。目录内只有离线脚本和复核结果，原始实验文件保留在本机。

在可信的仓库根目录运行，第一条命令将占位符替换为实验原件所在目录。

```text
python verification/experiment/e4/review123/check_821366204.py "<本次实验原件目录>"
python verification/experiment/e4/review123/axu123_qt_probe.py . --check
```

## 反向超速记录

[记录复算](check_821366204.py) 仅使用 Python 3 标准库，按文件摘要核对 `experiment.json`、`trend.csv`、`fault_131203_821366204_001.json` 的原始版本。对照 [复算结果](record-check.txt) 核查实际采用时刻、运动方向和控制器限幅。保留无效通道空值，采用角下的推算电流单列。复算无法确定真实磁极相位。请按任务书 P1 另做独立模型四组对照。

## 波形布局

[Qt 探针](axu123_qt_probe.py) 提取可信源码方法，以真实菜单、替身图表离屏复核。使用桌面入口的 PySide6 解释器并记录版本。已有结果使用 PySide2。

- [合并基线](qt-src.txt) 的 `source` 在第二次构建菜单时失败，退出码为 1。
- [临时改动](qt-fixed.txt) 让 Charts 持有统计动作，再将动作加入菜单。两项 `source` 测试各通过 10 轮，退出码为 0。临时改动仅供对照，尚未应用到正式源码。
- `old-owner` 故障对照仍会报错，`--check` 核对 `source` 与 `stable-owner`。仍需按 P2、P3 验证正式窗口、连续移动、重启恢复及速度、相对位置、iq 三图预设。

保留保护和现有通信时限。离线执行，不连接板卡、不下载、不上电、不运动。结果按实际环境回填，未执行项填写 `NOT_RUN`。
