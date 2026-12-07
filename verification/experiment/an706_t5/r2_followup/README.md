# PR #78 · R2 收尾验证

基于 `c46ac185c55ff8610b251113753c1db5681371a5`，按 [R2 审查](https://github.com/kazecode666/AXU5EV/pull/78#pullrequestreview-6214473213)修订零偏回填和操作执行确认。[Studio 使用说明](../../../../docs/MOTOR_CONTROL_STUDIO_ZH.md#an706-无功率反馈实验) · [GEM3 接口](../../../../integration/r5_ethernet/MOTOR_CONTROL_GEM3_ZH.md)

## 零偏草稿和生效读回

零流标定成功需要三相均启用、三路活动版本与请求匹配、1024 个样本及完成标志。三相生效零偏从同一合格快照原精度回填。测试验证 100、−60、−20 count，随后通过实际 GEM3 请求再次 Apply，检查模拟 PL 写入值及活动读回。两路母线零偏和五路增益草稿保持输入值。清除后读回五路停用，草稿仍可编辑。重连从当前设备启用通道刷新草稿零偏，且保留本地增益。

## 操作执行确认

接受回执带控制器处理请求后的最近 IRQ tick。相差少于两个控制槽的诊断快照不能用于确认操作。Studio 每次操作分配独立编号，迟到的同类请求结果不会更新新操作。GEM3 C 回环覆盖点击后、请求到达前产生的历史拒绝和超时快照，以及回执后第一槽仍有历史状态的情况。新请求被拒绝时显示本次拒绝原因，即使控制器仍保留上次超时标志。

取消等待新快照的标定忙位解除。界面等待超时而标定仍忙时，显示执行状态未知，保留取消和 STOP，阻止发起新标定。STOP 发出时作废旧操作并清除在线位置和速度；界面先显示接受和等待确认。控制器在后续状态中确认未 ARM、停机待处理清除，且合格新快照证实反馈请求已撤销、标定停止后，显示控制器已停止和物理状态待测。覆盖等待期间断线。

## 回归和截图

| 环境 | 结果 |
| --- | --- |
| Windows 原生 Qt | 100% 和 125% 各 16/16，断言实际窗口 DPR 分别为 1.0、1.25 |
| GEM3 C 回环 | 7/7，回执时标、STOP 待处理与后续状态，含旧候选用例 |
| AMD Vitis 2026.1 Cortex-R5 GCC | 两个本轮变更编译单元通过，AN706 主编译单元 BSS 128,840 B，IRQ 函数静态栈帧 1,112 B |

| 窗口 | 100% | 125% |
| --- | --- | --- |
| 标定完成并回填零偏 | [截图](studio_100/an706-result.png) | [截图](studio_125/an706-result.png) |
| 超时后标定仍忙 | [截图](studio_100/an706-timeout-busy.png) | [截图](studio_125/an706-timeout-busy.png) |
| 取消请求已接受 | [截图](studio_100/an706-cancel-pending.png) | [截图](studio_125/an706-cancel-pending.png) |
| STOP 接受，等待确认 | [截图](studio_100/an706-stop-pending.png) | [截图](studio_125/an706-stop-pending.png) |
| STOP 执行确认 | [截图](studio_100/an706-stop-confirmed.png) | [截图](studio_125/an706-stop-confirmed.png) |
| 清除后的草稿和生效读回 | [截图](studio_100/an706-cleared.png) | [截图](studio_125/an706-cleared.png) |

Windows 截图来自真实 Studio 控件、GEM3 C 服务和模拟 PL 寄存器。模拟标定回执供操作流程回归。T6 的目标 ELF 链接、实板操作及 IRQ 截止实测为 `NOT_RUN`。PL、控制算法、控制调度与功率硬禁止沿用 [R1 与原 T4/T5 证据](../r1/README.md)。
