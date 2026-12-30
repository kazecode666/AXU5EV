"""The controller's latched observation is independent of the two recorders."""
import json
from pathlib import Path

from PySide6.QtWidgets import QPushButton

from .archive import META, unused_file, write_manifest
from .diagnostic_values import first_cause, EXIT_EVIDENCE


def fault_snapshot(reply, identity):
    """Retain only values whose group belongs to this exact fault sample."""
    e, row = reply["e4"], dict(reply["sample"])
    if (not e.get("first_reason") or e.get("first_sample") != row.get("sample_id")
            or any(reply.get(k) != identity[k] for k in ("boot", "net_boot"))):
        raise ValueError("首故障与采样身份不符")
    groups = row["groups"]
    # A veto before the estimator/FOC leaves no matching controller frame.
    # Keep the group bits and the hardware latch. Never use a live substitute.
    if row.get("tick") is None:
        # PL trip registers survived, P2509 was already overwritten.
        for key in ("adc_quality", "adc_calibration_version", "active_enable", "cal_samples", "pl_sequence",
                    "phase_count", "qep_count", "z_count", "z_tick", "encoder_version", "encoder_angle_rad",
                    "offset_a_counts", "offset_b_counts", "qep_buffer_requested", "measurement_fault"):
            row[key] = None
        row["adc_lanes"] = [{"raw": lane["raw"] if row.get("raw_valid") else None}
                            for lane in row.get("adc_lanes", ())]
    if not groups & 1:
        for key in ("position_mm", "speed_mm_s", "position_ref_mm", "speed_ref_mm_s",
                    "position_loop_speed_ref_mm_s", "v_plan_mm_s", "adopted_tick", "v_limit", "v_pos", "ptp_tick",
                    "ptp_phase", "ptp_cycles", "ptp_leg", "command_revision", "mode", "alignment_state",
                    "selected_id_a", "selected_iq_a", "selected_speed_mm_s", "selected_position_mm",
                    "fine_phase_rad", "auto_phase_rad", "commit_version", "p0_version", "p0_target",
                    "fixed_angle", "stage_readback", "control_state", "quality", "fault", "stop_reason",
                    "host_status", "host_receipt_revision", "commit_target", "commit_result", "commit_accepted",
                    "accepted_version", "accepted_target", "reference_permitted", "host_ready", "alignment_done",
                    "speed_trip_enabled", "p0_valid", "pwm_receipt", "qep_feedback_epoch", "qep_feedback_qualified",
                    "adopted_revision", "adopted_mode", "adopted_angle_rad", "adopted_speed_mm_s",
                    "adopted_position_mm", "adopted_id_a", "adopted_iq_a", "adopted_ud_v", "adopted_uq_v"):
            row[key] = None
    if not groups & 4:
        for key in ("id_ref_a", "iq_ref_a", "ud_ref_v", "uq_ref_v", "electrical_angle_rad",
                    "foc_reference_version", "foc_vdc_v"):
            row[key] = None
    if not groups & 8:
        for key in ("ud_raw_v", "uq_raw_v", "ud_v", "uq_v", "id_a", "iq_a"):
            row[key] = None
    if not row.get("pwm_receipt") or not groups & 8:
        for axis in "uvw":
            row[f"duty_{axis}_q30"] = None
    if not e.get("first_speed_valid") or not row.get("speed_valid"):
        row["speed_valid"] = False
        row["speed_mm_s"] = None
    return dict(boot=reply["boot"], net_boot=reply["net_boot"], firmware_commit=identity["firmware_commit"],
                params=identity["params"], latch={k: v for k, v in e.items() if k.startswith("first_") or k in EXIT_EVIDENCE},
                sample=row)


