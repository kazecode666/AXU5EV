"""Independent, post-receipt checks for E4 STOP and normal END."""

from scripts.motor_control_client import Action


RESULTS = {"pending": "待确认", "unknown": "未知", "conflict": "待查", "passed": "核对通过"}
HEALTHY, RESET_LOW, LATCHED = 1, 256, 1024
CAL_BUSY = 1 << 12
SAMPLES_PER_IRQ = 500


def _uint(x, bits=32):
    return type(x) is int and 0 <= x < 1 << bits


def _ahead(x, base):
    return 0 < (x - base) % 2**32 < 2**31


def _readback(row, sample):
    """Retain actual wire values. Separate the R5F target from PL logic."""
    fields = ("sample_id tick qep_buffer_requested qep_feedback_qualified measurement_fault adc_quality "
              "raw_valid active_enable valid_mask cal_samples" if sample else "armed stop_pending drive_status")
    point = {k: row.get(k) for k in ("id boot net_boot r5_frame " + fields).split()}
    e4 = row.get("e4")
    if not isinstance(e4, dict):
        e4 = {}
    point.update({k: e4.get(k) for k in ("state", "target", "flags", "first_reason", "cal_version",
                                         "reset_epoch", "reset_fault", "exit_sample", "relay_off_sample")})
    bits = e4.get("drive_status")
    point["drive_status" if sample else "e4_drive_status"] = bits
    point["pl_logic"] = (dict(stage=bits & 7, relcon=bool(bits & 1), encon=bool(bits & 2),
                              pwm_en=bool(bits & 8), f_reset_low=bool(bits & 64)) if _uint(bits, 8) else None)
    return point


def _idle(p, sample):
    """Treat malformed fields as missing, without hiding explicit contradictions."""
    missing, conflicts = [], []
    checks = {
        "state": lambda v: v in (0, 11), "target": lambda v: v == 0,
        "flags": lambda v: not v & (RESET_LOW | HEALTHY),
        # Bits 5 and 7 are calibration history and reset toggle, not outputs.
        "drive_status": lambda v: not v & 0x5f,
    }
    if sample:
        off = ("qep_buffer_requested", "qep_feedback_qualified")
        # Bit 2 can reflect the aggregate fault with feedback invalid (bit 3 clear).
        checks.update(measurement_fault=lambda v: v in (0, 4), adc_quality=lambda v: not v & CAL_BUSY)
    else:
        off = ("armed", "stop_pending")
        checks["e4_drive_status"] = lambda v: not v & 0x5f
        if (_uint(p["drive_status"], 8) and _uint(p["e4_drive_status"], 8)
                and p["drive_status"] != p["e4_drive_status"]):
            conflicts.append("drive_status 不一致")
    for key in off:
        if type(p[key]) is not bool:
            missing.append(key)
        elif p[key]:
            conflicts.append(key)
    for key, test in checks.items():
        if not _uint(p[key], 8 if key.endswith("drive_status") else 32):
            missing.append(key)
        elif not test(p[key]):
            conflicts.append(key)
    if _uint(p["state"]):
        fault = p["state"] == 11
        if _uint(p["flags"]) and bool(p["flags"] & LATCHED) != fault:
            conflicts.append("FAULT 锁存")
        if _uint(p["first_reason"]) and bool(p["first_reason"]) != fault:
            conflicts.append("first_reason")
    return missing, conflicts


