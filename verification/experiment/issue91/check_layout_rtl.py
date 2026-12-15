"""Compare R2 HDL Coder output to the reviewed AN706 candidate."""
from pathlib import Path
import re
import sys

BASE = Path(__file__).resolve().parents[3] / "generated/experiment/ax03c_t10_01/pl/AXU5EV_Experiment_AN706_HDL"


def normalize(path):
    text = path.read_text(encoding="utf-8")
    lines = [v for line in text.splitlines() if (v := line.partition("//")[0].strip())]
    # HDL Coder may give multiple From readers separate names for the same slice.
    aliases = re.findall(r"assign ((raw_code|rounded_q24)_(\d+)_[12]) = (\w+\[\d+\]);", "\n".join(lines))
    for alias, bus, index, value in aliases:
        original = f"{bus}_{index}"
        assert value == f"{bus}[{index}]" and f"assign {original} = {value};" in lines
        declaration, = [s for s in lines if s.startswith("logic ") and f" {alias};" in s]
        assert declaration.replace(alias, original) in lines
        lines.remove(declaration)
        lines.remove(f"assign {alias} = {value};")
        lines = [re.sub(rf"\b{alias}\b", original, line) for line in lines]
    # Keep all procedural statements in order. Only scalar wire declarations
    # and independent, single-line continuous assignments can move.
    fixed, movable = [], []
    for line in lines:
        if re.fullmatch(r"(?:logic [^=;]+|assign [^;]+);(?:\s*/\*.*\*/)?", line):
            movable.append(line)
        else:
            fixed.append(line)
    return (fixed, sorted(movable)), len(aliases)


if __name__ == "__main__":
    target = Path(sys.argv[1])
    names = sorted(p.name for p in BASE.glob("*.sv"))
    assert len(names) == 21 and names == sorted(p.name for p in target.glob("*.sv"))
    for name in names:
        current, count = normalize(target / name)
        assert current == normalize(BASE / name)[0], name
        if count:
            print(name, count, "duplicate slice aliases")
    print("PASS", len(names), "normalized SV files")