class FaultCapture(QPushButton):
    def __init__(self, w):
        super().__init__()
        self.w = w
        self.clicked.connect(self.action)
        self.reset()

    def reset(self):
        self.key = self.saved = self.packet = None
        self.owners = []
        self.context = []
        self.follow_fault = False
        self.chart = None
        self.until = None
        self.hide()

    def observe(self, topic, data):
        w = self.w
        if topic == "connected":
            self.reset()
        if w.identity.get("e4_schema") not in (8, 9) or w.identity.get("read_only"):
            return
        if topic in ("status", "sample"):
            e = data.get("e4", {})
            if not e.get("first_reason"):
                if self.key and topic == "status" and e.get("first_reason") == 0 and e.get("state") != 11:
                    self.reset()
                return
            key = (w.identity["boot"], w.identity["net_boot"], e["first_sample"])
            if key == self.key:
                return
            self.reset()
            self.key = key
            # Pin the original recordings before requesting the sample. A
            # reply or retry can arrive after close or a new recording.
            self.owners = [cap for cap in (w.experiments.pc, w.experiments.trace)
                           if cap and cap.duration is None and cap.evidence and hasattr(cap, "record")
                           and all(cap.record["device"].get(k) == w.identity[k]
                                   for k in ("boot", "net_boot", "firmware_commit"))]
            rows = w.timeline.rows
            now = rows[-1][0] if rows else 0
            self.context = [r for r in rows if r[0] >= now - 10]
            self.until = now + 2
            p = w.position_page
            if w.tabs.currentWidget() is w.live and not w.pause_draw.isChecked():
                self.chart = w.charts
                w.pause_draw.setChecked(True)
            elif w.tabs.currentWidget() is p and p.view.currentIndex() and not p.pause.isChecked():
                self.chart = p.charts
                p.pause.setChecked(True)
            self.follow_fault = self.chart is not None
            self.show()
            self.setToolTip(f"#{key[-1]} · {first_cause(e)}。独立读取故障拍，缺少的组保持未知。")
            self.action()
        elif topic == "fault-sample" and self.key:
            self.setEnabled(True)
            self.setText("重试读取故障详情")
            if data.get("error"):
                self.setToolTip("尚无同拍记录。首故障锁存仍可查阅，点击重新读取。")
                return
            try:
                packet = fault_snapshot(data, w.identity)
            except (KeyError, TypeError, ValueError):
                self.setToolTip("记录身份不匹配，点击重新读取。")
                return
            row = packet["sample"]
            if row["sample_id"] != self.key[-1]:
                return
            self.packet = packet
            self.setText("正在保存故障详情…")
            tick = row.get("tick")
            self.setToolTip(f"采样号 {row['sample_id']} · tick {tick if tick is not None else '未知'} · 保存独立 JSON")
            self.action()
            if self.follow_fault:
                self.present()

    def append(self, timeline):
        if not self.key or self.until is None or not timeline.rows:
            return
        row = timeline.rows[-1]
        if row[0] > self.until:
            self.until = None
            return
        if len(timeline.rows) > 1 and timeline.rows[-2][1] is None:
            self.context.append(timeline.rows[-2])
        self.context.append(row)
        if self.follow_fault:
            self.present()

    def freeze_view(self):
        self.follow_fault = False

    def present(self):
        if not self.context:
            return
        c = self.chart
        tick = self.packet and self.packet["sample"].get("tick")
        c.fault_tick = tick
        c.show_rows(self.context)
        c.focus_tick(tick)

    def review(self):
        w = self.w
        tick = self.packet and self.packet["sample"].get("tick")
        if tick is not None and not any(row and row["tick"] < tick for _, row in self.context):
            for path, data in w.experiments.index.items():
                packet = (data.get("e42") or {}).get("fault_sample") or {}
                if (data.get("source") == "PC 趋势" and data.get("file") and packet == self.packet):
                    w.nav[2].click()
                    w.experiments.select_path(path)
                    w.records.locate_tick(Path(path), tick)
                    return
            w.report("本轮缺少故障前的有效曲线。首次故障详情已保存。")
        if self.context:
            w.nav[0].click()
            self.chart = w.charts
            w.pause_draw.setChecked(True)
            self.present()
        else:
            w.report("缺少本轮故障前后采样，仅能查看首次故障详情。")

    def action(self):
        if self.saved:
            self.review()
        elif not self.packet:
            self.setEnabled(False)
            self.setText("读取中…")
            self.w.send("request", "fault-sample")
        else:
            key, packet = self.key, self.packet
            owners = [cap for cap in self.owners
                      if (cap.evidence.report.get("first_fault") or {}).get("first_sample", key[-1]) == key[-1]]
            folder = owners[0].path.parent if owners else self.w.library.root / "首故障"
            self.setEnabled(False)
            for cap in owners:
                cap.evidence.report["fault_sample"] = packet
                cap.record["e42"] = cap.evidence.report

            def write():
                # The archive queue serializes checkpoints and finalization.
                # Patch only the packet, preserving the writer's final state.
                for cap in owners:
                    parent = cap.path.parent
                    record = json.loads((parent / META).read_bytes())
                    if record.get("round_id") != cap.record.get("round_id"):
                        raise ValueError("原实验清单已更换")
                    record.setdefault("e42", {})["fault_sample"] = packet
                    write_manifest(parent, record)
                folder.mkdir(parents=True, exist_ok=True)
                path = unused_file(folder, f"fault_{key[0]}_{key[-1]}", ".json")
                with path.open("x", encoding="utf8") as stream:
                    json.dump(packet, stream, indent=2, ensure_ascii=False, allow_nan=False)
                return path

            def done(path):
                if self.key == key:
                    self.setEnabled(True)
                    self.saved = path
                    self.setText("查看故障前后")
                    self.setToolTip(str(path))
                if any(self.w.experiments.selected() == str(cap.path.absolute()) for cap in owners):
                    self.w.experiments.show_entry()
                self.w.report("首次故障已保存 · 查看故障前后")

            def failed(message):
                for cap in owners:
                    cap.evidence.report.pop("fault_sample", None)
                if self.key != key:
                    return
                self.setText("重试保存故障")
                self.setEnabled(True)
                self.w.report(message)

            self.w.library.jobs.submit(write, done, failed)
