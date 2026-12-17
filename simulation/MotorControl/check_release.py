"""Check paired offline exports without invoking build or hardware tools."""
import json
from pathlib import Path
import shutil
import sys

from package import collect
from params import export


def reject(operation, message):
    try:
        operation()
    except ValueError as error:
        if message in str(error):
            return
        raise
    raise AssertionError("Unexpected release acceptance")


def check(root):
    for name in ("formal", "reduced"):
        run = root / name
        export(run, release=True, verify=True)
        simulated = root / (name + "_test")
        export(simulated, verify=True)
        # The copy has no test suffix and retains its complete generation seal.
        copy = shutil.copytree(simulated, root / ("copy_" + name))
        reject(lambda: export(copy, release=True), "Offline or unclassified")
        reject(lambda: collect(copy / "Drive/MBDL4_CONTROL", copy / "bundle"),
               "Offline or unclassified")
        mixed = shutil.copytree(run, root / ("mixed_" + name))
        for file in ("motor.json", "motor_params.h"):
            shutil.copyfile(simulated / file, mixed / file)
            reject(lambda: export(mixed, release=True, verify=True), "Mismatched export: " + file)
            shutil.copyfile(run / file, mixed / file)
        data = json.loads((copy / "params.json").read_text())
        data.pop("protection_source")
        (copy / "params.json").write_text(json.dumps(data))
        reject(lambda: export(copy, release=True), "Mixed generation")
        print(name, "PASS: disabled, simulation, renamed copy, package, mixed pair, changed source")


if __name__ == "__main__":
    check(Path(sys.argv[1]))