class StopCheck:
    """Start at the observed STOP request. Never repair incomplete evidence by substitution."""

    action = Action.STOP

    @property
    def label(self):
        return self.action.name

    def __init__(self, identity, request):
        self.boots = {k: (identity or {}).get(k) for k in ("boot", "net_boot")}
        self.record = dict(operation=self.label, request=dict(request, **self.boots), receipt=None, fresh_status=None,
                           fresh_sample=None, result="pending", reasons=[], physical="NOT_RUN")
        self.closed = False
        if (not all(_uint(v) and v for v in (*self.boots.values(), request.get("id")))
                or request.get("action") != self.action):
            self.interrupt(self.label + " 请求号、操作或启动号无效")
        if request.get("error"):
            self.interrupt(str(request["error"]))

    @property
    def result(self):
        return self.record["result"]

    @property
    def text(self):
        return RESULTS[self.result]

    def _problem(self, reason, conflict=False):
        if reason not in self.record["reasons"]:
            self.record["reasons"].append(reason)
        if self.result != "conflict":
            self.record["result"] = "conflict" if conflict else "unknown"

    def interrupt(self, reason="连接中断"):
        if not self.closed:
            self._problem(reason)
            self.closed = True

    def _valid(self, row, source, *keys):
        missing = [k for k in ("boot", "net_boot", "id", "r5_frame", *keys)
                   if not _uint(row.get(k), 64 if k in ("tick", "receipt_tick") else 32)]
        if row.get("id") == 0 and "id" not in missing:
            missing.append("id")
        if missing:
            self.interrupt(f"{source} 缺失或无效 " + ", ".join(missing))
        elif any(row[k] != v for k, v in self.boots.items()):
            self.interrupt(f"{source} 启动号改变")
        return not self.closed

    def receipt(self, reply):
        if self.closed or self.record["receipt"] is not None:
            return
        self.record["receipt"] = dict(reply)
        if reply.get("error"):
            self.interrupt(str(reply["error"]))
        elif self._valid(reply, "回执", "decision", "receipt_tick", "ipc_request_id",
                         "firmware_request_id", "drive_status"):
            if reply["id"] != self.record["request"]["id"] or not reply["ipc_request_id"]:
                self.interrupt(self.label + " 回执请求号不匹配")
            elif self.action == Action.END:
                state = reply.get("e4") or {}
                if reply["decision"] or state.get("state") not in (0, 10) or state.get("first_reason") != 0:
                    self._problem("END 未获受理或退出异常", True)
                    self.closed = True
            elif reply["decision"] or reply.get("armed") is True or reply["drive_status"] & 31:
                self._problem("STOP 被拒绝或回执仍有驱动许可", True)
                self.closed = True
            elif reply.get("armed") is not False or type(reply.get("stop_pending")) is not bool:
                self.interrupt("回执缺失或无效 armed / stop_pending")
            # stop_pending may still be true here. Only a new status can clear it.

    def status(self, row):
        self._observe(row, False)

    def sample(self, row):
        self._observe(row, True)

    def _observe(self, row, sample):
        ack = self.record["receipt"]
        if self.closed or ack is None:
            return
        source = "sample" if sample else "status"
        point = _readback(row, sample)
        required = ("tick",) if sample else ()
        if sample and self.action == Action.END:
            required += ("sample_id",)
        if not self._valid(point, source, *required):
            self.record.setdefault("invalid_" + source, point)
            return
        if (not _ahead(point["id"], ack["id"])
                or not _ahead(point["r5_frame"], ack["r5_frame"])
                or sample and not 10000 <= (point["tick"] - ack["receipt_tick"]) % 2**64 < 2**63):
            self.record.setdefault("stale_" + source, point)
            return

        if self.action == Action.END:
            # Neither the command reply nor an unloading slot can prove exit.
            # A return to STOPPING after terminal evidence is contradictory.
            if (point["state"] == 10 and point["first_reason"] == 0
                    and "terminal_frame" not in self.record and ack["e4"]["state"] == 10):
                self.record["last_stopping"] = point
                return
            if point["state"] != 0 or point["first_reason"] != 0:
                self.record.setdefault("conflict_" + source, point)
                self._problem("END 退出异常 · " + source, True)
                self.closed = True
                return
            self.record.setdefault("terminal_frame", point["r5_frame"])
            if not self.after_exit(point, ack, sample):
                self.record.setdefault("pre_exit_sample", point)
                # Only the acquisition can lag. A current output, target or
                # latch contradiction still counts, even in the first slot.
                missing, conflicts = _idle(point, True)
                lagging = {"qep_buffer_requested", "qep_feedback_qualified"}
                if point["measurement_fault"] == 8:
                    lagging.add("measurement_fault")
                conflicts = [k for k in conflicts if k not in lagging]
                if conflicts:
                    self.record.setdefault("conflict_sample", point)
                    self._problem("sample 矛盾 " + ", ".join(conflicts), True)
                if missing:
                    self.record.setdefault("invalid_sample", point)
                    self._problem("sample 缺失或无效 " + ", ".join(missing))
                return
        missing, conflicts = _idle(point, sample)
        point["idle_readback"] = False if conflicts else None if missing else True
        key = "fresh_" + source
        if self.record[key] is None:
            self.record[key] = point
        elif missing or conflicts:
            self.record.setdefault(("conflict_" if conflicts else "invalid_") + source, point)
        if missing:
            self._problem(f"{source} 缺失或无效 " + ", ".join(missing))
        if conflicts:
            self._problem(f"{source} 矛盾 " + ", ".join(conflicts), True)

        status, data = self.record["fresh_status"], self.record["fresh_sample"]
        if status and data:
            if status["id"] == data["id"]:
                self._problem("status 与 sample 请求号重复")
            elif (status["r5_frame"] != data["r5_frame"] and
                  _ahead(status["id"], data["id"]) != _ahead(status["r5_frame"], data["r5_frame"])):
                self._problem("status 与 sample 的 R5F 帧序倒退")
            for field in ("state", "first_reason"):
                if _uint(status[field]) and _uint(data[field]) and status[field] != data[field]:
                    self._problem(f"status 与 sample {field} 不一致", True)
            if self.result == "pending":
                self.record["result"] = "passed"
            self.closed = True


