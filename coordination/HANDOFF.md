# AXU5EV 当前交接 · E4 四方向微动辨相

[kazecode666/AXU5EV PR #123 R6](https://github.com/kazecode666/AXU5EV/pull/123) · 2027-01-01 · Draft，待复审。分支 `codex/e4-alignment-and-speed-layout`，基线 2a0bb97。[时序、验收与风险](../verification/experiment/e4/review123/r6/README.md) · [提交](../verification/experiment/e4/review123/r6/commits.txt) · [配套](../docs/WORKSPACE_GUIDE_ZH.md)。

- **阻断 P1-1，禁止据此放行实机。** 96001/96002 在旧激励下同观测，旧判据误放。新窗口不再共用近似平行的方向。不同起点的两次局部响应仍不足以独立证明接线方向、全初相和 ±30°。020 的 +5 → −100.2 mm/s 已知，根因未证实。
- 实机源 1.192 → e4_11 → d6/package28 → app28，双核 ae70aec，Studio 6f62f20。原桌面 t11 入口。app27b 回退套件独立保留。不要混配。手动 Start、四向加两次校验，每窗 1200 拍，锁角 4800，DONE 7200，主机零给定首 RUN 7203。时序唯一源为 axu5ev_probe_timing.m。Studio 保留旧版解码、首故障、六窗分轮及自定义布局。
- 模型与 ERT、195 项计数输入 IRQ、双核构建、模拟回执和 23 项 Studio 回归通过。99552 撤权已越界，评分正确失败。未改 Hybrid，未跑对象、扫相或噪声扫描。新时序的停稳、真实瞬时峰速、可用电流、正负方向、起步、回零、换向和 ARM 最坏拍均 NOT_RUN。未接板、下载、上电、运动或合并。等待复审与另行授权。

## R5 历史

[PR #123 R5](https://github.com/kazecode666/AXU5EV/pull/123) · 2027-01-01 · Draft 等待复审。基线 6f6ab1d，原 t11 工作树和桌面入口。[结果与复跑](../verification/experiment/e4/review123/r5/README.md) · [配套](../docs/WORKSPACE_GUIDE_ZH.md) · [提交索引](../verification/experiment/e4/review123/r5/commits.txt)。

- 模型 1.191 → e4_10 → d6/package27b → app27b，双核 bac1925，Studio 2ab4f15。app27 在单计数扰动中误放，保留为失败证据。app26、app25b 各用独立回退入口。app23 的 launch.json 原有差异仍在。
- 仅离线。原四方向、固定两校验窗、手动 Start 和 4.2 秒保留。校验位移用撤流段 21 拍均值和四向共模修正。首个 RUN 停稳与全部保护保留。22252 行无误放，另 312 次单计数定向回放通过。2.1 kg 全部安全提前退出。低摩擦撤权后可能超过 3 mm。实机负载、重复性、#821366204 根因、真实网络及 ARM 最坏拍未知。
- Studio 新轮首拍故障不继承旧成功，重复锁存只记一次。隔离伺服拖选首次得到 0.12，预期 12，插桩及原断言复跑通过，原因待查。未接板、下载、上电、运动或合并。需另行授权。

## R4 历史

[PR #123 R4](https://github.com/kazecode666/AXU5EV/pull/123) · 2027-01-01 · Draft 等待复审。仍用 t11 和原桌面入口。分支 codex/e4-alignment-and-speed-layout，基线 d510e0f。[R4 报告](../verification/experiment/e4/review123/r4/README.md) · [测试证据](../verification/experiment/e4/review123/r4/checks.txt) · [提交索引](../verification/experiment/e4/review123/r4/commits.txt)。

- R4 实机模型 1.189 → e4_08 → d6/package26 → app26，A53 与 R5F e355b94，Studio 7cf50f2。app25b、package25b 与 app25b-studio-d510e0f 独立入口整套保留。两版清单各 26/26。app23 原有 launch.json 差异仍在。
- 手动 Start，四个定子方向、两个固定留出窗、42000 拍。缩短四向通流，利用撤流后位移。等 q 差分与四方向幅值核对横向和纵向分量。首个 RUN 测量通过才置成功位，历史按轮次隔离。原 5104 无误放，三组加密各 3600/3600，新增 132 保留组合无误放。正常最窄单端计数裕量约 0.534，不能推断抗噪性。正常最坏停止位置估算 4.289 mm，低摩擦压力例 5.964 mm。
- MIL、ERT-SIL、主机 IRQ、模拟 AXI、XSim 和双核构建已核验。Qt 原 77 项及补充后 80 项本次均无失败。历史两项超时与独立伺服首轮拖选异常原因未查明。现场初相、装配、网络、制动、噪声、实际最坏拍均未验证。未接板、下载、上电、运动、合并，需用户复审并另行授权。

## R3 历史

[PR #123 R3](https://github.com/kazecode666/AXU5EV/pull/123) · 2027-01-01 · Draft 待复审。继续使用 t11 的 `codex/e4-alignment-and-speed-layout` 和原桌面入口。[复现、验收、配套与回退](../verification/experiment/e4/review123/r3/README.md)。

- 当前配套为实机源 1.188 → e4_07 → d6/package25b → d6/app25b，双核 ed4d41f，Studio 166c09c。app25 因补充错角反例淘汰。旧 app24b 及配套 c182844 快照、app23 和历史实验保留。
- 两个非共线留出窗核对 q 投影。保留触发失败的完整窗口，按实际起点计算间隔。末窗看极差，DONE 核实测速。历史实验按本轮接管位显示。独立对象 5104 例，正常 228/228，放行 480，误放 0。压力 584 无候选、24 未知。最坏滑行估算 4.1143 mm，不能把 3 mm 过程监视当作机械停距保证。
- 本轮没有连接或操作板卡。真实初相、装配、负载、制动、ARM 最坏拍及实际心跳均未验证。等待用户复审和后续单独授权。

## R2 历史

[PR #123 R2](https://github.com/kazecode666/AXU5EV/pull/123) · 2027-01-01 · Draft 等用户复审。当前使用 t11 的 `codex/e4-alignment-and-speed-layout`，R1 起点 a6b81cf。见[离线报告与复跑命令](../verification/experiment/e4/review123/r2/README.md)及[配套清单](../verification/experiment/e4/review123/r2/manifest.json)。

- 实机源 1.186 → e4_05 → d6/package24 → d6/app24b，双核 709bf5f，Studio b51aaa6，桌面入口未变。app24 是中间构建，暂停与接管边界已在 app24b 修正。旧 app23、配套 Studio 快照和所有历史工作区保留。
- 228 个正常工况全部正确接管。608 个压力工况全部拒绝，含 8 个误拒。固定双窗校验无重试，拒绝后无自动启动。沿用 R1 速度三图和菜单修复。
- 现场磁极、两端余量、滑行、物理方向、相电流和实板 IRQ 最坏拍待核实。未连接、未下载、未上电、未实机运动、未合并。请先审查离线证据，不能据此放行现场运动。

## R1 历史 · E4 对齐复核与速度波形

[PR #123](https://github.com/kazecode666/AXU5EV/pull/123) · Draft 待用户复审。t11 分支 `codex/e4-alignment-and-speed-layout`，main 基线 `837187b`，交接 `17987cd`。[复核入口](../verification/experiment/e4/review123/README.md) · [四组比较](../verification/experiment/e4/review123/RESULTS.md) · [窗口证据和版本](../verification/experiment/e4/review123/STUDIO.md)

- 020 原件确认 +5 给定后 −100.2 mm/s 触发码 14。独立对象复现反极误接管，现场磁极仍未知。单角增流不消除盲点，两段 0.5/0.6 A 均未通过。候选仅限离线，未改实机控制链。**原 app23 风险仍在，禁止据此放行运动。**
- Studio 共享统计动作改由 Charts 持有，三个速度入口采用速度、相对位置、iq。桌面入口不变。原 Studio `85f286e` 另存。保留 d6 / e4_04 / package23 / app23 双核 `ae7901f`。现有 launch.json 与 R1 清单不同，启动文件及两 ELF 哈希相符，未改 IDE。实机 NOT_RUN。

## #122 已合入 main，以下为当时记录

### E4 心跳与长回复 R1

[PR #122](https://github.com/kazecode666/AXU5EV/pull/122) · Draft 待人工 Review。t11 分支 `codex/e4-heartbeat-reply-timeout`，基线 main `abadf0d`。[复盘、分层证据与最短复测卡](../verification/experiment/e4/review122/README.md) · [配套与回退](../docs/WORKSPACE_GUIDE_ZH.md)

- [R1 验收、双核清单及回退](../verification/experiment/e4/review122/r1/README.md) · 审查基线 `3f50ab9`，双核 `ae7901f`，Studio `bcfad78`。原入口不变。d6/app23.72feabb 配套独立的 app23-studio-3f50ab9。R1 补齐 ACK 开窗后协议栈内部续发受阻时的补推，修正行程与对齐页及退出告警。离线已复现该通信路径，现场 #9802 仍缺包序证据。保持 Draft，实机 NOT_RUN。

## #122 首轮记录

- d6 / e4_04（1.185）/ package23，app23 双核源 `72feabb`，Studio `681db37`，桌面入口不变。`app23.f8252c0` 与独立 Studio 快照配套回退。原 IDE 文件另存 `app23.f8252c0.ide`，app22、原 package 和 e4_03 保留。
- 9802 已组装，PC 读到 1460 B，缺当时的线上 ACK/序列和逐行写入进度。修正应用主动分轮，短心跳与长行分别验收。两版各 14100 次混合回环零超时，不能据此认定现场根因已消除。实机 NOT_RUN，禁止据离线结果启动或合并。

## #121 已合入 main，以下为当时记录

[PR #121](https://github.com/kazecode666/AXU5EV/pull/121) · Draft 待 Review。t11 分支 `codex/e4-alignment-speed-studio-live`，基线 main `474e8a9`。见[验证、截图与复测](../verification/experiment/e4/review121/r1/README.md)和[工作区入口](../docs/WORKSPACE_GUIDE_ZH.md)。

- d6 复用 PL、e4_04（1.185）和 package23，app23 双核 `f8252c0`，桌面入口不变。e4_03、原 package、app22 和独立入口保留。
- 无 PWM 输出或处于实际初始对齐时保留有效测速但不按幅值判停。有输出且非对齐时保留 ±100 mm/s 当拍判停。Studio 仅手动暂停和进入故障回看。018 的故障阈值来自旧版，同拍原始测速窗缺失。
- Review R1 基线 `37e0454`。首次请求 PWM 前按当拍速度复核，取消后须手动重新使能。Studio 保持两种时间基准下的视野，按首故障阶段和对应步骤取峰值，区分暂停与主动回看。见[上一轮交付](../verification/experiment/e4/review121/README.md)。
- 仅做离线验证。现场与板端操作均为 NOT_RUN。未合并。

## #120 已合入 main，以下为当时记录

**[PR #120](https://github.com/kazecode666/AXU5EV/pull/120) · Draft 待人工 Review**　t11 分支 `codex/e4-speed-tuning-position-kp` 同步 main `d55fa75`。第 11 节 P2-1、P2-3 已完成离线复核，待复审。第四阶段待用户决定，硬件 NOT_RUN。

[任务索引](tasks/e4_speed_tuning_position_kp.md) · [参数选择](../verification/experiment/e4/review120/design.md) · [双核、截图、验证与回退](../verification/experiment/e4/review120/r4/README.md) · [复测卡](../verification/experiment/e4/review120/CARD.md)

- d6 沿用，实机源 1.185 / e4_04 / package23 / app23，双核 `26c8b01`，schema 9。原桌面入口匹配。原 package / e4_03 / app22、旧 Studio 快照与单独入口保留。
- 速度 Kp、Ki、L、单次起步、位置 Kp 可手动应用，构建默认不变。整机重启后由同机同配套 Studio 在用户开反馈后分组恢复已采用值，普通重连只读板核对。整机断电对照和独立上电均待现场验收。在提交操作所属的目录保存已采用值。切目录不调参，普通重连读到的已有值不覆盖目录记录。STOP 后分组核对已受理的调参回读。软限行撤销同向候选，同拍换向保留向内候选，仍按原门槛启动。首选 A，备选 B。总随动质量、同段阻力、电角、ARM 耗时与 #119 现场通信仍待核实。保留 #118 启停、对齐和 CH5。没有实机下发或合并。

## #119 已合入 main，以下是原交接

**[PR #119](https://github.com/kazecode666/AXU5EV/pull/119) · 已合并**　t11 分支 `codex/e4-a53-link-studio-edit`，基线 [#118 已合并 3ad3ba1](https://github.com/kazecode666/AXU5EV/blob/3ad3ba145d742915648cbd2042a54a4b9bc2a5bd/coordination/HANDOFF.md)。

[任务索引](tasks/e4_a53_link_studio_edit.md) · [现场对时、回环与截图](../verification/experiment/e4/review119/README.md) · [app22 清单](../verification/experiment/e4/review119/manifest.json) · [配套与回退](../docs/WORKSPACE_GUIDE_ZH.md) · [Studio](../docs/MOTOR_CONTROL_STUDIO_ZH.md) · [接口](../integration/ps_pl/AX04B_INTERFACE.md)

- d6 / e4_03（1.179）/ app22，双核源 `53cdaa9`，schema 8。桌面入口仍在 t11。保留 app21 原件及独立回退入口，旧启动文件与清单有一处差异，见配套说明。保留另一工作树的模型和记录。
- 现场 #3677 按期发送后未取得完整回复。A53 修补 lwIP 已入队末段遇阻后的补推，保留 STOP 优先与原时限。原日志无法定责。017 低速停滞早于超时，未调整控制算法。
- 数字框恢复原生拖选。「速度响应」同屏对照速度、q、d。断线先复制通信明细，录制中断时查 `last_disconnect` 与 `link_context`。输出未知，历史值不能确认当前状态。现场复查与实机验证 NOT_RUN。

## #118 及更早版本

[操作卡](../verification/experiment/e4/review118/CARD.md) · [app19](../verification/experiment/e4/review118/README.md) · [app20](../verification/experiment/e4/review118/app20/README.md) · [app21](../verification/experiment/e4/review118/app21/README.md)

- app18 008/009 同轮实录确认故障 22 为关 PWM 首拍 B 相绝对值超过旧门槛，原件和 ZIP 在本机。app17 故障 17 见 [#117 记录](../verification/experiment/e4/review117/README.md)。不据此修改零偏、PI 或模型。
- app19 撤销单相静止电流判据，退出残速、参考及给定偏差仅告警。控制与输出回读及独立保护仍有效。两页上下使能各一次，按 PWM 实际逻辑核实。下使能回 READY，保留继电器及有效反馈与对齐。停止运动仍使能。未开记录也可人工确认应用同链 CH5。
- app20 在新位置节拍交接 HALT 和快速再使能。调试授权中断后，仅同次受理的 ENCON 开、PWM 关回读可触发一次 PAUSE。新使能回读确认后撤去上一轮告警，历史标记保留。同链同配套的最新合格 CH5 回读记录优先于待下发 P3。
- app21 复用速度环复位。READY 首拍可直接请求伺服，速度或位置模式在速度环实际采到复位后接管。HALT 不清积分。首拍再使能时恢复 PWM 后旧给定残留由 4/6 降为 0/6，延后 2 ms 对照仍为 0/6。[逐拍对照](../verification/experiment/e4/review118/app21/speed_pi.csv)记录模拟 PL 给定。
## 历史记录

[d5/app16 交接](https://github.com/kazecode666/AXU5EV/blob/b354031e1b08d4d5d6997f2fd17bb3c64a2b3a45/coordination/HANDOFF.md) · [d4 交接](https://github.com/kazecode666/AXU5EV/blob/4601fd70a9f70904b407c3364c9e6c8f7092fe2d/coordination/HANDOFF.md) · [d4/app15](../verification/experiment/e4/review114d/README.md) · [历史索引](tasks/e4_2_preparation.md)

**[app7 两次码 20](../verification/experiment/e4/e4_3a_app7_field.md)**　两次均已完成零偏，PC 未采到首故障帧的三相和。接表是否相关未确定。1.48 V / 481 count 只作观察。保留 [app6 的 −30 mm/s 速度保护记录](../verification/experiment/e4/e4_3a_field.md)。100 mA 三相和仅用于每次 1024 点零偏验收。通过后所有阶段只显示与记录，含正式预充、ARM、对齐、运行及退出。相峰值、速度和其他保护保留。第二轮 d4 已增加独立 RELCON 控制，由现场人工核实预充，一次点击请求。无自动判定，未核实不得请求。PS 更新许可，PL 强制关闭驱动和桥臂。实机 CH5 下发与回读待核，功率未放行。
**E4-3A 实机记录**　[两份 app6 记录](../verification/experiment/e4/e4_3a_field.md)分别锁存原因 23、原始码 8 和原因 14、速度 −30 mm/s。后者达到阈值，动子是否被碰未证实。清锁存与再上电灯灭据操作者报告，未取得该次重开的原始码。B 记录以通信超时结束，最终停机与物理断能待核。app6 当时未取得有效 CH5 点。禁止把 1.47 V、旧轮约 12 V 或名义 ADC 端电压当标定点。功率未放行。
