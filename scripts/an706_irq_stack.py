"""Bound the linked AN706 IRQ stack on the configured fabric and GEM3 paths."""

from functools import lru_cache
import re
import subprocess


def registers_bytes(operand):
    start, end = operand.index("{"), operand.index("}")
    size = 0
    for item in operand[start + 1:end].split(","):
        reg = item.strip()
        width = 8 if reg.startswith("d") else 4
        numbers = [int(number) for number in re.findall(r"\d+", reg)]
        count = numbers[1] - numbers[0] + 1 if "-" in reg else 1
        size += count * width
    return size


def read_stack_usage(build):
    usage = {}
    for path in build.rglob("*.su"):
        for line in path.read_text().splitlines():
            location, size, bound = line.split("\t")
            name = location.rsplit(":", 1)[-1]
            if name not in usage or int(size) > usage[name][0]:
                usage[name] = int(size), bound
    return usage


def check_irq_stack(elf, arm_bin, reserved):
    output = subprocess.check_output(
        [arm_bin / "armr5-none-eabi-objdump.exe", "-d", "--no-show-raw-insn", elf], text=True)
    instructions = {}
    section = None
    for line in output.splitlines():
        label = re.match(r"^[0-9a-f]+ <(.+)>:$", line)
        if label:
            section = instructions.setdefault(label[1], [])
        insn = re.match(r"^\s*[0-9a-f]+:\s+([a-z.]+)\s*(.*)", line)
        if section is not None and insn:
            section.append((insn[1], insn[2].split(";", 1)[0].strip()))

    usage = read_stack_usage(elf.parent)
    if "frame_interrupt" not in usage:
        raise ValueError("Missing compiler stack-usage report for the linked frame IRQ")

    # Registration in setup_interrupt and MotorControlGemConnect. The lwIP
    # XEmacPs handler is called by the foreground poll, after the mask-only ISR.
    callbacks = {
        "IRQInterrupt": ("XScuGic_InterruptHandler",),
        "XScuGic_InterruptHandler": ("frame_interrupt", "gem_interrupt"),
    }
    cond = r"(?:eq|ne|cs|hs|cc|lo|mi|pl|vs|vc|hi|ls|ge|lt|gt|le|al)?"

    @lru_cache(None)
    def walk(name):
        own = 0
        children = set()
        stack_size, bound = usage.get(name, (0, ""))
        if bound == "dynamic":
            raise ValueError(f"Unbounded dynamic stack in IRQ routine {name}")
        for opcode, operand in instructions[name]:
            if re.fullmatch(r"(?:push|vpush)" + cond, opcode) or (
                    re.fullmatch(r"(?:stmdb|vstmdb)" + cond, opcode) and operand.startswith("sp!")):
                own += registers_bytes(operand)
            if re.fullmatch(r"sub" + cond, opcode) and operand.startswith("sp,"):
                delta = re.fullmatch(r"sp,\s*(?:sp,\s*)?#([0-9]+)", operand)
                if not delta and not bound:
                    raise ValueError(f"Unresolved dynamic stack instruction in {name}: {operand}")
                if delta:
                    own += int(delta[1])
            predec = re.search(r"\[sp,\s*#-(\d+)\]!", operand)
            if predec:
                own += int(predec[1])
            if re.fullmatch(r"b(?:x|l|lx)?" + cond, opcode):
                address = re.fullmatch(r"[0-9a-f]+ <([^>]+)>", operand)
                if address:
                    child = address[1].split("+0x")[0]
                    if child != name and child != "Xil_Assert":
                        children.add(child)
                elif operand == "lr":
                    continue
                elif name in callbacks:
                    children.update(callbacks[name])
                else:
                    raise ValueError(f"Unresolved IRQ branch in {name}: {opcode} {operand}")
            if (opcode.startswith("cpsie") and "i" in operand) or (
                    opcode.startswith("msr") and operand.lower().startswith("cpsr")):
                raise ValueError(f"Review IRQ nesting at {name}: {opcode} {operand}")
        # Summing all decrements is conservative across alternate prologues.
        own = max(own, stack_size)
        child_bytes, child_chain = max((walk(child) for child in sorted(children)), default=(0, ()))
        return own + child_bytes, ((name, own),) + child_chain

    size, chain = walk("IRQHandler")
    if size >= reserved or not any(name == "frame_interrupt" for name, _ in chain):
        raise ValueError(f"IRQ call-chain fit or fabric dispatch check failed: {size}, {chain}")
    return dict(reserved_bytes=reserved, chain_upper_bytes=size,
                compiler_frame_interrupt_bytes=usage["frame_interrupt"][0],
                max_chain=[dict(function=name, stack_bytes=stack) for name, stack in chain],
                analyzed_functions=walk.cache_info().currsize, runtime_watermark="NOT_RUN",
                assumptions="Configured non-nested fabric and GEM3 interrupts. Excludes assertion paths.")
