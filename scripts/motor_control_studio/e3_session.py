"""E3 has one socket owner. No polling or queued work inside a ticket exchange."""

from datetime import datetime, timezone
from threading import Condition
from time import monotonic

from scripts.e3_encon import CONTROL, identify, run
from scripts.e3_feedback import Feedback, uint
from scripts.motor_control_client import RequestError
from .parameters import matched
from .e3_records import save_session

BUILD = CONTROL["build_id"]
BADGE = "E3 · 无母线 · PWM 禁止"
UNKNOWN = "状态未知，请独立断能"


def validate_identity(info):
    needs = dict(transport_core="A53_0", control_core="R5F_0", read_only=False)
    if info.get("data_valid") is not False:
        needs.update(external_outputs=True, protocol=1, an706_nominal=True, qep_feedback=True)
        try:
            identify(info, control=True)
            if not matched(info):
                raise ValueError("参数指纹")
            for key in ("boot", "net_boot", "r5_frame"):
                uint(info, key)
        except (KeyError, ValueError) as exc:
            raise RequestError(f"E3 身份或参数不符 · {exc}") from exc
    for key, value in needs.items():
        if type(info.get(key)) is not type(value) or info[key] != value:
            raise RequestError(f"E3 能力不符 · {key}")


def problem(status, row):
    if status.get("armed") is not False:
        return "armed 未解除"
    if status.get("stop_pending") is not False:
        return "stop_pending 未清除"
    if (status["e3_status"] | row["e3_status"]) & 31:
        return "PL 动作未归零"
    if (status["e3_status"] | row["e3_status"]) & 160 or row["feedback"] != "BUFFER_OFF":
        return "未确认缓冲关闭或采样推进 · " + row["feedback"]
    if status["stop_epoch"] != row["stop_epoch"]:
        return "停机代号变化"
    return ""


class E3Session:
    """Only submit/interrupt cross threads. A single slot never chains actions."""

    def __init__(self, publish):
        self.publish = publish
        self.lock = Condition()
        self.active = self.closing = self.stop = self.busy = self.ready = False
        self.pending = None
        self.last = 0
        self.root = None
        self.rows = None
        self.lost = False
        self.feedback = Feedback()

    def submit(self, mode, action, cleared):
        with self.lock:
            if (not self.active or self.busy or self.stop or self.closing or not self.ready
                    or monotonic() - self.last >= .35):
                return False
            self.busy = True
            self.pending = mode, action, cleared
            self.lock.notify()
            return True

    def interrupt(self, closing=False):
        with self.lock:
            self.closing |= closing
            self.stop = True
            self.pending = None
            self.lock.notify()

    def pause(self, seconds):
        with self.lock:
            if self.lock.wait_for(lambda: self.stop, seconds):
                raise RuntimeError("STOP 优先，本次操作已取消")

    def handshake(self):
        # No second wire handshake between the operator's click and fresh reads.
        return dict(self.identity, cached=True)

    def log(self, event, row):
        self.rows.append(dict(row, event=event, utc=datetime.now(timezone.utc).isoformat()))

    def request(self, verb, *args):
        if self.lost:
            raise ConnectionError(UNKNOWN)
        if verb in ("e3-open", "e3-relcon", "e3-encon", "e3-f-reset", "e3-revoke"):
            self.pause(0)
        start = monotonic()
        row = None
        try:
            row = self.client.request(verb, *args)
            row.update(args=args, elapsed_ms=int((monotonic() - start) * 1000))
            if (row.get("data_valid", True) is not True or row["elapsed_ms"] >= 350
                    or any(uint(row, k) != self.identity[k] for k in ("boot", "net_boot"))):
                raise ConnectionError("双核启动代号变化或数据过期")
            uint(row, "r5_frame")
            uint(row, "stop_epoch")
            uint(row, "e3_status", 8)
            uint(row, "e3_reason", 3)
            if verb == "sample":
                row["feedback"] = self.feedback.check(row)
                if row["feedback"] in ("STALE", "RESTART"):
                    raise ValueError("R5 采样未推进或代号变化")
            elif verb != "status":
                uint(row, "receipt_tick", 64)
                uint(row, "decision", 4)
                if row["decision"] > 12:
                    raise ValueError("decision")
            return row
        except (OSError, KeyError, TypeError, ValueError, RequestError) as exc:
            if self.rows is not None:
                self.log("ERROR", dict(verb=verb, args=args, error=str(exc),
                                       id=self.client._request_id, response=row))
            if isinstance(exc, RequestError):
                raise
            if isinstance(exc, (ValueError, TypeError, KeyError)) and row is not None:
                raise RequestError(f"数据无效 · {exc}") from exc
            self.lost = True
            raise ConnectionError(str(exc)) from exc

    def observe(self, initial=False):
        try:
            self.poll(initial)
        except (OSError, RequestError, KeyError, ValueError) as exc:
            self.rows = []
            self.log("version", self.identity)
            if not initial:
                self.log("initial", self.initial)
            self.finish("read", None, False, f"{UNKNOWN} · {exc}", False)
            raise

    def poll(self, initial):
        status = self.request("status")
        if not initial and self.stop:
            return
        if initial:
            first = self.request("sample")
            self.initial = dict(status=status, first=first)
            with self.lock:
                self.lock.wait_for(lambda: self.stop, .005)
        sample = self.request("sample")
        if initial:
            self.initial["second"] = sample
            self.block = problem(status, first) or problem(status, sample)
        self.block = self.block or problem(status, sample)
        self.last = monotonic()
        with self.lock:
            self.ready = not self.block and not initial
            if self.block:
                self.pending = None
                self.busy = False
        self.publish("e3-state", (status, sample, self.last, self.block))

    def experiment(self, mode, action=None, cleared=False):
        self.verified = self.cancelled_by_stop = False
        self.rows = []
        self.log("initial", self.initial)
        error = ""
        try:
            run(self, mode, self.log, control=True, action=action, cause_cleared=cleared,
                pause=self.pause, on_stopped=self.stopped)
        except Exception as exc:
            error = str(exc)
            self.log("ABORT", dict(error=error))
        verified = self.verified and not self.lost
        if not verified:
            error = UNKNOWN + " · " + error
        self.finish(mode, action, cleared, error, verified)
        if not verified:
            raise ConnectionError(error)
        self.block = ""
        with self.lock:
            self.ready = self.busy = False
            if self.cancelled_by_stop:
                self.stop = False

    def stopped(self, revoke):
        self.verified = True
        self.cancelled_by_stop = not revoke

    def finish(self, mode, action, cleared, error, verified):
        self.log("result", dict(error=error, stopped=verified))
        try:
            folder = save_session(self.root, self.rows, mode, action, cleared)
        except (OSError, ValueError) as exc:
            raise ConnectionError(f"E3 记录写入失败 · {exc}") from exc
        self.publish("e3-result", (folder, self.rows))
        self.rows = None

    def serve(self, client, identity):
        self.client, self.identity = client, identity
        self.active = True
        self.publish("connected", identity)
        self.observe(initial=True)
        self.rows = []
        self.log("version", identity)
        self.log("initial", self.initial)
        self.finish("read", None, False, self.block, not self.block)
        with self.lock:
            self.ready = not self.block
        while True:
            with self.lock:
                self.lock.wait_for(lambda: self.stop or self.pending, .1)
                job = ("stop-only", None, False) if self.stop else self.pending
                self.pending = None
                if job:
                    self.busy = True
            if job:
                self.experiment(*job)
                if self.stop:
                    continue
                if self.closing:
                    return
            self.observe()
