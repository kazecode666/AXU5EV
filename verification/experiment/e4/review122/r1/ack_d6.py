"""Use the PR reproducer's unchanged cases with the local d6 BSP configuration."""
from pathlib import Path
import shutil
from subprocess import run
import sys
from tempfile import mkdtemp

import PR122_ack_repro as repro


bsp = Path(sys.argv[1]).resolve()
src = bsp / "libsrc/lwip220/src/lwip-2.2.0/src"
root = Path.cwd()
out = Path(mkdtemp(prefix="ack_", dir=root/".runtime"))
for header in ("lwipopts.h", "xlwipconfig.h"):
    shutil.copyfile(bsp/"include"/header, out/header)
repro.put(out/"arch/cc.h", "#include <stdio.h>\n")
cc = ["gcc", "-std=c11", "-I.", "-I"+str(src/"include")]
files = sorted((src/"core").glob("*.c")) + sorted((src/"core/ipv4").glob("*.c"))
run([*cc, "-c", *files, src/"netif/ethernet.c"], cwd=out, check=True)
if repro.compare(out, repro.harness(root), root, "d6", cc, False):
    raise SystemExit("d6 missed a recoverable 350 ms deadline")
