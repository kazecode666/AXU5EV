"""Loopback TCP with the production C service and real AX-05A API on simulated PL."""

import argparse
import ctypes
import json
import os
from pathlib import Path
import select
import shutil
import socket
import subprocess
import sys
import threading
import unittest
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "verification/experiment/ax04b"))
from motor_control_client import Action, Mode, MotorControlClient, RequestError
from irq_timing_analyze import analyze, frame_metrics, load_capture
from run_r5_runtime_test import BSP, local_main


def fixture_commit():
    # Mirror the firmware build identity independently of Qt/documentation commits.
    inputs = ["firmware/a53_ro", "firmware/r5/motor_control", "firmware/r5/ethernet",
              "generated/experiment/e4_10", "scripts/a53_ro.py", "scripts/e4_pair.py",
              "scripts/e4_params.py", "scripts/motor_control_build.py", "simulation/MotorControl/params.py"]
    commit = subprocess.check_output(["git", "log", "-1", "--format=%H", "--", *inputs],
                                     cwd=ROOT, text=True).strip()
    subprocess.run(["git", "diff", "--quiet", commit, "--", *inputs], cwd=ROOT, check=True)
    return commit


def build_fixture(compiler, output, mode, timing=False, *, qep=False, nominal=False, unified=False, preview=False, mbdl4=False, research=False, run=None, e2=False, e3=0, e4=False):
    if e4 and (e3 or research or not (e2 and mbdl4 and unified and run)):
        raise ValueError("E4 needs a separate matched parameter profile")
    if e3 and (e3 not in (1, 2, 3) or not (e2 and mbdl4 and unified) or research or run):
        raise ValueError("E3 requires the unchanged release configuration")
    # Windows retains a loaded fixture DLL for the lifetime of the test process.
    output = output / f"fixture_{mode}_{uuid.uuid4().hex}"
    output.mkdir()
    firmware = ROOT / "firmware/r5/motor_control/ax04b"
    service = firmware.parent / "ethernet"
    transport = ROOT / "firmware/r5/ethernet"
    generated = ROOT / "generated/experiment" / ("MotorControl" if mbdl4 else "ax04b_r1_01") / "r5"
    if run:
        generated = run / "r5"
        shutil.copyfile(run / "motor_params.h", output / "motor_params.h")
    elif research:
        # Historical host-only tests use a synthetic feedback envelope.
        header = (generated / "motor_params.h").read_text()
        header = header.replace("MC_TRIP_READY 0", "MC_TRIP_READY 1").replace(
            "MC_TRIP_Q24 0u", "MC_TRIP_Q24 25165824u").replace("MC_V_TRIP 0.0", "MC_V_TRIP 400.0")
        (output / "motor_params.h").write_text(header)
    (output / "ax04b_host_platform.h").write_text(BSP, encoding="utf-8")
    for header in ("ax04b_bsp.h", "xil_cache.h", "xil_exception.h", "xil_io.h",
                   "xil_printf.h", "xparameters.h", "xscugic.h"):
        (output / header).write_text('#include "ax04b_host_platform.h"\n', encoding="utf-8")
    main = local_main((firmware / "ax04b_main.c").read_text(encoding="utf-8"))
    (output / "ax04b_main_host.inc").write_text(main, encoding="utf-8")
    binary = output / f"motor_control_{mode}{'_timing' if timing else ''}.dll"
    files = [Path(__file__).with_name("e2_fixture.c" if e2 else "motor_control_ethernet_fixture.c"),
             firmware / "ax04b_adapter.c", service / "motor_control_ethernet.c",
             transport / "eth_service.c",
             *sorted(generated.glob("*.c"))]
    if timing:
        files.append(firmware / "ax04b_timing.c")
    env = dict(os.environ)
    if Path(compiler).is_absolute():
        env["PATH"] = str(Path(compiler).parent) + os.pathsep + env["PATH"]
    exports = ["-Wl,--export-all-symbols"] if os.name == "nt" else []
    subprocess.run([compiler, "-std=c11", "-DAX05A_ONLINE=1", "-DMOTOR_CONTROL_ETHERNET=1",
                    *(["-DE2_DUAL", "-DRO_NETWORK", "-I" + str(ROOT / "firmware/a53_ro")] if e2 else []),
                    *(["-DAX04B_TIMING=1", "-DXPAR_CPU_CORE_CLOCK_FREQ_HZ=499994995u"] if timing else []),
                    *(["-DAX04B_QEP_FEEDBACK=1"] if qep else []),
                    *(["-DMOTOR_CONTROL_AN706=1"] if mode == 3 else []),
                    *(['-DMOTOR_CONTROL_AN706_NOMINAL=1'] if nominal or unified else []),
                    *(['-DMOTOR_CONTROL_AN706_UNIFIED=1'] if unified else []),
                    *(['-DMBDL4_CONTROL=1'] if mbdl4 else []),
                    *(['-DMC_CURRENT_RESEARCH=1'] if research else []),
                    *(['-DT11_PREVIEW=1'] if preview else []),
                    f"-DAX04B_BUILD_MODE={mode}",
                    *([f"-DE3_PROFILE={e3}"] if e3 else []),
                    *(["-DE4_CONTROL=1", "-DE4_SOURCE_GIT=" + fixture_commit()] if e4 else []),
                    f"-DAX04B_APPLICATION_ID={0x4534410a if e4 else 0x45334100 + e3 if e3 else 0x4158520d if mbdl4 else 0x41585208 if preview else 0x41585207 if unified else 0x41585206 if nominal else 0x41585205}u",
                    "-O2", "-Wall", "-Wextra", "-Werror", "-Wno-unused-function",
                    "-fno-fast-math", "-ffp-contract=off", "-shared", *exports,
                    *(f"-I{folder}" for folder in (output, firmware, service, transport, generated,
                                                  ROOT / "integration/r5_ethernet")),
                    *map(str, files), "-lm", "-o", str(binary)], check=True, env=env)
    return ctypes.CDLL(str(binary))


class Loopback:
    """TCP on localhost. The C firmware owns stream framing and command execution."""

    def __init__(self, fixture):
        self.c = fixture
        self.reply_hook = None
        self.c.EthRxTryPush.argtypes = (ctypes.c_char_p, ctypes.c_size_t)
        self.c.EthRxTakeCredit.restype = ctypes.c_size_t
        self.c.EthTxPeek.argtypes = (ctypes.POINTER(ctypes.c_size_t),)
        self.c.EthTxPeek.restype = ctypes.c_void_p
        self.c.EthTxConsume.argtypes = (ctypes.c_size_t,)
        self.lock = threading.Lock()
        self.listener = socket.socket()
        self.listener.bind(("127.0.0.1", 0))
        self.listener.listen()
        self.listener.settimeout(0.1)
        self.port = self.listener.getsockname()[1]
        self.done = threading.Event()
        self.error = None
        self.c.fixture_boot()
        self.e2 = hasattr(self.c, "fixture_e2_boot")
        if self.e2:
            self.c.fixture_e2_boot()

    def __enter__(self):
        self.thread = threading.Thread(target=self.serve)
        self.thread.start()
        return self

    def __exit__(self, *_):
        self.done.set()
        self.thread.join(5)
        self.listener.close()
        if self.thread.is_alive():
            raise TimeoutError("loopback server did not stop")
        if self.error:
            raise self.error

    def serve(self):
        try:
            while not self.done.is_set():
                try:
                    connection, _ = self.listener.accept()
                except TimeoutError:
                    continue
                with connection:
                    connection.settimeout(3)
                    with self.lock:
                        self.c.EthSessionReset()
                    while data := connection.recv(53):
                        with self.lock:
                            if self.e2:
                                self.c.fixture_e2_poll()
                            assert self.c.EthRxTryPush(data, len(data)) == 0
                            while (progress := self.c.EthNetService()) > 0:
                                assert self.c.EthRxTakeCredit() > 0
                                count = ctypes.c_size_t()
                                pointer = self.c.EthTxPeek(ctypes.byref(count))
                                packet = ctypes.string_at(pointer, count.value)
                                if self.reply_hook is not None and self.reply_hook(packet) is False:
                                    return
                                connection.sendall(packet[:7])
                                self.c.EthTxConsume(7)
                                connection.sendall(packet[7:])
                                self.c.EthTxConsume(count.value - 7)
                            assert progress == 0
                    if self.e2:
                        with self.lock:
                            self.c.fixture_e2_disconnect()
        except Exception as error:
            self.error = error

    def client(self):
        return MotorControlClient("127.0.0.1", self.port)

    def advance(self, frames, now_ms):
        with self.lock:
            self.c.fixture_advance(frames, now_ms)

