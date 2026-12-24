"""One immutable wire journal + one operator-editable E3 classification row."""

import csv
import json
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parents[2] / "verification/experiment/e3/record.csv"
STAGES = {"read": "初态核对", "buffer": "开关共享缓冲", "revoke": "请求及正常撤销",
          "stop": "提前 STOP", "expire": "本地到期", "clear": "明确清锁存及回高",
          "stop-only": "单独停机"}
REASONS = ("无", "STOP 或关闭缓冲", "故障变化或失锁", "IRQ 覆盖", "缺帧或无效",
           "其他联锁", "本地到期", "PL 拒绝")
DECISIONS = ("受理", "会话无效", "票据过期", "非空闲", "缓冲状态不符", "反馈无效",
             "ERRI 低", "ERRU 低", "双路低", "聚合禁止", "连续资格不足", "机会已用", "PL 未确认")
INPUTS = {"ERRI": "ERRI 低 / ERRU 高", "ERRU": "ERRI 高 / ERRU 低",
          "ERRI+ERRU": "ERRI、ERRU 双低", "HEALTHY": "ERRI、ERRU 双高",
          "AGGREGATE_FAULT": "聚合禁止", "UNQUALIFIED": "未取得连续资格",
          "BUFFER_OFF": "缓冲关闭 · 反馈无效", "INVALID": "反馈无效", "STALE": "过期 · 未知"}


def logic(bits):
    return (f"CTRL_EN {bits >> 5 & 1}   RELCON {bits & 1}   ENCON {bits >> 1 & 1}   "
            f"F_Reset {int(not bits & 4)}   PWM_EN {bits >> 3 & 1}")


def verdict(rows):
    last = rows[-1]
    if last["error"]:
        return last["error"] + ("\n已确认禁止态" if last["stopped"] else "")
    return "已确认禁止态"


def describe_event(row):
    event = row["event"]
    if event == "SAME_FRAME":
        return f"#{row['id']}  同帧 · 等待下一次发布，未计入有效样本   tick {row['sample']['tick']}"
    if event == "initial":
        return (f"初态 · armed={row['status']['armed']}   stop_pending={row['status']['stop_pending']}   "
                f"tick {row['first']['sample']['tick']} → {row['second']['sample']['tick']}")
    if "error" in row:
        return f"{event}  {row['error']}"
    label = f"#{row['id']}  " + ("STOP" if event == "command" else event)
    if event == "version":
        return f"{label}  {row['build_id']}   boot {row['boot']} / {row['net_boot']}"
    if "decision" in row:
        label += f"  回执 {row['decision']} {DECISIONS[row['decision']]}   tick {row['receipt_tick']}"
    if event == "sample":
        label += f"  tick {row['sample']['tick']}   {INPUTS.get(row['feedback'], row['feedback'])}"
    return f"{label}\n    {logic(row['e3_status'])}   ·   {REASONS[row['e3_reason']]}"


def write_record(path, record):
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=record)
        writer.writeheader()
        writer.writerow(record)


def save_session(root, rows, mode, action, cleared):
    project = action or {"read": "初态", "buffer": "反馈", "stop-only": "STOP"}[mode]
    folder = root / (rows[0]["utc"][:26].replace(":", "-") + "_" + project)
    folder.mkdir(parents=True, exist_ok=False)
    with (folder / "session.ndjson").open("x", encoding="utf8") as stream:
        for row in rows:
            data = dict(row, mode=mode, requested_action=action, cause_cleared=cleared)
            stream.write(json.dumps(data, ensure_ascii=False) + "\n")
    with TEMPLATE.open(encoding="utf-8-sig") as stream:
        record = dict.fromkeys(next(csv.reader(stream)), "")
    version = next(r for r in rows if r["event"] == "version")
    receipts = [r for r in rows if "decision" in r]
    samples = [r for r in rows if r["event"] == "sample"]
    record.update(项目=project, 阶段=STAGES[mode], 实验号=folder.name, 日期=rows[0]["utc"],
                  映像与应用版本=version["build_id"], boot=version["boot"], net_boot=version["net_boot"],
                  PC请求及IPC号=" / ".join(f"{r['id']}→{r.get('ipc_request_id')}" for r in receipts),
                  请求起止和receipt_tick=" / ".join(
                      f"{r['pc_start_ns']}–{r['pc_end_ns']} ns → {r['receipt_tick']}" for r in receipts),
                  源帧及IRQ=" / ".join(f"{r['sample']['tick']}→{r['irq_tick']}" for r in samples),
                  判定与原因=" / ".join(DECISIONS[r["decision"]] for r in receipts),
                  逻辑输出和撤销=" / ".join(logic(r["e3_status"]) + " " + REASONS[r["e3_reason"]]
                                      for r in receipts),
                  STOP后新帧=("已核对" if rows[-1]["stopped"] else "未知") if mode != "read" else "",
                  证据文件="session.ndjson", 控制器结果=verdict(rows),
                  接口实测="NOT_RUN", 驱动响应="NOT_RUN", 综合分类="NOT_RUN")
    for bit, key in enumerate(("ERRI前后", "ERRU前后")):
        record[key] = " → ".join(("低" if r["sample"]["measurement_fault"] & (1 << bit) else "高")
                                 if r["feedback"] in ("HEALTHY", "ERRI", "ERRU", "ERRI+ERRU")
                                 else "无效或未确认" for r in samples)
    record["继电器吸合和释放声音备注"] = ""
    write_record(folder / "record.csv", record)
    return folder
