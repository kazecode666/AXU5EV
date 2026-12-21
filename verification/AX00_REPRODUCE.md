# AX-00 最小复验

工具实测：MATLAB/Simulink R2026b `26.2.0.3386108`，Vivado/xsim 2026.1，Python 3.14，PowerShell 7.6.5。使用本机已有安装，不升级或重装。以下从新仓库根目录运行；MATLAB每条命令是独立进程。日志和大数据输出到忽略的 `.runtime`。

```powershell
# 先将 matlab.exe 加入 PATH。以下命令从仓库根目录启动。
matlab.exe -batch "addpath(fullfile(pwd,'scripts'));ax00_run_case('frozen',0)"
matlab.exe -batch "addpath(fullfile(pwd,'scripts'));ax00_run_case('active',0)"
matlab.exe -batch "addpath(fullfile(pwd,'scripts'));ax00_run_case('frozen',1)"
matlab.exe -batch "addpath(fullfile(pwd,'scripts'));ax00_run_case('active',1)"
matlab.exe -batch "addpath(fullfile(pwd,'scripts'));ax00_compare"
matlab.exe -batch "addpath(fullfile(pwd,'scripts'));ax00_run_units('live')"
matlab.exe -batch "addpath(fullfile(pwd,'scripts'));ax00_run_units('alignment')"
```

每条命令检查退出码。标准工况显式设为1 mm、1.2 s、V5/A50，初始化文件的用户默认不变。比较每个同名信号完整时间与数据，不做插值、容差放宽或PI修改。历史 `coordination/reports/path_*.json` 保留当时的相对路径、信号和状态。现行 active 使用 `simulation/closed_loop` 和旧初始化转发，frozen 使用 p3 独立副本。新运行完整路径只写入 `.runtime/ax00/<kind>_<backend>/paths.json`。

**历史资产审计（不属于现行复验）**　`ax00_verify_assets.py` 仅适用于 2026-10-25 首次引入 [migration_inventory.csv](../coordination/reports/migration_inventory.csv) 的 AX-00 迁移版本（`feat: migrate accepted FOC baseline and verify independent AXU5EV project`）。它按当时清单核对工作树、暂存区和迁移来源，来源保护检查还需要本地快照和旧源。后续目录迁移和去重已改变清单对应关系，当前版本跳过此项。

RTL smoke（每次用新的输出目录；示例目录已存在时不要覆盖或删除证据）：

```powershell
python scripts/m3_build_scoreboard.py --manifest generated/legacy_m3_p3/manifest.json --golden verification/m3_foc/directed_probe_source_hex.csv --out .runtime/ax00/rtl_stage/manifest.json --case ax00_p3_smoke --mode normal --frames 17 --timeout-seconds 600
pwsh -NoProfile -File scripts/m3_run_xsim.ps1 -Manifest .runtime/ax00/rtl_stage/manifest.json -RunDir .runtime/ax00/rtl_run -Mode rtl -Case ax00_p3_smoke -TimeoutSeconds 600
```

短RTL只重放PR53已保存的17帧源向量并检查状态/位/协议，不在此重新运行HDL生成或长随机测试。原生generated TB只是历史载荷；本轮用独立计数scoreboard，不以普通成功marker冒充位检查。

完整4.2 s机电对齐未重跑；对齐chart单元使用原10000/30000/2000计数，比较normal/no_start/reset/fault/reset_after_done五个7 s工况。旧MIL/DSP和StudyL1仅参考，未整套重跑。固定FOC已有sin/cos参数量化warning保留，不以旧M2例外放行新的溢出或平台问题。