class MotorControlNetworkTests(unittest.TestCase):
    def test_e2_feedback_and_reconnect(self):
        c = build_fixture(self.compiler, self.output, 3, unified=True, mbdl4=True, e2=True)
        with Loopback(c) as board:
            with board.client() as client:
                identity = client.handshake()
                self.assertEqual(identity["build_id"], "mbdl4-e2-1")
                with self.assertRaisesRegex(RequestError, "NOT_ARMED"):
                    client.request("drive-heartbeat")
                pairs = (711154598, 58182, 710853001, 58182, 711862256, 58182, 0, 0, 0, 0)
                receipt = client.request("an706-config", 22, 7, "nominal", *pairs)
                self.assertIn("ipc_request_id", receipt)
                self.assertTrue(receipt["receipt_tick"])
                c.fixture_an706_calibration(1)
                sample = client.sample()
                self.assertEqual(sample["active_enable"], 7)
                self.assertEqual([lane["bias_q16"] for lane in sample["adc_lanes"]], list(pairs[::2]))
                client.request("an706-zero", 23, "isolated", "zero-current")
                c.fixture_an706_calibration(3)
                self.assertEqual(client.sample()["cal_samples"], 1024)
                client.request("an706-abort")
                client.request("an706-clear")
                c.fixture_an706_calibration(6)
                self.assertEqual(client.sample()["active_enable"], 0)
                client.request("qep-feedback", "enable")
                client.request("trace-start", 15)
                for i in range(4):
                    board.advance(20, 2*i)
                    client.request("trace-status")
                self.assertGreater(client.request("trace-stop")["count"], 1)
                path = self.output / "e2.ndjson"
                capture = client.download(path)
                self.assertEqual(len(path.read_text().splitlines()), 1 + capture["count"])
                before = client.command(Action.SELECT, Mode.SPEED)
                self.assertEqual(before["decision"], 0)
                with board.lock:
                    c.fixture_e2_network()
                with self.assertRaises(ConnectionError):
                    client.command(Action.START)
            with board.client() as client:
                current = client.handshake()
                self.assertNotEqual(current["net_boot"], identity["net_boot"])
                self.assertEqual(current["boot"], identity["boot"])
                self.assertFalse(client.request("status")["armed"])
                after = client.command(Action.SELECT, Mode.POSITION)
                self.assertEqual(after["decision"], 0)
                self.assertGreater(after["firmware_request_id"], before["firmware_request_id"])
                self.assertNotEqual(client.command(Action.START)["decision"], 0)
                with board.lock:
                    c.fixture_e2_pause(1)
                with self.assertRaisesRegex(ConnectionError, "STOP_UNCONFIRMED"):
                    client.command(Action.STOP)

    def test_e2_stop_priority(self):
        c = build_fixture(self.compiler, self.output, 3, unified=True, mbdl4=True, e2=True)
        with Loopback(c) as board, board.client() as client:
            client.handshake()
            old = client.command(Action.SELECT, Mode.POSITION)
            # Queue whole lines deterministically. A STOP not yet received in
            # full cannot preempt an already submitted request.
            def push(data):
                self.assertEqual(c.EthRxTryPush(data, len(data)), 0)

            def consume():
                size = ctypes.c_size_t()
                data = ctypes.string_at(c.EthTxPeek(ctypes.byref(size)), size.value)
                c.EthTxConsume(size.value)
                return json.loads(data)

            with board.lock:
                push(b"20 trace-status\n")
                self.assertEqual(c.EthNetService(), 1)
                queued = b"21 command 0 2 0 0 0 0 0 0\n"
                push(queued + b"22 command 4 0 0 0 0 0 0 0\n")
                self.assertEqual(c.EthNetService(), 0)  # previous TX still pending
                self.assertEqual(c.fixture_e2_last_pc(), 22)  # STOP already executed
                self.assertEqual(consume()["id"], 20)
                self.assertEqual(c.EthNetService(), 1)
                stopped = consume()
                self.assertEqual(stopped["id"], 22)
                self.assertEqual(stopped["firmware_request_id"], old["firmware_request_id"] + 1)
                self.assertFalse(stopped["armed"] or stopped["drive_status"] & 31)
                self.assertEqual(stopped["selected_revision"], old["selected_revision"])
                push(queued)
                self.assertEqual(c.EthNetService(), 1)
                self.assertEqual(consume()["error"], "STALE_REQUEST")
                push(b"23 command 0 2 0 0 0 0 0 0\n24 command 4 0 0 0 0 0 0 0")
                self.assertEqual(c.EthNetService(), 1)
                self.assertEqual(consume()["id"], 23)
                push(b"\n")
                self.assertEqual(c.EthNetService(), 1)
                self.assertEqual(consume()["id"], 24)

    @unittest.skipUnless(os.getenv("MC_TEST_ROOT"), "requires paired offline exports")
    def test_e2_drive(self):
        root = Path(os.environ["MC_TEST_ROOT"])
        self.run_drive(7500, False, case="unset", run=root/"formal", e2=True)
        self.run_drive(7500, False, case="stop_position", run=root/"formal_test", e2=True)
        self.run_drive(7500, False, case="timeout", run=root/"formal_test", e2=True)
        self.run_drive(7500, False, case="disconnect", run=root/"formal_test", e2=True)

    def test_a53_mailbox(self):
        motor = ROOT / "firmware/r5/motor_control"
        binary = self.output / "a53_fixture.exe"
        (self.output / "ax04b_bsp.h").write_text(
            "#define AX04B_APPLICATION_ID 0x4158520dU\n#define AX04B_BUILD_MODE 3U\n")
        subprocess.run([self.compiler, "-DMBDL4_CONTROL", "-DRO_NETWORK", "-DMOTOR_CONTROL_AN706",
                        "-DMOTOR_CONTROL_AN706_NOMINAL", "-I" + str(self.output), "-I" + str(ROOT / "firmware/a53_ro"),
                        "-I" + str(motor / "ax04b"), "-I" + str(motor / "ethernet"),
                        "-I" + str(ROOT / "generated/experiment/MotorControl/r5"),
                        str(ROOT / "tests/a53_ro_fixture.c"), str(motor / "ethernet/motor_control_ethernet.c"),
                        "-o", str(binary)], check=True)
        replies = [json.loads(line) for line in subprocess.check_output([binary]).splitlines() if line.strip()]
        self.assertEqual(replies[3]["transport_core"], "A53_0")
        self.assertFalse(replies[3]["external_outputs"])
        self.assertEqual(replies[4]["r5_frame"], 101)
        by_id = {reply["id"]: reply for reply in replies}
        stop = by_id[19]
        self.assertEqual((stop["decision"], stop["firmware_request_id"], stop["receipt_tick"]),
                         (0, 42, 123456))
        self.assertFalse(stop["armed"])
        self.assertEqual(stop["drive_status"] & 31, 0)
        for rejected in (10, 20, 21, 22, 23, 24, 25):
            self.assertEqual(by_id[rejected], {"id": rejected, "error": "STOP_UNCONFIRMED"})

    def test_an706_schema2_qualification_calibration_and_qep(self):
        c = build_fixture(self.compiler, self.output, 3)
        c.fixture_an706_register.restype = ctypes.c_uint32
        with Loopback(c) as server, server.client() as client:
            self.assertEqual(client.request("version")["hardware_profile"], 3)
            initial = client.sample()
            self.assertFalse(initial["position_valid"] or initial["speed_valid"])
            self.assertIsNone(initial["position_mm"])
            self.assertEqual((initial["adc_schema"], initial["measurement_fault"], initial["vdc_v"]), (2, 4, 0.0))
            self.assertEqual((initial["ia_a"], initial["ib_a"], initial["ic_a"], initial["idc_a"]), (1, -2, 3, -1))
            self.assertEqual(initial["adc_lanes"][0], {"raw": 1, "bias_q16": 6553600,
                                                      "active_version": 19, "sample_version": 7})
            self.assertEqual((initial["qep_count"], initial["z_count"], initial["z_tick"]), (-125, -123, 100))
            diagnostics = client.request("diagnostics")
            self.assertEqual(diagnostics["diagnostic_epoch"], 0x41374301)
            self.assertTrue(diagnostics["rt_quality"] & 1)
            self.assertEqual(client.command(Action.ARM)["decision"], 5)
            self.assertEqual(client.command(Action.ALIGN_START)["decision"], 5)
            self.assertEqual(client.command(Action.DRIVER_RESET)["decision"], 5)
            self.assertEqual(client.request("qep-feedback", "enable")["rt_ctrl_enable"], 1)
            self.assertEqual(client.command(Action.CALIBRATE)["decision"], 5)
            with self.assertRaisesRegex(RequestError, "ZERO_CONFIRMATION_REQUIRED"):
                client.request("an706-zero", 19, "isolated")
            with self.assertRaisesRegex(RequestError, "BAD_REQUEST"):
                client.request("an706-config", 7, 31, "nominal", *(0, 1000)*5)
            submission = client.request("an706-config", 7, 31, "measured", *(0, 1000)*5)
            self.assertEqual((submission["gain_source"], submission["version"]), ("operator_measured", 7))
            self.assertEqual(submission["receipt_tick"], initial["tick"])
            self.assertEqual((c.fixture_an706_register(5), c.fixture_an706_register(10),
                              c.fixture_an706_register(11), c.fixture_an706_register(12)), (1000, 31, 7, 1))
            self.assertEqual(client.request("an706-zero", 19, "isolated", "zero-current")["receipt_tick"],
                             initial["tick"])
            self.assertEqual((c.fixture_an706_register(11), c.fixture_an706_register(12)), (19, 2))
            self.assertEqual(client.request("an706-abort")["receipt_tick"], initial["tick"])
            self.assertEqual(c.fixture_an706_register(12), 4)
            self.assertEqual(client.request("an706-clear")["receipt_tick"], initial["tick"])
            self.assertEqual(c.fixture_an706_register(12), 8)
            for fault in (4, 13, 14, 15, 12, 8):
                with server.lock:
                    c.fixture_an706(fault, 0xd8, 0x81, 0)
                sample = client.sample()
                self.assertEqual(sample["measurement_fault"], fault)
                self.assertEqual(sample["vdc_v"], 0.0)
                self.assertIsNone(sample["ic_a"])
                self.assertIsNone(sample["foc_vdc_v"])
            for variant, expected in ((1, 48.0), (2, None)):
                with server.lock:
                    c.fixture_an706(8, 0xff, 0x8f, variant)
                self.assertEqual(client.sample()["foc_vdc_v"], expected)
            self.assertEqual(client.request("diagnostics")["commits"], 2)
            with server.lock:
                c.fixture_an706(8, 0xff, 0x8f, 4)
            self.assertEqual(client.request("diagnostics")["commits"], 2)
            for variant in (3, 5):
                with server.lock:
                    c.fixture_an706(8, 0xff, 0x81, variant)
                with self.assertRaisesRegex(RequestError, "NO_SAMPLE"):
                    client.sample()
            with server.lock:
                c.fixture_an706(4, 0xff, 0x81, 0)
            client.request("trace-start", 15)
            for index in range(1, 5):
                server.advance(1, index * 5)
            info = client.request("trace-stop")
            self.assertGreaterEqual(info["count"], 3)
            path = self.output / "an706_trace.ndjson"
            client.download(path)
            records = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()][1:]
            self.assertEqual(len(records), info["count"])
            self.assertTrue(all(row["vdc_v"] == 0.0 and row["foc_vdc_v"] is None and
                                row["adc_lanes"][4]["active_version"] == 7 for row in records))
            with server.lock:
                c.fixture_an706(8, 0xff, 0x8f, 0)
            before = client.request("diagnostics")
            server.advance(512, 100)
            after = client.request("diagnostics")
            for key in ("irq_frames", "exact_ack_count", "commits"):
                self.assertEqual(after[key] - before[key], 512, key)
            self.assertEqual(after["rt_tick"] - before["rt_tick"], 512 * 5000)
            stop = client.command(Action.STOP)
            self.assertEqual(stop["receipt_tick"], after["rt_tick"])
            self.assertTrue(stop["stop_pending"])
            self.assertFalse(stop["armed"])
            self.assertEqual(client.request("diagnostics")["rt_ctrl_enable"], 0)
            server.advance(2, 110)
            self.assertFalse(client.request("status")["stop_pending"])
            c.fixture_an706_safe()

    def test_an706_nominal_source_and_no_power(self):
        c = build_fixture(self.compiler, self.output, 3, nominal=True)
        pairs = (711154598, 58182, 710853001, 58182, 711862256, 58182, 0, 0, 0, 0)
        with Loopback(c) as board, board.client() as client:
            identity = client.request("version")
            self.assertEqual(identity["application_id"], 0x41585206)
            self.assertTrue(identity["an706_nominal"])
            self.assertFalse(identity["qep_feedback"])
            for source in ("measured", "unknown"):
                with self.assertRaisesRegex(RequestError, "BAD_REQUEST"):
                    client.request("an706-config", 22, 7, source, *pairs)
            for version, mask, coefficients in ((0, 7, pairs), (22, 31, pairs), (22, 7, (0,) * 10)):
                with self.assertRaisesRegex(RequestError, "AN706_CONFIG_DENIED"):
                    client.request("an706-config", version, mask, "nominal", *coefficients)
            with self.assertRaises(RequestError):
                client.request("qep-feedback", "enable")
            reply = client.request("an706-config", 22, 7, "nominal", *pairs)
            self.assertEqual((reply["gain_source"], reply["version"], reply["submitted"]), ("nominal", 22, True))
            self.assertNotEqual(client.sample()["adc_lanes"][0]["active_version"], 22)
            with board.lock:
                c.fixture_an706_calibration(1)
            sample = client.sample()
            self.assertEqual((sample["active_enable"], sample["gain_source"]), (7, "nominal"))
            self.assertEqual([lane["bias_q16"] for lane in sample["adc_lanes"]], list(pairs[::2]))
            self.assertTrue(all(lane["active_version"] == 22 for lane in sample["adc_lanes"]))
            for action in (Action.ARM, Action.START, Action.SETPOINT, Action.ALIGN_START, Action.DRIVER_RESET):
                self.assertEqual(client.command(action, Mode.CURRENT, 1)["decision"], 5, action)
            for version in (23, 24):
                client.request("an706-zero", version, "isolated", "zero-current")
                with board.lock:
                    c.fixture_an706_calibration(3)
                calibrated = client.sample()
                self.assertEqual(calibrated["cal_samples"], 1024)
                self.assertEqual([lane["active_version"] for lane in calibrated["adc_lanes"]], [version] * 3 + [22] * 2)
                self.assertEqual(calibrated["gain_source"], "nominal")
            client.request("an706-clear")
            with board.lock:
                c.fixture_an706_calibration(6)
            self.assertEqual(client.sample()["active_enable"], 0)
            self.assertNotIn("gain_source", client.sample())
            client.command(Action.STOP)
            board.advance(2, 100)
            self.assertEqual(client.request("diagnostics")["rt_ctrl_enable"], 0)
            self.assertFalse(client.request("status")["armed"])
            c.fixture_an706_safe()

    def test_an706_generated_travel_boundaries(self):
        fixture = build_fixture(self.compiler, self.output, 3, unified=True)
        fixture.fixture_an706_travel()

    def test_mbdl4_parameters(self):
        from motor_control_studio.parameters import matched
        c = build_fixture(self.compiler, self.output, 3, unified=True, mbdl4=True)
        with Loopback(c) as board, board.client() as client:
            info = client.request("version")
            self.assertTrue(matched(info))
            self.assertFalse(matched(dict(info, pl_hash=0)))
            self.assertFalse(matched(dict(info, params="old")))
            self.assertEqual(client.command(Action.SELECT, Mode.CURRENT)["decision"], 1)
            self.assertIn("ud_raw_v", client.request("sample")["sample"])

    def test_mbdl4_adoption(self):
        for origin, reverse in ((7500, False), (0xffffffc0, True)):
            with self.subTest(origin=origin, reverse=reverse):
                self.run_drive(origin, reverse)

    def test_mbdl4_current_limit(self):
        for sign in (-1, 1):
            with self.subTest(sign=sign):
                self.run_drive(0xffffffc0, False, sign)

    def test_mbdl4_alignment_limit(self):
        self.run_drive(0xffffffc0, True, case="alignment")

    def test_mbdl4_stop_and_blocked_start(self):
        for case in ("stop", "positive", "negative"):
            with self.subTest(case=case):
                self.run_drive(7500, False, case=case)

    @unittest.skipUnless(os.getenv("MC_TEST_ROOT"), "requires paired offline exports")
    def test_mbdl4_feedback(self):
        root = Path(os.environ["MC_TEST_ROOT"])
        for name in ("formal", "reduced"):
            self.run_drive(7500, False, case="unset", run=root/name)
            for case in ("stop_position", "current", "missing", "positive_speed", "negative_speed", "travel"):
                with self.subTest(name=name, case=case):
                    self.run_drive(7500, False, case=case, run=root/(name+"_test"))

    def run_drive(self, origin, reverse, boundary=0, case=None, run=None, e2=False):
        c = build_fixture(self.compiler, self.output, 3, unified=True, mbdl4=True, research=run is None, run=run, e2=e2)
        with Loopback(c) as board, board.client() as client:
            identity = client.handshake() if e2 else client.request("version")
            self.assertEqual(identity["application_id"], 0x4158520d)
            self.assertEqual(identity["pl_interface_id"], 0x41584205)
            self.assertTrue(identity["external_outputs"] and identity["mbdl4_control"])
            self.assertNotIn("t11_preview", identity)
            if run:
                cfg = json.loads((run / "motor.json").read_text())
                self.assertEqual(identity["params"], cfg["fingerprint"])
                cset = cfg["values"]
                check = c.fixture_check_trip
                check.argtypes = (ctypes.c_uint32, ctypes.c_int, ctypes.c_double)
                if case == "unset":
                    self.assertEqual(check(0x80000000, 1, 0), 16)
                else:
                    for sign in (-1, 1):
                        for delta in (-.01, 0, .01):
                            speed = sign * (cset["v_trip"] + delta)
                            self.assertEqual(check(0x80000000, 1, speed), 14 if delta >= 0 else 0)
                    self.assertEqual(check(0x80000000, 0, 0), 15)
                    self.assertEqual(check(0x80000000, 1, float("nan")), 15)
                    self.assertEqual(check(0x80000000 | ((int(cset["trip_q24"])+1)<<4), 1, 0), 13)
                self.assertEqual(client.command(Action.SELECT, Mode.CURRENT)["decision"], 1)
            self.assertNotEqual(client.command(Action.DRIVER_RESET)["decision"], 0)
            client.request("qep-feedback", "enable")
            self.assertEqual(client.command(Action.DRIVER_RESET)["decision"], 5)
            c.fixture_an706_direction(reverse)
            c.fixture_an706_qep(origin, 8, 3)
            c.fixture_an706(8, 255, 143 | (512 if reverse else 0), 0)
            board.advance(80, 8)
            c.fixture_drive(32)
            self.assertEqual(client.command(Action.REFERENCE)["decision"], 0)
            board.advance(5, 9)

            def prepare(mode, first=False):
                rev = client.command(Action.SELECT, mode, iq_a=.125 if mode == Mode.CURRENT else 0,
                                     speed_mm_s=1 if mode == Mode.SPEED else 0)["accepted_revision"]

                def submit(action):
                    return client.command(action, mode, rev)["decision"]

                self.assertEqual(submit(Action.CONFIRM), 0)
                if not first or client.request("status")["position_flags"] & 1:
                    self.assertEqual(submit(Action.CLEAR), 0)
                    board.advance(3, 10)
                self.assertEqual(submit(Action.ARM), 5)
                if first:
                    self.assertEqual(submit(Action.ARM_MBDL4), 7)
                    return
                self.assertEqual(submit(Action.ARM_MBDL4), 0, client.request("status"))
                self.assertNotEqual(submit(Action.DRIVER_RESET), 0)
                self.assertNotEqual(submit(Action.START), 0)
                start = Action.ALIGN_START if mode == Mode.ALIGNMENT else Action.START
                for step, action in enumerate((Action.RELAY, Action.ENABLE, start)):
                    self.assertEqual(submit(action), 6, action)
                    board.advance(2, 11 + step)
                    self.assertEqual(submit(action), 6, action)
                    c.fixture_drive(48 | (0, 1, 3)[step])
                    self.assertEqual(submit(action), 0, action)
                board.advance(2, 14)
                self.assertEqual(c.fixture_preview_flags(), 50)
                if mode == Mode.CURRENT:
                    self.assertEqual(submit(Action.SETPOINT), 6)
                c.fixture_drive(63)
                return rev

            if not run:
                prepare(Mode.CURRENT, True)
            if case == "unset":
                prepare(Mode.ALIGNMENT, True)
                status = client.request("status")
                self.assertFalse(status["armed"])
                self.assertFalse(status["clear_confirmed"])
                return
            prepare(Mode.ALIGNMENT)
            if case == "disconnect":
                self.assertTrue(client.request("status")["armed"])
                client.close()
                with board.client() as fresh:
                    fresh.handshake()
                    state = fresh.request("status")
                    self.assertFalse(state["armed"] or state["selection_confirmed"] or state["drive_status"] & 31)
                    with self.assertRaisesRegex(RequestError, "NOT_ARMED"):
                        fresh.request("drive-heartbeat")
                    self.assertNotEqual(fresh.command(Action.START)["decision"], 0)
                return
            if case == "timeout":
                board.advance(15000, 1500)
                client.request("drive-heartbeat")
                self.assertEqual(c.fixture_host_frames(), 25000)
                board.advance(15000, 3000)
                self.assertTrue(client.request("status")["armed"])
                client.request("diagnostics")
                client.request("trace-status")
                with self.assertRaisesRegex(RequestError, "STOP_FIRST"):
                    client.request("trace-read", 1, 0)
                self.assertEqual(c.fixture_host_frames(), 10000)
                board.advance(10000, 4000)
                self.assertFalse(client.request("status")["armed"])
                self.assertNotEqual(client.command(Action.START)["decision"], 0)
                with self.assertRaisesRegex(RequestError, "NOT_ARMED"):
                    client.request("drive-heartbeat")
                return
            if case in ("current", "missing", "positive_speed", "negative_speed", "travel"):
                if case == "travel":
                    c.fixture_move(int(cset["x_count"]), 1)
                    self.assertEqual(c.fixture_stop_reason(), 12)
                    return
                if case in ("current", "missing"):
                    peak = int(cset["trip_q24"])
                    c.fixture_peak(0x80000000 | ((peak-1)<<4))
                    board.advance(2, 15)
                    self.assertTrue(client.request("status")["armed"])
                    c.fixture_peak(0 if case == "missing" else 0x80000000 | (peak<<4))
                    board.advance(2, 16)
                    reason = 15 if case == "missing" else 13
                else:
                    c.fixture_move(10 if case == "positive_speed" else -10, 100)
                    reason = 14
                self.assertEqual(c.fixture_trip(), reason)
                self.assertFalse(client.request("status")["armed"])
                if case in ("current", "missing"):
                    client.command(Action.CLEAR)
                    board.advance(3, 17)
                    self.assertEqual(c.fixture_trip(), reason)
                c.fixture_peak(0x80000000)
                self.assertEqual(client.command(Action.STOP)["decision"], 0)
                board.advance(5, 18)
                self.assertEqual(c.fixture_trip(), reason)
                client.request("qep-feedback", "enable")
                c.fixture_an706_qep(origin, 8, 3)
                c.fixture_an706(8, 255, 143, 0)
                c.fixture_drive(32)
                board.advance(150, 32)
                self.assertEqual(c.fixture_trip(), reason)
                self.assertEqual(c.fixture_preview_flags(), 0)
                self.assertNotEqual(client.command(Action.START)["decision"], 0)
                self.assertFalse(client.request("status")["armed"])
                self.assertEqual(client.command(Action.CLEAR)["decision"], 0)
                board.advance(3, 33)
                self.assertEqual(c.fixture_trip(), 0)
                self.assertFalse(client.request("status")["armed"])
                return
            if case == "alignment":
                c.fixture_move(1, 5)
                c.fixture_move(110000-5, 1)
                self.assertFalse(client.request("status")["armed"])
                self.assertEqual(c.fixture_stop_reason(), 12)
                self.assertEqual(c.fixture_preview_flags(), 0)
                return
            if not run:
                c.fixture_move(1, 128)
            for i in range(4):
                board.advance(10000, 1014 + 1000*i)
                self.assertEqual(client.request("drive-heartbeat")["position_flags"], 1)
            count = int(cset["align_n"]) if run else 42000
            if run:
                board.advance(count - c.fixture_running_frames() - 1, 4214)
                self.assertEqual(c.fixture_running_frames(), count-1)
                self.assertEqual(client.request("status")["position_flags"], 1)
                board.advance(1, 4215)
            else:
                board.advance(2010, 4215)
            self.assertEqual(c.fixture_running_frames(), count)
            self.assertEqual(client.request("status")["position_flags"], 3)
            modes = (Mode.SPEED, Mode.POSITION) if run else (Mode.CURRENT, Mode.SPEED, Mode.POSITION)
            for mode in modes:
                c.fixture_drive_phase(100)
                self.assertEqual(client.command(Action.PAUSE)["decision"], 6)
                c.fixture_drive_phase(800)
                self.assertEqual(client.command(Action.PAUSE)["decision"], 0)
                board.advance(4, 4216)
                self.assertEqual(client.request("status")["position_flags"], 3)
                if mode == Mode.CURRENT:
                    for offset in (-3.14, 3.14):
                        self.assertEqual(client.command(Action.FINE_PHASE, Mode.ALIGNMENT,
                            client.request("status")["selected_revision"], fine_phase_rad=offset)["decision"], 5)
                if case in ("positive", "negative"):
                    c.fixture_move((110000 if case == "positive" else -110000) - 128, 1)
                    board.advance(80, 4224)
                    self.assertEqual(client.request("status")["position_flags"], 3)
                    prepare(Mode.CURRENT, True)
                    self.assertFalse(client.request("status")["armed"])
                    return
                rev = prepare(mode)
                if run:
                    field, limit = ("speed_mm_s", cset["v_limit"]) if mode == Mode.SPEED else ("position_mm", cset["x_soft"])
                    for sign in (-1, 1):
                        self.assertEqual(client.command(Action.SETPOINT, mode, rev, **{field:sign*(limit+.1)})["decision"], 2)
                if case == "stop":
                    board.advance(5, 4220)
                    self.assertEqual(client.request("status")["drive_status"], 63)
                    reply = client.command(Action.STOP)
                    self.assertEqual(reply["decision"], 0)
                    self.assertFalse(reply["armed"])
                    self.assertEqual(reply["drive_status"] & 31, 0)
                    self.assertEqual(reply["position_flags"], 0)
                    board.advance(3, 4221)
                    self.assertEqual(c.fixture_preview_flags(), 0)
                    self.assertNotEqual(client.command(Action.START, mode, rev)["decision"], 0)
                    return
                if mode == Mode.CURRENT and boundary:
                    with self.assertRaisesRegex(RequestError, "STOP_FIRST"):
                        client.request("trace-read", 1, 0)
                    self.assertEqual(client.command(Action.SETPOINT, mode, rev, iq_a=.125*boundary)["decision"], 0)
                    # A single 110 mm jump trips overspeed before travel can be checked.
                    # Approach at 10 counts/frame (100 mm/s, below the research fixture's 400).
                    frames, tail = divmod(109999 - boundary * 128, 10)
                    c.fixture_move(boundary * 10, frames)
                    c.fixture_move(boundary * tail, 1)
                    self.assertEqual(c.fixture_trip(), 0)
                    self.assertTrue(client.request("status")["armed"])
                    c.fixture_move(boundary, 1)
                    self.assertFalse(client.request("status")["armed"])
                    self.assertEqual(c.fixture_stop_reason(), 12)
                    self.assertEqual(c.fixture_preview_flags(), 0)
                    self.assertNotEqual(client.command(Action.SETPOINT, mode, rev, iq_a=-.125)["decision"], 0)
                    self.assertNotEqual(client.command(Action.START, mode, rev)["decision"], 0)
                    self.assertNotEqual(client.command(Action.ARM_MBDL4, mode, rev)["decision"], 0)
                    return
                if mode == Mode.SPEED:
                    board.advance(40, 4220)
                    self.assertGreater(c.fixture_iq_q24(), 0)
                if mode == Mode.CURRENT:
                    self.assertEqual(c.fixture_iq_q24(), 1 << 21)
                    self.assertEqual(client.command(Action.SETPOINT, mode, rev, iq_a=-.125)["decision"], 0)
                    board.advance(2, 4217)
                    self.assertEqual(c.fixture_iq_q24(), -(1 << 21))
                    for sign in (1, -1):
                        self.assertEqual(client.command(Action.SETPOINT, mode, rev, iq_a=sign*1.2)["decision"], 0)
                        board.advance(2, 4219 + (1-sign))
                        self.assertEqual(c.fixture_iq_q24(), sign*20132659)
                        self.assertEqual(client.command(Action.SETPOINT, mode, rev, iq_a=sign*1.21)["decision"], 2)
            board.advance(600, 4280)
            self.assertEqual(client.command(Action.SETPOINT, Mode.POSITION, rev, position_mm=.2)["decision"], 0)
            board.advance(200, 4300)
            if case == "stop_position":
                self.assertTrue(client.request("status")["armed"])
                self.assertEqual(client.command(Action.STOP)["decision"], 0)
                self.assertFalse(client.request("status")["armed"])
                print("FORMAL_FLOW_PASS", run.name, count, cset["v_limit"], cset["x_soft"])
                return
            data = (ctypes.c_uint32 * 11 * 43000)()
            count = c.fixture_packets(data)
            self.assertTrue(42000 < count < 43000, count)
            with (self.output / f"packets{int(reverse)}.hex").open("w") as stream:
                for row in data[:count]:
                    self.assertEqual(row[1], origin)
                    self.assertEqual(row[2], int(reverse))
                    stream.write(" ".join(f"{v:08x}" for v in row) + "\n")
            if not reverse:
                # Five PWM-enabled packets per window (idle gaps omitted). Keep the
                # seven payload words, with fresh testbench target/version tags.
                starts = (5000, 20000, 41998, 42138, 42160, count - 5)
                with (self.output / "windows.hex").open("w") as stream:
                    for start in starts:
                        for row in data[start:start+5]:
                            self.assertEqual(row[0] - row[1], 128)
                            stream.write("".join(f"{v:08x}" for v in reversed(row[3:10])) + "\n")
            board.advance(15000, 5718)
            self.assertTrue(client.request("status")["armed"])
            board.advance(10001, 6718)
            self.assertFalse(client.request("status")["armed"])
            self.assertEqual(client.request("status")["position_flags"], 0)
            self.assertEqual(client.command(Action.STOP)["decision"], 0)
            board.advance(3, 6720)
            client.request("qep-feedback", "enable")
            c.fixture_an706_qep((origin + 1500) & 0xffffffff, 8, 3)
            c.fixture_an706(8, 255, 143 | (512 if reverse else 0), 0)
            board.advance(80, 6728)
            self.assertEqual(client.request("status")["position_flags"], 0)
            prepare(Mode.CURRENT, True)
            self.assertEqual(client.command(Action.REFERENCE)["decision"], 0)
            board.advance(4, 6729)
            self.assertEqual(client.request("status")["position_flags"], 1)
            prepare(Mode.ALIGNMENT)
            board.advance(50, 6734)
            self.assertEqual(client.request("status")["position_flags"], 1)
            self.assertNotEqual(client.command(Action.PAUSE)["decision"], 0)
            if reverse:
                c.fixture_drop()
            else:
                c.fixture_an706(8, 255, 0, 0)
                board.advance(2, 6735)
            state = client.request("status")
            self.assertFalse(state["armed"])
            self.assertEqual(state["position_flags"], 0)

    def test_t11_preview(self):
        c = build_fixture(self.compiler, self.output, 3, unified=True, preview=True)
        with Loopback(c) as board, board.client() as client:
            identity = client.request("version")
            self.assertEqual(identity["application_id"], 0x41585208)
            self.assertTrue(identity["t11_preview"])
            self.assertFalse(identity["external_outputs"])
            pairs = (0, 58182, 0, 58182, 0, 58182, 0, 0, 0, 51200)
            for mask, gains in [(23, pairs), (31, (*pairs[:7], 58182, 0, 51200))]:
                self.assertTrue(client.request("an706-config", mask, mask, "nominal", *gains)["submitted"])
                self.assertEqual(c.fixture_an706_register(9), 51200)
            with self.assertRaises(RequestError):
                client.request("an706-config", 32, 23, "nominal", *pairs[:-1], -51200)
            rev = client.command(Action.SELECT, Mode.CURRENT)["accepted_revision"]
            self.assertGreater(rev, 0)
            self.assertEqual(client.command(Action.CONFIRM, Mode.CURRENT, rev)["decision"], 0)
            for action in (Action.ARM, Action.RELAY, Action.ENABLE, Action.START):
                self.assertNotEqual(client.command(action, Mode.CURRENT, rev)["decision"], 0)
            self.assertEqual(client.command(Action.DRIVER_RESET)["decision"], 5)
            client.request("qep-feedback", "enable")
            with board.lock:
                c.fixture_an706(8, 255, 143, 0)
            board.advance(80, 8)
            self.assertEqual(client.command(Action.CLEAR)["decision"], 0)
            board.advance(3, 9)
            self.assertEqual(client.command(Action.ARM, Mode.CURRENT, rev)["decision"], 0)
            board.advance(2, 10)
            self.assertNotEqual(client.command(Action.START, Mode.CURRENT, rev)["decision"], 0)
            for step, action in enumerate((Action.RELAY, Action.ENABLE, Action.START)):
                self.assertEqual(client.command(action, Mode.CURRENT, rev)["decision"], 0, action)
                board.advance(2, 11 + step)
                self.assertEqual(c.fixture_preview_flags(), (16, 48, 50)[step])
            board.advance(12000, 1213)
            self.assertTrue(client.request("status")["armed"])
            board.advance(24999, 3713)
            self.assertTrue(c.fixture_preview_flags())
            board.advance(2, 3714)
            self.assertFalse(client.request("status")["armed"])
            self.assertNotEqual(client.command(Action.START, Mode.CURRENT, rev)["decision"], 0)
            self.assertEqual(client.command(Action.STOP)["decision"], 0)
            self.assertFalse(client.request("status")["armed"])

    def test_an706_unified_no_power_and_direction(self):
        for reverse in (False, True):
            c = build_fixture(self.compiler, self.output, 3, unified=True)
            c.fixture_an706_direction.argtypes = [ctypes.c_bool]
            with self.subTest(reverse=reverse), Loopback(c) as board, board.client() as client:
                identity = client.request("version")
                self.assertEqual(identity["application_id"], 0x41585207)
                self.assertTrue(identity["an706_nominal"] and identity["qep_feedback"])
                gain = -58182 if reverse else 58182
                pairs = (6553600, gain, 0, 58182, 0, 58182, 0, 0, 0, 0)
                self.assertEqual(client.request("an706-config", 25, 7, "nominal", *pairs)["gain_source"], "nominal")
                self.assertEqual(c.fixture_an706_register(5), gain)
                self.assertEqual(client.request("qep-feedback", "enable")["rt_ctrl_enable"], 1)
                with board.lock:
                    c.fixture_an706_direction(reverse)
                    c.fixture_an706_calibration(1)
                    c.fixture_an706_qep(1230, 0x0d, 1)
                    c.fixture_an706_qep(1250, 0x0d, 1)
                client.request("an706-zero", 26, "isolated", "zero-current")
                with board.lock:
                    c.fixture_an706_calibration(3)
                    c.fixture_an706_qep(1250, 0x0d, 51)
                    c.fixture_an706_qep(1260, 0x0d, 1)
                sample = client.sample()
                self.assertEqual((sample["active_enable"], sample["gain_source"]), (7, "nominal"))
                self.assertEqual(sample["adc_lanes"][0]["active_version"], 26)
                self.assertTrue(sample["qep_feedback_qualified"])
                self.assertEqual(sample["qep_count"], 1260)
                self.assertAlmostEqual(sample["position_mm"], -.01 if reverse else .01)
                self.assertTrue(sample["speed_valid"])
                self.assertAlmostEqual(sample["speed_mm_s"], -2 if reverse else 2)
                self.assertFalse(sample["foc_vdc_valid"])
                for action in (Action.ARM, Action.START, Action.SETPOINT, Action.ALIGN_START, Action.DRIVER_RESET):
                    self.assertEqual(client.command(action, Mode.CURRENT, 1)["decision"], 5)
                client.command(Action.STOP)
                self.assertFalse(client.sample()["qep_buffer_requested"])
                c.fixture_an706_safe()

    def test_an706_qep_restarts_without_motion_permission(self):
        c = build_fixture(self.compiler, self.output, 3)
        with Loopback(c) as server, server.client() as client:
            def qep(count, fault, frames):
                with server.lock:
                    c.fixture_an706_qep(count, fault, frames)
                return client.sample()

            self.assertEqual(client.request("qep-feedback", "enable")["rt_ctrl_enable"], 1)
            self.assertFalse(qep(1240, 0x0d, 1)["position_valid"])
            first = qep(1250, 0x0d, 1)
            self.assertTrue(first["qep_feedback_qualified"] and first["position_valid"])
            self.assertEqual(first["position_mm"], 0)
            self.assertFalse(first["speed_valid"])
            positive = qep(1260, 0x0d, 50)
            self.assertAlmostEqual(positive["position_mm"], .01)
            self.assertTrue(positive["speed_valid"])
            self.assertGreater(positive["speed_mm_s"], 0)
            negative = qep(1245, 0x0f, 50)
            self.assertAlmostEqual(negative["position_mm"], -.005)
            self.assertLess(negative["speed_mm_s"], 0)
            self.assertFalse(qep(1245, 4, 1)["position_valid"])
            self.assertFalse(qep(1310, 0x0c, 1)["position_valid"])
            self.assertFalse(qep(1320, 0x0c, 1)["speed_valid"])
            client.command(Action.STOP)
            self.assertIsNone(client.sample()["position_mm"])
            self.assertFalse(qep(1320, 4, 1)["position_valid"])
            self.assertEqual(client.request("qep-feedback", "enable")["rt_ctrl_enable"], 1)
            self.assertFalse(qep(4510, 8, 1)["position_valid"])
            restored = qep(4520, 8, 1)
            self.assertEqual(restored["position_mm"], 0)
            self.assertNotEqual(restored["qep_feedback_epoch"], first["qep_feedback_epoch"])
            self.assertFalse(restored["speed_valid"])
            c.fixture_an706_safe()

    @classmethod
    def setUpClass(cls):
        if not hasattr(cls, "compiler"):
            cls.compiler = shutil.which("gcc")
            if cls.compiler is None:
                raise unittest.SkipTest("native GCC is needed for the R5 host fixture")
            cls.output = ROOT / ".runtime/experiment/motor_control_gem3" / uuid.uuid4().hex
            cls.output.mkdir(parents=True)

    def test_stream_commands_and_trace(self):
        with Loopback(build_fixture(self.compiler, self.output, 1)) as board:
            with socket.create_connection(("127.0.0.1", board.port), timeout=3) as raw:
                raw.sendall(b"1 vers")
                self.assertEqual(select.select([raw], [], [], .03)[0], [])
                raw.sendall(b"ion\r\n2 invalid\n")
                with raw.makefile("rb") as replies:
                    self.assertEqual(json.loads(replies.readline())["hardware_profile"], 1)
                    self.assertEqual(json.loads(replies.readline()), {"id": 2, "error": "BAD_REQUEST"})
            with board.client() as client:
                identity = client.request("version")
                self.assertEqual((identity["id"], identity["protocol"], identity["application_id"]),
                                 (1, 1, 0x41585205))
                sample = client.sample()
                self.assertEqual(sample["groups"], 15)
                self.assertEqual([sample[key] for key in ("ia_a", "ib_a", "ic_a", "id_a",
                                 "iq_a", "ud_v", "uq_v", "id_ref_a", "iq_ref_a")],
                                 [-1, .5, .5, .5, -.5, 8, -10, .25, -.125])
                self.assertEqual((sample["offset_a_counts"], sample["offset_b_counts"]), (2048.5, 2080))
                self.assertTrue(sample["position_valid"] and sample["speed_valid"])
                self.assertEqual((sample["position_mm"], sample["alignment_state"], sample["fault"]), (1, 0, 0))
                diag = client.request("diagnostics")
                self.assertEqual(len(diag["words"]), 80)
                self.assertEqual(diag["pwm_compare"], [1000, 2500, 4000])
                selected = client.command(Action.SELECT, Mode.CURRENT, iq_a=.125)
                revision = selected["accepted_revision"]
                self.assertEqual(selected["decision"], 0)
                self.assertFalse(client.request("status")["selection_confirmed"])
                self.assertEqual(client.sample()["sample_id"], sample["sample_id"])
                confirmed = client.command(Action.CONFIRM, Mode.CURRENT, revision)
                self.assertEqual(confirmed["decision"], 0)
                self.assertEqual(confirmed["firmware_request_id"], selected["firmware_request_id"] + 1)
                self.assertTrue(client.request("status")["selection_confirmed"])
                cleared = client.command(Action.CLEAR)
                self.assertEqual(cleared["firmware_request_id"], confirmed["firmware_request_id"] + 1)
                self.assertEqual(cleared["decision"], 0)
                board.advance(1, 1)
                self.assertEqual(client.command(Action.ARM, Mode.CURRENT, revision)["decision"], 0)
                board.advance(1, 2)
                self.assertEqual(client.command(Action.START, Mode.CURRENT, revision)["decision"], 0)
                board.advance(3, 3)
                running = client.sample()
                self.assertEqual(running["mode"], Mode.CURRENT)
                self.assertTrue(running["commit_accepted"])
                self.assertTrue(running["p0_valid"])
                self.assertEqual(client.command(Action.SETPOINT, Mode.CURRENT, revision,
                                                iq_a=1.0)["decision"], 2)
                capture = client.request("trace-start", 15)
                for time_ms in (4, 6, 8, 10, 12):
                    board.advance(20, time_ms)
                with self.assertRaisesRegex(RequestError, "TRACE_UNAVAILABLE"):
                    client.request("trace-read", capture["capture_id"], 0)
            # Reconnection restarts the PC ID. Firmware command IDs and trace survive.
            with board.client() as reconnected:
                resumed = reconnected.request("status")
                self.assertEqual(resumed["id"], 1)
                self.assertTrue(resumed["armed"])
                snapshot = reconnected.request("trace-stop")
                self.assertEqual(snapshot["count"], 5)
                self.assertEqual(snapshot["missed"], 76)
                self.assertEqual(snapshot["duplicates"], 0)
                self.assertFalse(snapshot["discontinuous"])
                path = self.output / "experiment.ndjson"
                reconnected.download(path)
                records = [json.loads(line) for line in path.read_text().splitlines()]
                self.assertEqual(records[0]["capture"]["capture_id"], capture["capture_id"])
                self.assertEqual(len(records), 6)
                self.assertTrue(all(record["groups"] == 15 for record in records[1:]))
                self.assertEqual([b["tick"] - a["tick"] for a, b in zip(records[1:], records[2:])],
                                 [100000] * 4)
                stopped = reconnected.command(Action.STOP)
                self.assertFalse(stopped["armed"])
                self.assertGreater(stopped["firmware_request_id"], cleared["firmware_request_id"])
                again = reconnected.command(Action.SELECT, Mode.SPEED)
                self.assertEqual(again["firmware_request_id"], stopped["firmware_request_id"] + 1)

    def test_real_calibrates_and_rejects_running_commands(self):
        with Loopback(build_fixture(self.compiler, self.output, 2)) as board, board.client() as client:
            identity = client.request("version")
            self.assertEqual(identity["hardware_profile"], 2)
            self.assertNotIn("qep_feedback", identity)
            with self.assertRaisesRegex(RequestError, "BAD_REQUEST"):
                client.request("qep-feedback", "enable")
            self.assertEqual(client.request("diagnostics")["rt_ctrl_enable"], 0)
            self.assertEqual(client.command(Action.CALIBRATE)["decision"], 4)
            for gains in ((0, 65536), (65536, -2147483649)):
                with self.assertRaisesRegex(RequestError, "BAD_GAINS"):
                    client.request("calibration-gains", *gains)
            self.assertEqual(client.command(Action.CALIBRATE)["decision"], 4)
            self.assertTrue(client.request("calibration-gains", -65536, 65536)["staged"])
            self.assertEqual(client.request("diagnostics")["rt_ctrl_enable"], 0)
            self.assertEqual(client.command(Action.CALIBRATE)["decision"], 0)
            self.assertEqual(client.request("diagnostics")["rt_ctrl_enable"], 1)
            board.advance(1, 2)
            for action in (Action.ARM, Action.START, Action.SETPOINT, Action.ALIGN_START, Action.DRIVER_RESET):
                self.assertEqual(client.command(action, Mode.CURRENT)["decision"], 5)
            self.assertFalse(client.request("status")["armed"])
            self.assertEqual(client.command(Action.STOP)["decision"], 0)
            self.assertEqual(client.request("diagnostics")["rt_ctrl_enable"], 0)

    def test_debug_qep_feedback_without_calibration(self):
        with Loopback(build_fixture(self.compiler, self.output, 2, qep=True)) as board, board.client() as client:
            self.assertTrue(client.request("version")["qep_feedback"])
            self.assertEqual(client.request("diagnostics")["rt_ctrl_enable"], 0)
            for args in ((), ("Enable",), ("enable", "extra")):
                with self.assertRaisesRegex(RequestError, "BAD_REQUEST"):
                    client.request("qep-feedback", *args)
            with self.assertRaisesRegex(RequestError, "REAL_INHIBITED"):
                client.request("calibration-gains", 65536, 65536)
            board.advance(51, 6)
            self.assertEqual(client.request("qep-feedback", "enable")["rt_ctrl_enable"], 1)
            for action in (Action.ARM, Action.START, Action.SETPOINT, Action.ALIGN_START,
                           Action.ALIGN_RESET, Action.DRIVER_RESET, Action.CALIBRATE, Action.CLEAR):
                self.assertEqual(client.command(action)["decision"], 5)
            board.advance(1, 7)
            diag = client.request("diagnostics")
            sample = client.sample()
            self.assertEqual((diag["rt_ctrl_enable"], diag["rt_fault"]), (1, 3))
            self.assertEqual((diag["words"][78] >> 7) & 31, 0x18)
            self.assertEqual(diag["words"][15], 0)
            self.assertFalse(sample["current_valid"])
            self.assertEqual(sample["mode"], Mode.IDLE)
            self.assertTrue(sample["position_valid"] and sample["speed_valid"])
            self.assertFalse(client.request("status")["armed"])
            self.assertEqual(client.command(Action.STOP)["decision"], 0)
            self.assertEqual(client.request("diagnostics")["rt_ctrl_enable"], 0)
            self.assertFalse(client.request("status")["armed"])
            with self.assertRaisesRegex(RequestError, "QEP_FEEDBACK_DENIED"):
                client.request("qep-feedback", "enable")
            board.advance(2, 8)
            diag = client.request("diagnostics")
            self.assertEqual(diag["rt_ctrl_enable"], 0)
            self.assertEqual((diag["words"][78] >> 7) & 31, 0x08)
            with board.lock:
                board.c.fixture_assert_qep_readonly()

    def test_timing_window_and_trace_ownership(self):
        fixture = build_fixture(self.compiler, self.output, 1, timing=True)
        fixture.fixture_check_timing_math()
        with Loopback(fixture) as board:
            with board.client() as client:
                self.assertEqual(client.request("version")["timing_schema"], 2)
                revision = client.command(Action.SELECT, Mode.CURRENT)["accepted_revision"]
                self.assertEqual(client.command(Action.CONFIRM, Mode.CURRENT, revision)["decision"], 0)
                self.assertEqual(client.command(Action.CLEAR)["decision"], 0)
                board.advance(1, 1)
                self.assertEqual(client.command(Action.ARM, Mode.CURRENT, revision)["decision"], 0)
                self.assertEqual(client.command(Action.START, Mode.CURRENT, revision)["decision"], 0)
                board.advance(5, 2)
                self.assertTrue(client.sample()["commit_accepted"])
                client.request("trace-start", 15)
                with self.assertRaisesRegex(RequestError, "TRACE_BUSY"):
                    client.request("timing-start", 0, 30, 1)
                summary = client.request("timing-start", 0, 1, 0)
                board.advance(11, 4)
                self.assertTrue(client.request("trace-status")["active"])
                self.assertEqual(client.request("timing-status")["capture_id"], summary["capture_id"])
                client.request("trace-stop")
                capture = client.request("timing-start", 2, 30, 1)
                board.advance(20, 6)
                self.assertTrue(client.request("timing-status")["active"])
                with self.assertRaisesRegex(RequestError, "TRACE_UNAVAILABLE"):
                    client.request("timing-read", capture["capture_id"], 0)
            board.advance(301, 36)
            with board.client() as client:
                info = client.request("timing-status")
                self.assertEqual((info["frames"], info["valid"], info["applied"]), (300, 300, 300))
                self.assertEqual((info["end_reason"], info["planned_frames"]), ("elapsed", 300))
                self.assertEqual((info["receipt_errors"], info["receipt_unresolved"], info["missing"]), (0, 0, 0))
                self.assertEqual(info["count"], 256)
                self.assertFalse(info["active"])
                self.assertFalse(client.command(Action.STOP)["armed"])
                with self.assertRaisesRegex(RequestError, "TRACE_BUSY"):
                    client.request("trace-start", 15)
                path = self.output / "timing.ndjson"
                client.timing_download(path)
                meta, *frames = map(json.loads, path.read_text().splitlines())
                self.assertEqual([row["metrics"][1]["count"] for row in meta["rates"]], [270, 27, 3])
                self.assertEqual(len(frames), 256)
                for previous, current in zip(frames, frames[1:]):
                    self.assertTrue(current["applied_coherent"])
                    self.assertEqual((current["applied_version"], current["applied_target"]),
                                     (previous["frame"]["version"], previous["frame"]["target"]))
                report = load_capture(path, "A")
                self.assertEqual(report["stable_timing"], "PASS")
                self.assertEqual(report["detail_scope"]["records"], 256)
                self.assertEqual(report["full_window_bounds"]["minimum_margin_cycles"], 4907)
                self.assertEqual(report["rates"]["base"]["accept_upper"]["detail_p99_us"], 0.02)
                meta["rates"][0]["metrics"][7]["count"] -= 1
                report = analyze(meta["capture"], meta["rates"], meta["evidence"], frames, "A")
                self.assertEqual(report["stable_timing"], "FAIL")
                self.assertIsNone(report["full_window_bounds"])
                client.request("timing-start", 100, 50, 0)
                board.advance(1, 150)
                client.request("timing-stop")
                idle = client.request("timing-status")
                self.assertEqual((idle["end_reason"], idle["planned_frames"]), ("not_started", 500))
                self.assertEqual((idle["frames"], idle["applied"], idle["missing"]), (0, 0, 0))
                idle_path = self.output / "timing-delay-stop.ndjson"
                client.timing_download(idle_path)
                self.assertEqual(load_capture(idle_path, "A")["stable_timing"], "INCOMPLETE")
                self.assertTrue(client.request("trace-start", 15)["active"])

    def test_timing_early_stop_and_events_after_detail_capacity(self):
        output = self.output / "timing_events"
        output.mkdir()
        fixture = build_fixture(self.compiler, output, 1, timing=True)
        with Loopback(fixture) as board, board.client() as client:
            def start_current(now):
                rev = client.command(Action.SELECT, Mode.CURRENT)["accepted_revision"]
                self.assertEqual(client.command(Action.CONFIRM, Mode.CURRENT, rev)["decision"], 0)
                self.assertEqual(client.command(Action.CLEAR)["decision"], 0)
                board.advance(1, now)
                self.assertEqual(client.command(Action.ARM, Mode.CURRENT, rev)["decision"], 0)
                self.assertEqual(client.command(Action.START, Mode.CURRENT, rev)["decision"], 0)
                board.advance(5, now + 1)

            start_current(1)
            client.request("timing-start", 0, 1, 0)
            board.advance(10, 3)
            self.assertTrue(client.request("timing-status")["active"])
            client.request("timing-stop")
            partial = client.request("timing-status")
            self.assertEqual(partial["end_reason"], "early_stop")
            self.assertEqual((partial["frames"], partial["planned_frames"], partial["applied"]), (10, 10, 9))
            self.assertEqual((partial["missing"], partial["receipt_unresolved"]), (0, 1))
            path = output / "early.ndjson"
            client.timing_download(path)
            self.assertEqual(load_capture(path, "A")["stable_timing"], "INCOMPLETE")

            client.request("timing-start", 0, 5, 0)
            board.advance(5, 4)
            client.request("timing-stop")
            partial = client.request("timing-status")
            self.assertEqual((partial["frames"], partial["planned_frames"], partial["missing"]), (5, 50, 0))
            self.assertEqual(partial["end_reason"], "early_stop")

            capture = client.request("timing-start", 0, 1, 0)
            board.advance(10, 5)
            # Cancel the last accepted packet before the drain IRQ reads its P0 receipt.
            client.command(Action.STOP)
            board.advance(1, 6)
            wrong_receipt = client.request("timing-status")
            self.assertEqual(wrong_receipt["end_reason"], "elapsed")
            self.assertEqual((wrong_receipt["frames"], wrong_receipt["applied"]), (10, 9))
            self.assertEqual((wrong_receipt["receipt_errors"], wrong_receipt["receipt_unresolved"]), (1, 0))
            receipt = client.request("timing-evidence", capture["capture_id"])["first_anomaly"]
            self.assertEqual(receipt["events"], 2)
            self.assertEqual(receipt["expected_version"], wrong_receipt["last"]["version"])
            self.assertEqual(receipt["expected_target"], wrong_receipt["last"]["target"])
            path = output / "missing-final-receipt.ndjson"
            client.timing_download(path)
            self.assertEqual(load_capture(path, "A")["stable_timing"], "FAIL")

            start_current(7)
            capture = client.request("timing-start", 0, 30, 1)
            board.advance(260, 30)
            self.assertFalse(client.command(Action.STOP)["armed"])
            board.advance(41, 35)
            stop = client.request("timing-evidence", capture["capture_id"])["transition_peak"]
            self.assertEqual(stop["frame"]["stop_reason"], 1)  # AX04B_STOP_REQUEST
            self.assertTrue(stop["events"] & 512)
            self.assertTrue(stop["ack_done_valid"])
            path = output / "stop-after-capacity.ndjson"
            client.timing_download(path)
            report = load_capture(path, "D")
            self.assertEqual(report["stable_timing"], "NOT_APPLICABLE")
            self.assertEqual(report["capture"]["valid"], 260)
            self.assertIsNone(report["full_window_bounds"])
            self.assertGreater(stop["frame"]["pl_tick"], report["detail_scope"]["last"]["pl_tick"])

            start_current(36)
            client.request("timing-start", 0, 30, 1)
            board.advance(260, 64)
            fixture.fixture_reject_late()
            board.advance(41, 70)
            path = output / "reject-after-capacity.ndjson"
            client.timing_download(path)
            report = load_capture(path, "C")
            capture = report["capture"]
            self.assertEqual((capture["frames"], capture["valid"], capture["rejects"]), (300, 260, 1))
            self.assertEqual(capture["late_or_target"], 1)
            self.assertEqual(report["stable_timing"], "FAIL")
            events = report["exceptional_irqs"]
            reject = events["first_anomaly"]["raw"]
            self.assertEqual(reject["frame"]["result"], 2)
            self.assertGreater(reject["frame"]["pl_tick"], report["detail_scope"]["last"]["pl_tick"])
            self.assertTrue(reject["attempted"] and not reject["accepted"] and reject["safety_reentry"])
            self.assertEqual(reject["before_id"], reject["frame"]["sample_id"])
            self.assertEqual(reject["after_id"], reject["frame"]["sample_id"])
            self.assertNotEqual(reject["accepted_target"], reject["frame"]["target"])
            self.assertEqual(events["anomaly_peak"]["raw"], reject)
            elapsed = events["anomaly_peak"]["durations_us"]
            self.assertGreater(elapsed["irq"], elapsed["submit"])
            self.assertGreater(elapsed["safety_reentry"], 0)
            self.assertNotIn("accept_upper", elapsed)
            self.assertEqual(sum(row["irq"]["count"] for row in report["rates"].values()), 260)

            # Stages absent on an early handler return cannot produce modulo differences.
            omitted = {**reject, "entry": 0xFFFFFFFD, "irq_end": 1,
                       "read_done_valid": False, "ack_done_valid": False, "model_ran": False,
                       "attempted": False, "safety_reentry": False}
            self.assertEqual(frame_metrics(omitted, capture), {"irq": 4})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cc", default="gcc")
    parser.add_argument("--output", type=Path, required=True)
    parsed, rest = parser.parse_known_args()
    parsed.output.mkdir(parents=True)
    MotorControlNetworkTests.compiler = parsed.cc
    MotorControlNetworkTests.output = parsed.output.resolve()
    unittest.main(argv=[__file__, *rest])
