"""Cross-check the archived E4 host sequence, independent Xsim and Qt evidence offline."""
import csv
import gzip
from hashlib import sha256
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
if not __debug__:
    raise RuntimeError("Run with assertions enabled")


def load(path):
    return json.loads((HERE / path).read_bytes())


def sequence(cfg):
    events = load("host/transactions.json")
    identity = next(r for r in events if "params" in r)
    assert {(r["boot"], r["net_boot"]) for r in events if "boot" in r} == {(1, 1)}
    assert identity["params"] == cfg["fingerprint"] and identity["pl_hash"] == cfg["pl_hash"]
    assert (identity["application_id"], identity["pl_interface_id"]) == (0x45344105, 0x45345003)
    assert all(identity[k] == cfg["values"][k] for k in ("i_trip", "v_trip", "v_margin", "trip_q24"))
    match(identity, load("manifest.json"), selected=True)
    assert len(events) == 127
    raw = gzip.decompress((HERE / "host/interrupts.csv.gz").read_bytes())
    assert sha256(raw).hexdigest() == "82ba3b8bff7c86ef79bf0cc3f432a120e57ea441acbb0e1b50d0c51df0cfb7af"
    stages = []
    count = 0
    for idx, row in enumerate(csv.DictReader(raw.decode().splitlines()), 3):
        d = {k: int(v) for k, v in row.items()}
        assert (d["frame"], d["id"], d["tick"]) == (idx, 500 * idx, 5000 * idx)
        assert not d["reason"] and d["CTRL"] == int(43 <= idx < 55146)
        stage = d["REL"] + 2*d["EN"] + 4*d["PWM_EN"]
        if not stages or stage != stages[-1]:
            stages.append(stage)
        assert d["REL"] == int(6644 <= idx < 55146)
        assert not d["PWM_EN"] or d["adopted"] == 7
        if idx < 6603:
            assert not (stage or d["sent"] or d["target"])
        count += 1
    assert count == 57050 and stages == [0, 1, 3, 7, 3, 1, 3, 7, 3, 1, 3, 7, 3, 1, 0]
    samples = [r["sample"] for r in events if "sample" in r]
    assert [s["active_enable"] for s in samples] == [7, 23, 7, 23, 23]
    assert [s["valid_mask"] for s in samples] == [39, 55, 39, 55, 55]
    for s, version in zip(samples, [0, 26, 27, 28, 28]):
        assert s["cal_samples"] == 1024 and s["current_valid"] and s["current_sum_a"] == 0
        assert s["adc_lanes"][:3] == samples[0]["adc_lanes"][:3]
        for phase in s["adc_lanes"][:3]:
            assert phase["active_version"] == phase["sample_version"] == 25
            assert phase["bias_q16"] == phase["raw"] << 16
        ch = s["adc_lanes"][4]
        assert ch["active_version"] == ch["sample_version"] == version
        voltage = (ch["raw"] - ch["bias_q16"] / 65536) * cfg["values"]["u_q24"] / 2**24
        assert s["vdc_v"] == (voltage if s["valid_mask"] & 16 else None)
    print("Host", len(events), "transactions,", count, "frames,", stages)
    print("Converted CH5", [s["vdc_v"] for s in samples])


def rtl():
    timing = list(csv.reader((HERE / "rtl/full_timing.csv").read_text().splitlines()))
    for name, phase, count in [("P0", 0, 1120), ("IRQ", 300, 1119), ("JOIN", 334, 1119),
                               ("FOC_FREEZE", 351, 1119), ("FOC_OUT", 667, 1119),
                               ("PWM_APPLY", 2500, 27), ("PWM_RETURN", 2504, 27)]:
        assert [int(r[4]) for r in timing if r[1] == name] == [phase] * count
    for name in ("full", "cancel"):
        log = (HERE / f"rtl/{name}.txt").read_text(encoding="utf8")
        assert "AN706_E4 PASS trip_q24=25165824 hash=803490539" in log
        if name == "cancel":
            assert "accepted=4984 rejected=4985" in log and "queued=2 adopted=2 starts=0" in log
    assert "E4_CAL_RECOVERY PASS denied->clear timeout(P0@2047)->apply" in log
    assert "CH5 raw=100 bias=100.5 valid=0 residual=1" in log
    assert "CH5 raw=99 bias=100.5 valid=0 residual=0" in log
    assert "CH5 raw=-32768 bias=100.5 valid=0 residual=0" in log
    assert "CH5 gain=51200 rejected=51201" in log
    alt = (HERE / "rtl/alternate.txt").read_text(encoding="utf8")
    assert "CH5 gain=51201 rejected=51200" in alt and "AN706_E4 PASS trip_q24=25165824 hash=484589603" in alt
    print("Xsim slot phases, late commit and first-edge cancellation OK")


