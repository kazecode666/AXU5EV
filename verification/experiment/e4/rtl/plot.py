"""Plot every change of the six J16 pins from e4_control_tb without resampling."""
import csv
from itertools import groupby
from pathlib import Path
import sys


def read(path):
    with path.open(encoding="utf8", newline="") as f:
        for r in csv.DictReader(f):
            edge = dict(t=float(r["ns"]), frame=int(r["frame"]), phase=int(r["pl_phase"]),
                        name=r["scenario"], event=r["event"], peak=int(r["last_peak_q24"]))
            edge.update({k: int(r[k]) for k in ("CTRL_EN", "RELCON", "ENCON", "PWM_EN", "trip")})
            for side in ("high", "low"):
                for i, bit in enumerate(reversed(r[side + "_210"])):
                    edge[f"{side}[{i}]"] = int(bit)
            yield edge


def chart(path, out):
    rows = list(read(path))
    seq = [r for r in rows if r["name"] in ("align", "ready", "speed", "pause", "position", "finish")]
    steps = [r for r in seq if r["event"] == "adopted"]
    start = steps[0]["frame"]
    anchor = next(r for r in seq if r["phase"] == 0)
    t0 = anchor["t"] - (anchor["frame"] - start) * 100000
    before = next(r for r in rows if r["name"] == "fault_1" and r["event"] == "result")
    trip = next(r for r in rows if r["name"] == "fault_1" and r["trip"])
    assert abs(trip["t"] - before["t"] - 20) < .001
    assert trip["peak"] >= 25165824 and trip["phase"] == 276
    assert len(steps) == 24 and seq[-1]["CTRL_EN"] == 0
    assert sum(a["RELCON"] != b["RELCON"] for a, b in zip(seq, seq[1:])) == 2
    black, gray, teal, red = "#10263c", "#425b70", "#007164", "#b82e25"
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1600" height="928" viewBox="0 0 1600 928">',
           '<rect width="1600" height="928" fill="white"/>',
           '<g font-family="Microsoft YaHei, Noto Sans CJK SC, sans-serif">']

    def label(x, y, text, size=16, color=black, weight=400, anchor="start"):
        svg.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" '
                   f'font-weight="{weight}" text-anchor="{anchor}">{text}</text>')

    def line(x0, y0, x1, y1, color="#dbe3ea"):
        svg.append(f'<path d="M{x0} {y0} L{x1} {y1}" stroke="{color}"/>')

    def traces(data, labels, x, right, y0, dy):
        for i, name in enumerate(labels):
            color = teal if i < 4 else ("#295fb4" if i % 2 == 0 else "#815993")
            label(132, y0 + 5, name, 16, gray, 500, "end")
            line(152, y0 + 9, right, y0 + 9)

            def level(row):
                return y0 + 9 - row[name] * 18

            prev = data[0]
            commands = [f'M152 {level(prev)}']
            for r in data[1:]:
                if prev[name] != r[name]:
                    commands.append(f'H{x(r):.2f} V{level(r)}')
                prev = r
            commands.append(f'H{right:.2f}')
            svg.append(f'<path d="{" ".join(commands)}" fill="none" stroke="{color}" stroke-width="2.2"/>')
            y0 += dy

    label(40, 45, "E4-1   |   一次吸合、三次启动与正常退出", 28, black, 700)
    label(1550, 44, "XSim   /   offline-only", 18, teal, 600, "end")
    label(40, 80, "AXI 激励只覆盖状态切换窗。帧号取自 RTL 测试台，间隔 100 µs。对齐、减速与电流稳定时长见 R5F 主机记录。", 17, gray)
    # Stop drawing at CTRL_EN low, before the next scenario starts.
    def x(r):
        return 152 + (r["t"] - t0) * 60 / 100000

    titles = {"align": "对齐及退出", "ready": "READY", "speed": "速度及退出", "pause": "暂停",
              "position": "位置", "finish": "结束实验"}
    for name, group in groupby(steps, key=lambda r: r["name"]):
        group = list(group)
        left = 152 + (group[0]["frame"] - start) * 60
        width = 60 * len(group)
        shade = "#dcf4ed" if name in ("ready", "pause") else "#ecf3f9"
        svg.append(f'<rect x="{left}" y="103" width="{width-3}" height="36" fill="{shade}"/>')
        label(left + width/2, 127, titles[name], 16, teal if shade == "#dcf4ed" else black, 600, "middle")
    label(132, 164, "帧号", 15, gray, 500, "end")
    label(132, 565, "相峰值 / mA", 15, gray, 500, "end")
    for r in steps:
        left = 152 + (r["frame"] - start) * 60
        line(left, 174, left, 541)
        label(left+28, 164, r["frame"], 14, gray, 500, "middle")
        peak = round(r["peak"] * 1000 / (1 << 24), 1)
        label(left+28, 565, peak, 14, teal if peak <= 100 else black, 500, "middle")
    names = ["CTRL_EN", "RELCON", "ENCON", "PWM_EN"]
    pins = [f"{side}[{i}]" for i in range(3) for side in ("high", "low")]
    traces(seq, names+pins, x, x(seq[-1]), 198, 36)
    label(40, 607, "相电流峰值取三相绝对值的最大值。退出前取零给定，10.4 mA 低于离线回落判据 100 mA。", 17, gray)
    line(40, 632, 1550, 632)
    label(40, 676, f'过流抢占   /   第 {trip["frame"]} 帧', 23, black, 700)
    label(433, 676, f'相峰值 {trip["peak"]/(1<<24):.4f} A，阈值 1.5 A', 18, red, 600)

    def x2(r):
        return 152 + (r["phase"] - 273) * 47

    fault = [r for r in rows if r["name"] == "fault_1" and r["frame"] == trip["frame"]]
    for p in (275, 276, 285):
        xpos = 152 + (p-273)*47
        line(xpos, 709, xpos, 892, red if p==276 else "#becbdb")
        label(xpos, 705, f"P{p}", 13, red if p==276 else gray, 500, "middle")
    traces(fault, names+["trip"], x2, 824, 729, 37)
    label(866, 740, "P275   观察器寄存同帧电流", 18, black, 600)
    label(866, 778, "P276   峰值越限，六路 000 / 111 → 000 / 000，PWM_EN 归零", 18, red, 600)
    label(866, 816, "P285   CTRL_EN 归零，故障原因与读数跨 STOP 保留", 18, black, 600)
    label(866, 864, "从观察器寄存到封锁为一个 50 MHz 周期，约 20 ns。", 16, gray)
    label(866, 893, "仅为逻辑时延，板外关断和机械响应均未测。", 16, gray)
    out.write_text("\n".join(svg+["</g></svg>", ""]), encoding="utf8", newline="\n")


if __name__ == "__main__":
    chart(Path(sys.argv[1]), Path(sys.argv[2]))
