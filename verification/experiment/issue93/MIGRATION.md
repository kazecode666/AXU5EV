## PR #95 本机目录迁移 · 2026-12-16

仅更新迁移说明及离线校验入口。三闭环 R1 开发按要求暂停，原 8854797 仍待修订，禁止据此上功率。

- D:/Project/AXU5EV/.runtime/t11_93 包含 8249 个文件，t11_93_drive 包含 7444 个。复制前后逐文件 SHA256 一致。更新路径涉及的 360 个文件原件存于 .runtime/migrate95/original_paths.zip，逐项复核无缺失。冻结包、日志、原始清单不改写。历史记录采用当时路径。
- PWM_TEST.bit、PWM_TEST.ltx 均在 D:/Project/AXU5EV/.runtime/t11_93/PWM_TEST/。原始工程在 t11_93/s2/project/scope.xpr。未修改 PWM_TEST 代码或重新生成位流。
- MBDL4_CONTROL 包在 D:/Project/AXU5EV/.runtime/t11_93_drive/MBDL4_CONTROL，完整工程在同级 B1/MBDL4_CONTROL 下的 hardware/project 和 vitis。预演工程在 t11_93/M2/T11_MOTOR。
- 三套包校验通过。Vivado 只读打开三个工程并检查综合源路径，控制台脚本成功加载。启动器在 Vivado 横幅前输出 Common 17-1257（创建目录 C 失败），随后三个工程均返回新路径，脚本打印 MIGRATION_PASS。未重新综合。T11_MOTOR 与 MBDL4_CONTROL 分别对照 afb21b7、8854797 的源文件快照通过 --check-startup，启动项使用 workspaceFolder。Studio 离线窗口初始化通过。未执行 JTAG、下载、实测或运动。
- 校验入口依赖本机 .runtime/migrate95/pr94、pr95 两份精简源码快照。项目原工作区分支未切换。所有本机产物均由 .runtime 忽略。D 盘根目录两个原件等待用户确认，暂未清理。

~~~powershell
& 'D:/Project/AXU5EV/.runtime/migrate95/verify.ps1'
# 加 -Studio 只启动界面
~~~

后续仅限控制器裸板，断开转接板、驱动线和母线，人工选择匹配的 BIT/LTX 并完成手动下载后，在 Vivado Tcl Console 中执行。可把 equal 换成 split 或 rotating，后者仅循环预设比较值。

~~~tcl
source {D:/Project/AXU5EV/.runtime/t11_93/PWM_TEST/scope_console.tcl}
scope93::run equal 60 J16_ONLY
scope93::stop
~~~