def artifacts(cfg):
    manifest = load("manifest.json")
    pl = load("implementation/pl.json")
    vitis = load("implementation/vitis.json")
    assert vitis["manifest_sha256"] == sha256((HERE / "manifest.json").read_bytes()).hexdigest()
    assert manifest["firmware_commit"] == vitis["firmware_commit"]
    assert manifest["fingerprint"] == cfg["fingerprint"] and manifest["trip_q24"] == 25165824
    rt = pl["hwh"]["ax04b_realtime_0"]
    assert manifest["pl_hash"] == int(rt["E4_HASH"]) == cfg["pl_hash"]
    assert int(rt["E4_THRESHOLD"]) == manifest["trip_q24"]
    assert int(rt["E4_BUS_GAIN"]) == manifest["u_q24"] == cfg["values"]["u_q24"] == 51200
    assert manifest["schema"] == 4 and manifest["abi"] == "0x45340004"
    assert manifest["hardware_test"] == manifest["field_release"] == "NOT_RUN"
    assert all(x >= 0 for x in (*manifest["timing_ns"].values(), *manifest["io_timing_ns"].values()))
    assert len(pl["pins"]) == 41 and len(pl["j16_drivers"]) == 11
    assert pl["frame_bits"] == 98 and pl["synthesis_units"] == len(pl["sources_sha256"]) == 74
    adc = pl["hwh"]["adc_observer_0"]
    assert int(adc["CAL_WINDOW_FRAMES"]) == 2048
    assert adc["port"]["SIGNAME"] == rt["port"]["SIGNAME"]
    for endpoint in (adc, rt):
        assert endpoint["port"]["LEFT"] == "97" and endpoint["port"]["RIGHT"] == "0"
    assert len(pl["ooc_tcl"]) == 2
    for script in pl["ooc_tcl"].values():
        defines, = script["verilog_define"]
        assert {"E4_CONTROL", "MC_HASH=803490539", "E4_U_Q24=51200",
                "E4_I_TRIP_Q24=25165824"} <= set(defines.split())
    assert vitis["platform"] == "export=SUCCESS" and vitis["launch_name"] == manifest["launch"]
    setup = vitis["launch_setup"]
    assert setup["programDevice"] is False and setup["enableRPUSplitMode"]
    assert [item["core"] for item in setup["downloadElf"]] == ["psu_cortexr5_0", "psu_cortexa53_0"]
    assert all(item["stopAtEntry"] for item in setup["downloadElf"])
    sha = manifest["sha256"]
    for name, val in pl["reports_sha256"].items():
        if "hardware/reports/" + name in sha:
            assert val == sha["hardware/reports/" + name]
    for name, val in vitis["sha256"].items():
        if name in sha:
            assert val == sha[name]
    assert sha["hardware/ax04b_an706.bit"] == pl["xsa_bit_sha256"] == vitis["sha256"]["app5/network/_ide/bitstream/ax04b_an706.bit"]
    assert sha["hardware/ax04b_an706.xsa"] == vitis["sha256"]["platform/dual/export/dual/hw/ax04b_an706.xsa"]
    assert sha["e4_motor.json"] == vitis["studio_sha256"] == sha256((HERE / "../../../../scripts/motor_control_studio/e4_motor.json").read_bytes()).hexdigest()
    for filename in ("params.json", "motor_params.h", "generation.json"):
        assert sha["package/" + filename] == sha256((HERE / "parameters" / filename).read_bytes()).hexdigest()
    for core in ("control", "network"):
        elf = f"app5/{core}/build/{core}.elf"
        assert sha[elf] == vitis["sha256"][elf]
        assert sha["package/motor_params.h"] == vitis["sha256"][f"app5/{core}/motor_params.h"]
        assert vitis[core]["loaded_commit"] == manifest["r5_commit" if core == "control" else "a53_commit"]
        assert vitis[core]["loaded_commit"] == manifest["firmware_commit"]
        for unit in vitis[core]["unit_defines"].values():
            assert "-DE4_SOURCE_GIT=" + manifest["firmware_commit"] in unit and "-DE4_CONTROL=1" in unit
    print("Manifest", vitis["manifest_sha256"], manifest["launch"])


def match(identity, manifest, *, selected=False):
    assert identity["params"] == manifest["fingerprint"] and identity["pl_hash"] == manifest["pl_hash"]
    # Host transactions retain the two independent fields. The Qt device
    # record also keeps the compatibility alias exposed by the A53.
    if not selected:
        assert identity["firmware_commit"] == manifest["firmware_commit"]
    for k in ("a53_commit", "r5_commit", "u_q24"):
        assert identity[k] == manifest[k], k
    assert identity["e4_abi"] == int(manifest["abi"], 16)


