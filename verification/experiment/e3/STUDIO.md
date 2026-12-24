# Studio 3 · E3-1 离线验收

> 本页保留 `226d401` 的首版结果。当前界面、同帧处理和现场进度见[本轮复核](STUDIO_P2.md)。

2026-12-24 · [kazecode666/AXU5EV #106](https://github.com/kazecode666/AXU5EV/pull/106) · `codex/e3-mbdl4-interface` · Draft 待复审

| 依据 | 提交 |
|---|---|
| 整口 PL、双核固件及启动项 | `7739dc8ea05bf476a4280d8a80c35272cd2fd16a` |
| 固件与上位机协作规则 | `9165a836024741cb99498f9952036a1d19f0a3f5` |
| 同步主线已合入的 #105 Studio 3 | `e4275d525b27e7f378b70b6499c4b0a3361648cf` → `5c6781922c23d87b74921d8f0a20d14c667b6ba5` |
| Studio、共享操作流程与 GUI 测试 | `27c198329ac26118790b64dd2484839d2d6100e8` |

## 入口和界面

Windows 桌面原快捷方式使用 Studio 虚拟环境的 `python.exe -m scripts.motor_control_studio`，原起始位置指向 E2 工作区。备份后仅将起始位置切到 #106 工作区。实际经该快捷方式离屏启动，进程内核对工作目录、模块文件、整口 build ID、四个单项按钮及窗口标题“AXU5EV Motor Control Studio 3 · 支持 E3 整口”。启动时无连接线程，连接按钮可用。检查过程禁止网络连接。快捷方式为本机设置，迁移或移除工作区前需改到保留此版本的仓库根目录。恢复备份可回退桌面入口。

[实时控制](../../../docs/studio-v3/e3-main.png) · [模拟 ERRI 低拒绝](../../../docs/studio-v3/e3-rejected.png) · [回看及独立填写](../../../docs/studio-v3/e3-history.png) · [现场操作卡](CONTROL_ZH.md)

## 界面和协议

在 Windows、Python 3.14.6、PySide6 6.12.0、pyqtgraph 0.14.0 下运行。用 MinGW 编译仓库现有双核 C 夹具。由 [Qt 界面测试](../../../tests/test_e3_studio.py)点击真实窗口控件，沿 Studio 后台线程和原客户端序列化请求，在进程内把套接字替换为 C 服务。PL、输入、电平、时钟推进均为模拟。截图由窗口直接抓取。以下为一次运行的 PC 请求号和控制器回执，轮询数量会影响编号。

| 操作 | 开缓冲 / 单项 / 结束 | 观察 |
|---|---|---|
| 连接及切页、恢复布局 | 无输出请求 | 等待版本有效，核对双核、身份、能力、参数和推进的两帧。旧单项与错误字段被拒绝 |
| 单测共享缓冲 | 56 / 无 / 59 STOP | 两次取样，没有三项动作 |
| RELCON | 66 / 69 / 71 撤销 | 逻辑 0xE1，撤销原因 1 |
| ENCON | 78 / 81 / 83 STOP | 逻辑 0xE2，提前 STOP 后原因 1 |
| ENCON 本地到期 | 90 / 93 / 95 STOP | 静默后读状态，原因 6 |
| F_Reset | 102 / 105 / 107 STOP | 逐次勾选才可确认，携带 CAUSE_CLEARED，逻辑 0xE4，后续回高，无使能 |
| ERRI 低且 bit6 为 1 | 114 / 无 / 116 STOP | 主机拒绝 ENCON，原样本、拒绝原因、STOP 与后续帧均可回看 |

四项 E3 GUI 用例通过。测试断言开缓冲及动作各自紧跟相应 sample，六个票据值逐项一致。正常结束核对回执、后续新帧、逻辑归零、缓冲关闭和 stop_pending 清除。另测开缓冲回包在途时切页 STOP，下一请求为 STOP，未发 RELCON，重连未重放。初态 stop_pending 异常时禁止动作，STOP 后仍未清除则按未知处理。模拟 ENCON 回执丢失时仅发一次，提示独立断能，保留失败日志。回看、手填分类和导出通过，导出的日志与原始日志字节一致，接口实测与驱动响应仍为 NOT_RUN。

兼容性简查通过 `StudioTests.test_a53_read_only` 和 `StudioTests.test_e2_dual_studio`。共享操作流程另经 [C 服务直接调用](../../../tests/test_e3_control.py)验证三项动作、复位确认和低锁存拒绝。自审核对 E3 独立分派、旧操作隔离、断开与 STOP 优先、单连接和无重试，工作区差异检查通过。固件、PL 和启动项无改动，沿用[原构建与时序结果](RESULTS.md)，未重建 bit/ELF 或重跑全套回环。

## 仅供开发复跑

在仓库根目录使用装有 Studio 依赖的 Python 和本机 GCC。兼容性简查仅使用测试机本地模拟服务。

~~~powershell
$env:QT_QPA_PLATFORM='offscreen'
$run=Join-Path '.runtime/e3' ([guid]::NewGuid().ToString('N'))
$env:E3_STUDIO_DIR=Join-Path (Get-Location).Path (Join-Path $run 'studio')
python tests/test_e3_studio.py -v
python tests/test_motor_control_studio.py --output "$run/compat" -v StudioTests.test_a53_read_only StudioTests.test_e2_dual_studio
python tests/test_e3_control.py --cc $env:MC_GCC --output "$run/direct"
~~~

**现场全部 NOT_RUN。** 复审后由操作者另行安排实际双核启动、整口共享缓冲切换、六路 PWM 全程禁止、7/8/9 脚边沿、继电器吸合和释放、驱动允许退出、清锁存前后、停机及恢复。低速波形、ACK 和声音均不足以判定驱动响应。
