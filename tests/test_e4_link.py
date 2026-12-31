"""Exercise the compiled callbacks with a synthetic lwIP peer, no hardware."""
from pathlib import Path
import subprocess
import unittest

from run_motor_control_studio_demo import native_compiler

ROOT = Path(__file__).resolve().parents[1]


class Link(unittest.TestCase):
    def test_output(self):
        folder = ROOT / ".runtime/pr119/link"
        folder.mkdir(parents=True, exist_ok=True)
        src = ROOT / "firmware/r5/ethernet"
        (folder / "motor_control_ethernet.h").write_text(
            "#include <stdbool.h>\nsize_t motor_control_reply(char *,size_t,const uint8_t *,size_t);\n")
        (folder / "eth_model_if.h").write_text("enum {ETH_OK, ETH_FULL};\n")
        text = (src / "eth_platform.c").read_text()
        callbacks = text[text.index("static void disconnected("):text.index("#ifdef ETH02_RUNTIME\n/* All TCP")]
        fixture = Path(__file__).with_name("e4_link.c").read_text()
        code = folder / "callbacks.c"
        code.write_text(fixture.replace("/* CALLBACKS */", callbacks))
        gcc = native_compiler()
        for flags in ([], ["-DRO_NETWORK", "-DCHECK_LINK", "-DPROGRESS"]):
            binary = folder / ("link.exe" if flags else "legacy.exe")
            subprocess.run([gcc, "-std=c11", "-Wall", "-Werror", "-Wno-unused-function", "-DE2_DUAL",
                            "-DMOTOR_CONTROL_ETHERNET", "-DE4_CONTROL", *flags,
                            "-I" + str(folder), "-I" + str(src), str(code), str(src / "eth_service.c"),
                            "-o", str(binary)], check=True)
            subprocess.run([binary], check=True, timeout=5)
            if flags:
                subprocess.run([binary, "pressure"], check=True, timeout=5)
