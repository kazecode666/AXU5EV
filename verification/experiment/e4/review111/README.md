# PR #111 · 三相零偏验收与 CH5 标定

**当前使用 d3/app9 和本 PR 的 Studio。** [双核清单](manifest.json) · [app7 两份现场记录](../e4_3a_app7_field.md) · [无母线操作卡](../E4_2_ZH.md) · [协议和首因](../../../../integration/ps_pl/AX04B_INTERFACE.md#e4-读表与窗口)

**实机 P3 吸合仍受限。** 当前可以进入独立模式，查看原码并正常退出。现场只有 P3 可测时，首次取点停在请求吸合之前。下图中的预充许可与继电器输出均来自模拟 PL，不能据此在 d3 上合闸。未进行下载、上电、实机或功率验收。

## 操作顺序

1. **开始本轮**　按操作卡核实隔离与零流后开启反馈。连续双高直接核灯，只有确认上电锁存且稳定为码 13 时才按本次编号单次 F_Reset。清软件锁存只回 STOP。应用采样参数 → 三相零偏，核对本轮版本和 1024 点。本轮已经生效的步骤直接跳过，PL 历史点数不能代用。
2. **打开 CH5 标定**　入口在实时控制左栏或设备状态 → 采样与校准。点“开启 PC 趋势”。缺记录、稳定段或资料时按行补齐，已有测点保留。默认页只需为每点填万用表实测 V，点“采集”。前两点预览增益和偏置，第三点只复核。点“重采”只替换这行，重新核对受影响的计算。
3. **测点分开记录**　直接测 DCIN1+ 对 MOT_GND 的原始数据可用详情里的历史趋势及游标取区。P3 是 DC1+ 对 MOT_GND，只有独立模式、已核实预充、逻辑吸合和现场触点确认同时成立时才能取点。释放时的 P3、计划电压、名义换算和 24 V 辅助下约 1.48 V / 481 count 均不能代填。
4. **独立 P3 流程（仅模拟通过）**　点“进入独立标定”，不用先做 CH5、行程对齐或 ARM。具备独立预充许可后人工请求吸合，分别核对请求、RELCON 逻辑和实际触点。保持 ENCON、PWM 关闭。空载稳定后按约 24 V、36 V 取两点，以约 48 V 独立复核。允许连续调压，不采调压、换档或触点变化期间的值。点“释放继电器并退出”，核对逻辑关，三相和三点数据保留。再次吸合需要新的预充依据。STOP、故障、预充许可丢失或失联撤销输出，重连不恢复。
5. **复核和保存**　展开详情。相同仪表和量程填一次，分档可逐行覆盖。补齐精度、不确定度、允许误差与依据。P3 另填有依据的触点压降上界。复核比较拟合和量化两种第三点绝对误差的较大值，加上仪表不确定度和适用的触点压降，须在允许误差内。G24 仍须匹配 51200。填测量链与量程标识，勾选复核 → 仅应用 CH5 → 确认一次。核对新版本、偏置、掩码 23/31 及原三相不变。配置回读、电压有效、FOC 资格和正式运行许可分别显示。撤销换算只撤 CH5。
6. **后续复用**　完成合格回读且有标识时自动写入实验根目录下的 `CH5标定/*.json`。新一轮全量配置会清 CH5 资格。三相通过后，点“复用匹配记录”，核对原三点、量程、增益、偏置和重算误差，再复核、仅应用 CH5、核对本轮回读。测量链标识、ADC 量程、工程、固件与参数必须匹配。更换硬件、量程或复核超差需重新标定。历史许可、触点确认和预充状态均不复用。未填标识时仍可在原记录查证，但没有可自动匹配的档案。

自动取点仅查看本次趋势末尾最多 10 个 PC 观测，使用同一配置、同一状态的连续稳定段。有效样本至少 2 点，剔除中断、切换、故障、削顶和明显斜坡。4 count 峰峰值根据 app7 短窗波动选取，只用于自动选段，不能证明仪表同步或稳压。换档和仪表稳定性由操作者核对。手动游标保留原区间统计。

### 默认页与详情页（离线合成数据）

![默认页，三行表读、采集和独立复核](ch5-default.png)

<details>
<summary>展开测量资料、取区和复核结果</summary>

![详情页，共用仪表和量程，独立复核及误差依据](ch5-details.png)

</details>

![模拟 PL，三点和单行重采，只有 RELCON 逻辑开](p3.png)

## 为什么 d3 仍拒绝首次吸合

[驱动板电路及测量链](../review109/CH5_ZH.md#测点与换算)中 P3 在 DC1+，CH5 采样在 DCIN1+，R90（47 Ω）跨在触点两侧。释放时二者可存在压差。要从 P3 表读和 CH5 原码证明压差，至少应能给出同一时段的上界

```text
|U_P3 − U_CH5(N)| + 表读误差上界 + CH5 整链误差上界 + 不同步影响上界
```

该上界须落在有依据的允许压差内。现有记录没有这条测量链独立于本次拟合的误差上界。R86 实装值、分压网络配对与容差、失调、地差、参考电压、仪表档位与时序均影响估计。[TL072 器件资料](https://www.ti.com/product/TL072)和 [AD7606 器件资料](https://www.analog.com/en/products/ad7606.html)只描述器件。名义 20 倍、理想 301/15、正式预充 1 V 判据、单个表读或等待时间都不能填补缺口。闭合后的触点压降复核也不能倒推吸合前压差。

此外，d3 的[采样有效性和功率分级](../../../../hardware/axu5ev/motor_control/rtl/top/ax03c_an706_observer.sv#L568-L573)、[继电器门控](../../../../hardware/axu5ev/motor_control/rtl/top/ax03c_an706_observer.sv#L727-L770)及 [AXI 禁止条件](../../../../hardware/axu5ev/motor_control/rtl/axi/ax04b_realtime_axi.sv#L181-L194)没有未 ARM 的独立 RELCON 输出通路。app9 不发正式 ARM 来代替标定。模拟许可和输出只在 `E4_HOST_TEST` 夹具中，部署版拒绝命令 26。没有新增人工放行项。

## 判定、记录与验证

- **只判一次**　每次零偏采集完成、点数和质量合格后，在切到 FEEDBACK 前判 `abs(i_sum) > 100 mA`。随后即使电机已接，待机、独立标定、正式预充、ARM、吸合、使能、对齐、READY、运行、暂停、退出均只显示、记录三相和。下一次校准重新验收。保留 `zero_ma` 的单相峰值低流判据、1.5 A 峰值保护、±30 mm/s、行程、采样有效性、版本、掩码、驱动故障、通信看门狗、STOP、44～50 V 正式预充和 FOC。
- **首因**　码 20 需校准阶段与子码证据。码 24 表示配置异常，25 表示采样异常。记录当时阶段、触发项、有效位和同帧有符号三相和。单相峰值与直流电源电流另计。app7 首故障号 3260384500 和 3822437704 在两份趋势中均无对应帧。单相峰值 38.916 和 47.325 mA 不能证明三相和超限，接表因果未定。
- **C 与双核回环**　[针对性输出](offline.txt)。27 个 C 场景覆盖 Q24 边界、重新校准及正式连续流程。有符号 Q24 整数 ±1677722 拒绝，+1677721 可通过。验收下一帧开始注入 +125/−150 mA，两种符号均覆盖状态 1 和 3–10。相峰值 200 mA 时卸流仍等待。另核对断开、重连、STOP 抢占、预充丢失和双核混配。
- **Studio**　50 项 Python/Qt 测试通过，其中 4 项为流程联调。Qt 与双核 C 回环用模拟 ADC 注入约 +125/−198 mA，校验瞬态与持续值、趋势、应用/撤销、正式运行及暂停退出。独立 P3 回环覆盖未预充拒绝、确认前拒采、仅 RELCON、三点与单行重采、退出保留、重新配置后复用回读和 STOP。正式流程只在测试内模拟台架审核。没有写入实际放行记录。
- **边界**　实机下载、上电、P3/CH5 测量、物理触点、实际 PWM、ARM 实测、实板功率与时序均为 `NOT_RUN`。未改 RTL、生成算法或参数。未重新综合和布线，清单内时序来自已有 d3 报告。

## 版本与入口

仓库 `kazecode666/AXU5EV`，[PR #111](https://github.com/kazecode666/AXU5EV/pull/111)，分支 `fix/e4-3a-feedback-current-sum`。Studio 提交 `ed1ff60b796477b1bc392ce0e909e7a6e4d9f0a2`。两核固件提交 `94483795eb5a009a5d5919d1793f57d37f2402b7`。A53_0 为 `app9/network/build/network.elf`，R5F_0 为 `app9/control/build/control.elf`。schema 5，ABI `0x45340005`，App `0x45344105`，PL `0x45345003`。已核对 26/26 项，[清单](manifest.json) SHA-256 为 `ba760e7007419bc901b93b89db94ef7d9d6a090f681b7977f4742448b5182100`。

- **Vitis 2026.1**　工作区 `D:/Project/AXU5EV/.runtime/e4/d3/app9`。另获授权后按[一键 Debug](../../../../README.md#首次设置一键-debug)在 FLOW → network → Debug → Open Settings 复制原手动项 `MBDL4_E4_Unified_Manual`，核对 Program Device、d3 BIT、FSBL 和 app9 两个 ELF。原包 Program Device 关闭。app8、app8b、app8c 是更新任务前的中间构建，请勿用于实验。
- **桌面**　`Motor Control Studio.lnk` 从 `C:/Users/lww/.codex/worktrees/t11/AXU5EV` 启动下述 Python 和 `-m scripts.motor_control_studio`。已隔离设置、禁止连接并离线试启。保留 `D:/Project/AXU5EV` 的本地模型与实验原件。
- **回退**　保留 app7 两核与现有一键项，原启动文件已由现场勾选 Program Device，实际 SHA-256 为 `b976fa6cd1298b1f6618e7a7854075113285da52e3ca7a4286b1d0712057c1af`。构建前后 30 项一致，含 app6 启动文件。app7 Studio 快照 `D:/Project/AXU5EV/.runtime/e4/app7-studio-82b29b3` 已离线试启。禁止混配。

<details>
<summary>本轮离线验证命令</summary>

```powershell
$py = 'D:/Project/AXU5EV/.runtime/studio/venv/Scripts/python.exe'
$cc = 'C:/ProgramData/MATLAB/SupportPackages/R2026b/3P.instrset/mingw_w64.instrset/bin/gcc.exe'
$env:PATH = (Split-Path $cc) + ';' + $env:PATH
$env:PYTHONPATH = 'tests;.'
$env:PYTHONUTF8 = '1'
$env:QT_QPA_PLATFORM = 'offscreen'
$out = ".runtime/e4/review111/" + [guid]::NewGuid().ToString("N")
& $py tests/test_e4_control.py --cc $cc --output "$out/c" --cases reset-high reset-recover reject-config deny-cal cal-sum cal-mask feedback-sum feedback-invalid feedback-version ch5-relay ch5-stop ch5-loss ch5-timeout formal-sum no-bus zero-version precharge feedback-speed- current r5-current travel feedback-torn feedback-recal speed-run speed-ready fault timeout
& $py tests/test_e4_pair.py --cc $cc --profiles .runtime/e4/r13/profiles --output "$out/pair"
& $py -m unittest -v test_e42_recording test_ch5 test_ch5_form test_ch5_session.Session.test_reconfigure_and_clear test_ch5_session.Session.test_disconnect test_ch5_session.Session.test_stop_apply_before_sample
& $py -m unittest -v test_e42_flow.Flow.test_ch5_relay_only test_e42_flow.Flow.test_independent_bus test_e42_flow.Flow.test_direct_high test_e42_flow.Flow.test_power_current_sum
& $py tests/test_e4_studio.py E4Studio.test_default_ack_fault_new_feedback E4Studio.test_first_speed_validity
& $py -m unittest -v test_e4_handshake.Handshake.test_prior_abi_timeout_and_reconnect
& $py scripts/check_a53_ro.py --e4 'D:/Project/AXU5EV/.runtime/e4/d3' app9
```

封装时在固件提交运行 `verification/experiment/e4/firmware.ps1`，Base 为 `D:/Project/AXU5EV`，Candidate 为其下 `.runtime/e4/d3`，Run 为 `app9`，Vitis 为 `E:/AMDDesignTools/2026.1/Vitis/bin/vitis.bat`。重建须使用新目录，复核现成清单只需最后一条命令。

</details>
