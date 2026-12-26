"""Replay archived C replies without Qt, a compiler, board or network."""
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[3]))
from scripts.motor_control_client import Action
from scripts.motor_control_studio.e42_stop import observe_stop


def load(name):
    return json.loads((HERE / name).read_bytes())


def replay(record, transactions):
    actions = []
    check = None
    for req, reply in transactions:
        assert req["id"] == reply["id"]
        if req["verb"] == "command":
            actions.append(req["action"])
            if req["action"] == Action.END:
                assert reply == record["receipt"] and reply["receipt_tick"] > 0
                # Studio annotates history after dispatch to the stop checker.
                event = {k: v for k, v in req.items() if k not in ("visible", "timer_lag", "ui_lag")}
                check = observe_stop(None, record["request"], "traffic", event)
                check.receipt(reply)
        elif check and req["verb"] == "status":
            check.status(reply)
        elif check and req["verb"] == "sample":
            check.sample(dict(reply["sample"], **{k: reply[k] for k in ("id", "boot", "net_boot", "r5_frame", "e4")}))
    assert actions.count(Action.END) == 1 and Action.STOP not in actions and Action.PAUSE not in actions
    assert check.closed and check.result == "passed" and check.record == record
    assert record["physical"] == "NOT_RUN"
    status, sample = record["fresh_status"], record["fresh_sample"]
    assert status["id"] != sample["id"] and status["idle_readback"] and sample["idle_readback"]
    if record["receipt"]["e4"]["state"] == 10:
        assert 0 < (sample["sample_id"] - record["relay_off_sample"]) % 2**32 < 2**31
    print("END", record["receipt"]["id"], "status", status["id"], "sample", sample["id"], "PASS")


def verify_phase(phase, commit):
    data = load(f"end{phase}.json")
    assert phase == data["phase"]
    wire, record = data["wire"], data["check"]
    transactions = []
    for n, row in enumerate(wire, 1):
        seq, verb, *args = row["request"].split()
        assert int(seq) == n
        req = dict(id=n, verb=verb)
        if verb == "command":
            req["action"] = int(args[0])
        transactions.append((req, row["reply"]))
    assert {(v["boot"], v["net_boot"]) for _, v in transactions if "boot" in v} == {(1, 1)}
    version, = [v for r, v in transactions if r["verb"] == "version" and v["data_valid"]]
    assert version["a53_commit"] == version["r5_commit"] == commit
    n = record["receipt"]["id"]
    assert wire[n-2]["reply"]["e4"]["state"] == phase
    if phase == 9:
        assert any(r["verb"] == "drive-heartbeat" for r, v in transactions[n:])
    assert sum(r.get("action") == 21 and not v["decision"] for r, v in transactions) == 1
    assert not any(r.get("action") == 21 for r, v in transactions[n:])
    assert [v["e4"]["healthy"] for r, v in transactions[-6:] if r["verb"] == "status"] == [99, 100]
    early, accepted = [v["decision"] for r, v in transactions[n:] if r.get("action") == 23]
    assert early and not accepted
    assert wire[-2]["reply"]["version"] == 33
    assert all(lane["active_version"] == lane["sample_version"] == 33
               for lane in wire[-1]["reply"]["sample"]["adc_lanes"][:3])
    replay(record, transactions)


def main():
    old = load("../review13/manifest.json")
    new, package = load("manifest.json"), load("package.json")
    for app, folder in (("app5", "../review13"), ("app6", ".")):
        assert sha256((HERE / folder / "manifest.json").read_bytes()).hexdigest() == package["manifests"][app]
    assert package["firmware"] == new["r5_commit"] == new["a53_commit"] == new["firmware_commit"]
    common = {k for k in old["sha256"] if not k.startswith("app5/")}
    assert len(common) == 23 and all(old["sha256"][k] == new["sha256"][k] for k in common)
    assert package["launch"]["name"] == new["launch"] and not package["launch"]["targetSetup"]["programDevice"]
    for phase in (3, 8, 9):
        verify_phase(phase, package["firmware"])
    qt = load("qt_end.json")
    transactions = [(row["request"], row["reply"]) for row in qt["selected"]]
    assert sum(req.get("action") == 21 for req, _ in transactions) == 1
    assert sum(req.get("action") == 23 for req, _ in transactions) == 2
    assert sum(req["verb"] == "an706-config" for req, _ in transactions) == 2
    assert qt["latest"]["active_enable"] == 7 and qt["latest"]["e4"]["healthy"] == 100
    replay(qt["check"], transactions)
    print("PASS app6 and app5 inventory, C phases 3/8/9 and Qt+C, physical NOT_RUN")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    main()
