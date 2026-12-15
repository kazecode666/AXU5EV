"""Test Tcl command words with an in-memory stub. No Vivado or hardware access."""
from pathlib import Path
import tkinter

tcl = tkinter.Tcl()
tcl.eval("""
set writes {}
proc current_hw_device {} {return simulated}
proc get_hw_vios {args} {return scope_ui}
proc get_hw_probes {args} {return scope_command}
proc set_property {prop val obj} {
 if {$prop eq "OUTPUT_VALUE"} {set ::value [scan $val %x]}
}
proc commit_hw_vio {p} {lappend ::writes $::value}
""")
tcl.call("source", str(Path(__file__).resolve().parents[3] /
                       "hardware/axu5ev/pwm_test/scope_console.tcl"))
assert not tcl.eval("set writes")
for mode, code in (("equal", 5), ("split", 6), ("rotating", 7)):
    tcl.eval("set writes {}")
    tcl.call("scope93::run", mode, 1, "J16_ONLY")
    words = list(map(int, tcl.eval("set writes").split()))
    assert words[0] == words[-1] == 0 and len(words) >= 4
    assert all(w == (code ^ (8 * (i % 2))) for i, w in enumerate(words[1:-1]))
for args in ("equal 1 wrong", "split 121 J16_ONLY", "other 2 J16_ONLY"):
    tcl.eval("set writes {}")
    assert tcl.eval("catch {scope93::run " + args + "}") == "1"
    assert not tcl.eval("set writes")
print("T11_CONSOLE_STUB_PASS")