def boundaries():
    def text(path):
        return (HERE / path).read_text(encoding="utf8")
    checks = text("host/control.txt")
    for mode in ("retry-cal", "deny-cal"):
        assert f"PASS {mode} ACK->fresh startup->lamp->34 old_irq=1 cal=35 count=1024 no_power" in checks
    assert "slots=2048 CTRL=0" in checks and "PASS reject-config current tag rejected" in checks
    for name in ("exact", "cross", "timeout", "invalid", "version"):
        assert "PASS zero-" + name in checks
    assert "CH5 accepted=51200 rejected=51201" in checks
    assert "CH5 accepted=51201 rejected=51200" in text("host/alternate.txt")
    for code in ("MISSING", "MISMATCH"):
        assert f"PASS R5_COMMIT_{code} STOP effective, mixed reboot blocked, correct reconnect" in text("host/pair.txt")
    assert checks.count("PASS ") == 49
    print("Host recovery, rejection, precharge, alternate gain and incompatible R5F OK")


def studio(manifest):
    for folder in ("two1", "two2", "bus1"):
        rec = load(f"ui/{folder}/experiment.json")
        match(rec["device"], manifest)
        check, = rec["e42"]["stop_checks"]
        assert check["operation"] == "STOP" and check["result"] == "passed" and check["physical"] == "NOT_RUN"
    reopen = load("ui/reopen.json")
    log = (HERE / "ui/exit.txt").read_text(encoding="utf8")
    assert set(reopen) == {"3", "8", "9"}
    for phase, item in reopen.items():
        prefix = f"END_REOPEN {phase} STOP=0 END=1 resets=1/0 configs=2 "
        assert item == json.loads(next(x[len(prefix):] for x in log.splitlines() if x.startswith(prefix)))
        assert item["physical"] == "NOT_RUN" and item["operation"] == "END" and item["result"] == "passed"
        req, ack = item["request"], item["receipt"]
        assert req["action"] == 20 and req["id"] == ack["id"] and ack["decision"] == 0
        status, sample = item["fresh_status"], item["fresh_sample"]
        assert status["id"] != sample["id"] and sample["tick"] >= ack["receipt_tick"] + 10000
        assert {(r["boot"], r["net_boot"]) for r in (req, ack, status, sample)} == {(101, 202)}
        for row in (status, sample):
            assert row["id"] > ack["id"] and row["r5_frame"] > ack["r5_frame"]
            assert row["idle_readback"] and row["state"] == row["first_reason"] == row["target"] == 0
    # The longer speed/pause/position sequence is a separate recording.
    last, = load("ui/normal-end/experiment.json")["e42"]["stop_checks"]
    assert last["operation"] == "END" and last["result"] == "passed" and last["physical"] == "NOT_RUN"
    assert last["fresh_status"]["idle_readback"] and last["fresh_sample"]["idle_readback"]
    print("Independent status/sample for END x3, long sequence and STOP x3 OK")


def trend():
    def rows(path):
        return list(csv.DictReader((HERE / path).read_text(encoding="utf-8-sig").splitlines()))
    w = load("ui/stats/experiment.json")["e42"]["phase_windows"]
    assert [item["cal_samples"] for item in w] == [0, 1024, 1024]
    for idx, item in enumerate(w):
        assert item["origin"] and item["observations"] == 2
        assert (item["first_tick"], item["last_tick"]) == (idx * 10000 + 5000, idx * 10000 + 10000)
        assert [item["pc"]["ia_a"][k] for k in ("n", "mean", "sigma", "peak_to_peak")] == [2, 0, .0625, .125]
    data = rows("ui/stats/zero_to_run.csv")
    assert [int(r["e4_state"]) for r in data] == [1]*6 + [3, 7, 9, 10, 8, 10, 0]
    assert [float(r["ia_a [A]"]) for r in data] == [.0625, -.0625]*3 + [1.25]*7
    faults = rows("ui/fault/trend.csv")
    assert {(r["e4_first_reason"], r["e4_first_current_valid"], r["e4_first_peak_q24"],
             r["e4_first_peak_raw_q24"]) for r in faults if r["e4_first_reason"] != "0"} == {
        ("13", "1", "0", "0"), ("19", "1", "16777216", "16777216"), ("22", "0", "", "0")}
    assert "e4_first_current_valid" not in rows("ui/stats/legacy.csv")[0]
    print("Isolated windows, nonzero RUN, fault valid/invalid/raw, legacy input OK")


def main():
    cfg = load("../../../../scripts/motor_control_studio/e4_motor.json")
    daily = load("parameters/params.json")
    assert daily == load("parameters/MATLAB.json") == {k: v for k, v in cfg["values"].items() if k != "e4"}
    assert load("parameters/generation.json")["params.json"] == sha256((HERE / "parameters/params.json").read_bytes()).hexdigest()
    assert [daily[k] for k in ("i_trip", "v_trip", "v_margin", "trip_q24")] == [1.5, 30, 10, 25165824]
    artifacts(cfg)
    sequence(cfg)
    rtl()
    boundaries()
    studio(load("manifest.json"))
    trend()
    print("Qt records", cfg["fingerprint"], "field NOT_RUN")


if __name__ == "__main__":
    main()