class EndCheck(StopCheck):
    """Re-use the same idle checks only after a locally accepted END."""
    action = Action.END

    def after_exit(self, point, ack, sample):
        # PRECHARGE can go straight to idle in the command. The existing
        # receipt_tick + two slots check already covers that transition.
        if ack["e4"]["state"] == 0:
            return True
        start = ack["e4"].get("exit_sample")
        off = point["relay_off_sample"]
        if (_uint(start) and _uint(off) and _uint(point["exit_sample"]) and point["exit_sample"] == start
                and _ahead(off, start) and ((off - start) % 2**32) % SAMPLES_PER_IRQ == 0):
            # Same exit, in PL sample units (500 per IRQ). Zero is possible
            # at wrap. A measurement in the release slot is not post-exit.
            if self.record.setdefault("relay_off_sample", off) != off:
                self.record.setdefault("conflict_release", point)
                self._problem("END 继电器退出帧不一致", True)
        if not sample:
            return True
        if "relay_off_sample" in self.record:
            return _ahead(point["sample_id"], self.record["relay_off_sample"])
        # No reliable edge. Diagnostics and the previous-slot acquisition
        # can straddle the first terminal state. Wait for two IRQ advances.
        delta = (point["r5_frame"] - self.record["terminal_frame"]) % 2**32
        return 2 <= delta < 2**31


def observe_stop(current, identity, topic, data):
    """Consume worker events once. Ignore the AN706 copy of a STOP receipt."""
    if topic == "traffic" and data.get("verb") == "command" and data.get("action") in (Action.STOP, Action.END):
        if current is not None:
            current.interrupt("后续停机请求")
        return (EndCheck if data["action"] == Action.END else StopCheck)(identity, data)
    if current is not None:
        if topic == "reply" and data[0] == current.action:
            current.receipt(data[1])
        elif topic == "status" and not data.get("heartbeat_reply"):
            current.status(data)
        elif topic == "sample":
            current.sample(data)
        elif topic in ("sample_gap", "error"):
            current.interrupt("采样中断" if topic == "sample_gap" else str(data))
    return current
