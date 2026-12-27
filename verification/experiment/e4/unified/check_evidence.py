"""Cross-check the archived E4 host sequence, independent Xsim and Qt evidence offline."""
import csv
import gzip
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile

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
    assert (identity["application_id"], identity["pl_interface_id"]) == (0x45344104, 0x45345002)
    assert all(identity[k] == cfg["values"][k] for k in ("i_trip", "v_trip", "v_margin", "trip_q24"))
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
    for name, phase, count in [("P0", 0, 1119), ("IRQ", 300, 1118), ("JOIN", 334, 1118),
                               ("FOC_FREEZE", 351, 1118), ("FOC_OUT", 667, 1118),
                               ("PWM_APPLY", 2500, 27), ("PWM_RETURN", 2504, 27)]:
        assert [int(r[4]) for r in timing if r[1] == name] == [phase] * count
    for name in ("full", "cancel"):
        log = (HERE / f"rtl/{name}.txt").read_text(encoding="utf8")
        assert "AN706_E4 PASS trip_q24=25165824 hash=2046389379" in log
        if name == "cancel":
            assert "accepted=4984 rejected=4985" in log and "queued=2 adopted=2 starts=0" in log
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
    sha = manifest["sha256"]
    assert sha["hardware/ax04b_an706.bit"] == pl["xsa_bit_sha256"] == vitis["sha256"]["app4/network/_ide/bitstream/ax04b_an706.bit"]
    assert sha["hardware/ax04b_an706.xsa"] == vitis["sha256"]["platform/dual/export/dual/hw/ax04b_an706.xsa"]
    assert sha["e4_motor.json"] == vitis["studio_sha256"] == sha256((HERE / "../../../../scripts/motor_control_studio/e4_motor.json").read_bytes()).hexdigest()
    for filename in ("params.json", "motor_params.h", "generation.json"):
        assert sha["package/" + filename] == sha256((HERE / "parameters" / filename).read_bytes()).hexdigest()
    for core in ("control", "network"):
        elf = f"app4/{core}/build/{core}.elf"
        assert sha[elf] == vitis["sha256"][elf]
        assert sha["package/motor_params.h"] == vitis["sha256"][f"app4/{core}/motor_params.h"]
        for unit in vitis[core]["unit_defines"].values():
            assert "-DE4_SOURCE_GIT=" + manifest["firmware_commit"] in unit and "-DE4_CONTROL=1" in unit
    print("Manifest", vitis["manifest_sha256"], manifest["launch"])


def main():
    cfg = load("../../../../scripts/motor_control_studio/e4_motor.json")
    daily = load("parameters/params.json")
    assert daily == load("parameters/MATLAB.json") == {k: v for k, v in cfg["values"].items() if k != "e4"}
    assert load("parameters/generation.json")["params.json"] == sha256((HERE / "parameters/params.json").read_bytes()).hexdigest()
    assert [daily[k] for k in ("i_trip", "v_trip", "v_margin", "trip_q24")] == [1.5, 30, 10, 25165824]
    artifacts(cfg)
    sequence(cfg)
    rtl()
    with ZipFile(HERE / "ui/offline.zip") as records:
        assert records.testzip() is None
        for name in records.namelist():
            if name.endswith("experiment.json"):
                device = json.loads(records.read(name))["device"]
                assert device["params"] == cfg["fingerprint"]
                assert device["trip_q24"] == daily["trip_q24"]
    print("Qt records", cfg["fingerprint"], "field NOT_RUN")


if __name__ == "__main__":
    main()
