"""E4 Qt handshake against a local C mailbox and TCP dispatcher only."""
import importlib.util
import json
import os
import shutil
import subprocess
from zipfile import ZipFile
from pathlib import Path
from time import monotonic
import unittest
from unittest.mock import patch
import uuid

from test_motor_control_studio import (Action, QApplication, QFontDatabase, QSettings, ROOT, Studio,
                                       style, until, native_compiler, Loopback, build_fixture)
from scripts.motor_control_studio.worker import E4_HANDSHAKE_SECONDS


class Handshake(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        if Path("C:/Windows/Fonts/msyh.ttc").is_file():
            QFontDatabase.addApplicationFont("C:/Windows/Fonts/msyh.ttc")
        style(cls.app)

    def test_app5_reader_with_app4_header(self):
        # Exact rollback A53 sources. Keep the live fixture's header-only
        # publisher so the old R5F payload is never interpreted as app5.
        commit = "b4d17da11791fe952e33f39401316df386b42719"
        root = ROOT / ".runtime/e4/handshake" / uuid.uuid4().hex
        root.mkdir(parents=True)
        frozen = root / "app5"
        archive = root / "app5.zip"
        subprocess.run(["git", "archive", "-o", str(archive), commit, "firmware/a53_ro",
                        "firmware/r5", "integration/r5_ethernet", "tests/test_motor_control_ethernet.py",
                        "tests/motor_control_ethernet_fixture.c", "verification/experiment/ax04b/test_r5_runtime.c",
                        "verification/experiment/ax05a/test_online.c"],
                       cwd=ROOT, check=True)
        with ZipFile(archive) as files:
            files.extractall(frozen)
        shutil.copyfile(ROOT / "tests/e2_fixture.c", frozen / "tests/e2_fixture.c")
        spec = importlib.util.spec_from_file_location("app5", frozen / "tests/test_motor_control_ethernet.py")
        protocol = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(protocol)
        with patch.object(protocol, "fixture_commit", return_value=commit):
            lib = protocol.build_fixture(native_compiler(), root, 3, unified=True, mbdl4=True, e2=True, e4=True,
                                         run=ROOT / ".runtime/e4/r13/profiles/formal")
        settings = QSettings(str(root / "isolated.ini"), QSettings.Format.IniFormat)
        settings.setValue("experimentRoot", str(root / "records"))
        with patch("scripts.motor_control_studio.window.QSettings", return_value=settings), Loopback(lib) as board:
            replies = []

            def publish(packet):
                replies.append(json.loads(packet))
                lib.fixture_app4_header()

            with board.lock:
                lib.fixture_e2_pause(1)
                lib.fixture_app4_header()
                board.reply_hook = publish
            w = Studio("127.0.0.1", board.port, demo_port=board.port)
            w.show()
            try:
                start = monotonic()
                w.connect_button.click()
                until(lambda: w.worker is None, E4_HANDSHAKE_SECONDS + 2)
                elapsed = monotonic() - start
                self.assertIn("A53 构建身份不匹配", w.notice.text())
                self.assertFalse(w.actions[Action.ARM].isEnabled())
                self.assertEqual(len(replies), 1)
                self.assertEqual(replies[0]["build_id"], "mbdl4-e4-unified-2")
                self.assertIs(replies[0]["data_valid"], False)
                print("PASS app5 A53", commit, "app4 ABI 0x45340003", len(replies), "invalid",
                      round(elapsed, 3), "s", replies[0], w.notice.text(), flush=True)
            finally:
                w.close()
                until(lambda: w.worker is None and not w.library.jobs.pending)

    def test_app15_rollback(self):
        self.check_rollback("d4", "app15", "4601fd7", "2e5613c80e7d9da27fe2144b660ad296213fbffb", 1)

    def test_app16_rollback(self):
        self.check_rollback("d5", "app16", "b354031", "2503e940db4b74a96966135b581ac57afabb230a", -1)

    def test_app17_rollback(self):
        self.check_rollback("d6", "app17", "f504832", "090ed6fa8052e39fbe80bfa543312b73a9924d12", -1)

    def test_app22_rollback(self):
        from scripts.motor_control_studio.parameters import APP22
        self.check_rollback("d6", "app22", "d55fa75", APP22, -1)

    def check_rollback(self, profile, app, source, commit, sign):
        """Compile the historical A53/R5 pair with the corresponding original package."""
        from scripts.motor_control_studio.parameters import config_for
        root = ROOT / ".runtime/e4/handshake" / uuid.uuid4().hex
        root.mkdir(parents=True)
        frozen = root / app
        archive = root / f"{app}.zip"
        subprocess.run(["git", "archive", "-o", str(archive), source, "firmware/a53_ro", "firmware/r5",
                        "integration/r5_ethernet", "tests/test_motor_control_ethernet.py", "tests/e2_fixture.c",
                        "tests/motor_control_ethernet_fixture.c", "verification/experiment/ax04b/test_r5_runtime.c",
                        "verification/experiment/ax05a/test_online.c"], cwd=ROOT, check=True)
        with ZipFile(archive) as files:
            files.extractall(frozen)
        spec = importlib.util.spec_from_file_location(app, frozen / "tests/test_motor_control_ethernet.py")
        protocol = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(protocol)
        with patch.object(protocol, "fixture_commit", return_value=commit):
            lib = protocol.build_fixture(native_compiler(), root, 3, unified=True, mbdl4=True, e2=True, e4=True,
                         run=Path(os.environ.get(f"E4_{profile.upper()}_PACKAGE",
                                                 f"D:/Project/AXU5EV/.runtime/e4/{profile}/package")))
        settings = QSettings(str(root / "isolated.ini"), QSettings.Format.IniFormat)
        settings.setValue("experimentRoot", str(root / "records"))
        with patch("scripts.motor_control_studio.window.QSettings", return_value=settings), Loopback(lib) as board:
            lib.fixture_e2_stream(1)
            replies = []
            board.reply_hook = lambda packet: replies.append(json.loads(packet))
            w = Studio("127.0.0.1", board.port, demo_port=board.port)
            w.show()
            try:
                w.connect_button.click()
                until(lambda: w.worker is None or w.identity and w.control and w.latest)
                if app == "app22":
                    from scripts.motor_control_studio.parameters import power_ready
                    self.assertTrue(power_ready(w.identity), w.notice.text())
                    self.assertFalse(w.identity.get("read_only"))
                    self.assertTrue(all(box.isHidden() for box in w.loop_boxes.values()))
                    self.assertNotIn("loops", w.latest)
                else:
                    self.assertTrue(w.identity.get("read_only"), w.notice.text())
                self.assertEqual(w.identity["firmware_commit"], commit)
                self.assertEqual(config_for(w.identity)["values"]["phase_sign"], [sign] * 3)
                self.assertFalse(w.actions[Action.ARM].isEnabled())
                self.assertFalse(w.actions[Action.PREPARE].isEnabled())
                self.assertTrue(w.actions[Action.STOP].isEnabled())
                w.actions[Action.STOP].click()
                until(lambda: any("decision" in p for p in replies))
                self.assertEqual([p["decision"] for p in replies if "decision" in p], [0])
                print("PASS", app, "paired" if app == "app22" else "read-only", "and STOP", commit, root)
                w.disconnect_button.click()
                until(lambda: w.worker is None)
            finally:
                w.close()
                until(lambda: w.worker is None and not w.library.jobs.pending)

    def test_tuning_lost_receipt(self):
        from scripts.motor_control_client import Mode
        from scripts.motor_control_studio.parameters import ALIGNMENT_FIRMWARE
        from scripts.motor_control_studio.worker import ObservedClient
        root = ROOT / ".runtime/pr120" / uuid.uuid4().hex
        root.mkdir(parents=True)
        subprocess.run(["git", "diff", "--exit-code", ALIGNMENT_FIRMWARE, "--", "firmware/a53_ro",
                        "firmware/r5", "generated/experiment/e4_10"], cwd=ROOT, check=True)
        with patch("test_motor_control_ethernet.fixture_commit", return_value=ALIGNMENT_FIRMWARE):
            lib = build_fixture(native_compiler(), root, 3, unified=True, mbdl4=True, e2=True, e4=True,
                                run=Path(os.environ["E4_PACKAGE"]))
        settings = QSettings(str(root / "isolated.ini"), QSettings.Format.IniFormat)
        settings.setValue("experimentRoot", str(root / "records"))
        submitted = []
        original = ObservedClient.command

        def drop_reply(client, action, *args, **kwargs):
            reply = original(client, action, *args, **kwargs)
            if action == Action.SPEED_CONFIG:
                board.advance(100, 0)
                submitted.append(reply)
                raise TimeoutError("test: lost tuning receipt")
            return reply

        with patch("scripts.motor_control_studio.window.QSettings", return_value=settings), Loopback(lib) as board:
            lib.fixture_e2_stream(1)
            w = Studio("127.0.0.1", board.port, demo_port=board.port)
            w.show()
            box = w.e4.deck.tuning
            try:
                with patch.object(ObservedClient, "command", drop_reply):
                    w.connect_button.click()
                    until(lambda: w.control and w.latest)
                    w.e4.deck.pick(Mode.SPEED)
                    with patch.object(w.an706_panel, "confirm_for", return_value=True):
                        w.an706_panel.enable_qep()
                    board.advance(120, 0)
                    until(lambda: box.ready)
                    box.inputs["kp_asr"].lineEdit().setText("0.019875")
                    box.apply.click()
                    until(lambda: w.worker is None)
                    self.assertEqual(submitted[0]["decision"], 0)
                    self.assertIn("未确认", box.note)
                    w.connect_button.click()
                    until(lambda: w.control and w.latest)
                    self.assertEqual(w.latest["loops"]["speed_version"], 1, w.latest["loops"])
                    self.assertEqual(w.latest["loops"]["kp_asr"], .019875)
                    self.assertFalse(w.latest["loops"]["speed_active"])
                    self.assertEqual(len(submitted), 1)
                    self.assertEqual(json.loads(settings.value(box.key))[0], .019875)
                    self.assertFalse(w.control["armed"])
                    print("PASS dropped accepted receipt, readback after reconnect, no replay")
            finally:
                w.close()
                until(lambda: w.worker is None and not w.library.jobs.pending)

    def test_prior_abi_timeout_and_reconnect(self):
        root = ROOT / ".runtime/e4/handshake" / uuid.uuid4().hex
        root.mkdir(parents=True)
        print("Output", root, flush=True)
        from scripts.motor_control_studio.parameters import ALIGNMENT_FIRMWARE, power_ready
        subprocess.run(["git", "diff", "--exit-code", ALIGNMENT_FIRMWARE, "--", "firmware/a53_ro",
                        "firmware/r5", "generated/experiment/e4_10"], cwd=ROOT, check=True)
        with patch("test_motor_control_ethernet.fixture_commit", return_value=ALIGNMENT_FIRMWARE):
            lib = build_fixture(native_compiler(), root, 3, unified=True, mbdl4=True, e2=True, e4=True,
                                run=Path(os.environ.get("E4_PACKAGE", "D:/Project/AXU5EV/.runtime/e4/d6/package27b")))
        settings = QSettings(str(root / "isolated.ini"), QSettings.Format.IniFormat)
        settings.setValue("experimentRoot", str(root / "records"))
        replies = []
        with patch("scripts.motor_control_studio.window.QSettings", return_value=settings), Loopback(lib) as board:
            w = Studio("127.0.0.1", board.port, demo_port=board.port)
            w.resize(1710, 1020)
            w.show()
            try:
                def waiting(packet):
                    replies.append(json.loads(packet))
                for header in (lib.fixture_app4_header, lib.fixture_app7_header, lib.fixture_app9_header,
                               lib.fixture_app15_header, lib.fixture_app16_header):
                    def old(packet, publish=header):
                        waiting(packet)
                        publish()

                    with board.lock:
                        lib.fixture_e2_pause(1)
                        header()
                        board.reply_hook = old
                        replies.clear()
                    w.connect_button.click()
                    until(lambda: w.worker is None)
                    self.assertIn("不兼容", w.notice.text())
                    self.assertEqual(replies[-1]["error"], "R5_ABI_MISMATCH")
                    self.assertFalse(w.actions[Action.ARM].isEnabled())
                    print("PASS", header.__name__, w.notice.text(), flush=True)
                w.grab().save(str(root / "abi.png"))
                # STOP remains routable. An incompatible peer cannot confirm it.
                with board.client() as client:
                    with self.assertRaisesRegex(ConnectionError, "STOP_UNCONFIRMED"):
                        client.command(Action.STOP)

                # The old A53 can report only data_valid=false. A stationary
                # residual mailbox is indistinguishable from a stopped R5F.
                with board.lock:
                    board.reply_hook = waiting
                    lib.fixture_e2_restart()
                    replies.clear()
                start = monotonic()
                w.connect_button.click()
                until(lambda: len(replies) >= 2)
                self.assertTrue(w.disconnect_button.isEnabled())
                self.assertFalse(w.actions[Action.ARM].isEnabled())
                until(lambda: w.worker is None, E4_HANDSHAKE_SECONDS + 2)
                elapsed = monotonic() - start
                self.assertIn("R5F 握手超时", w.notice.text())
                self.assertIn("双核版本", w.notice.text())
                self.assertLess(elapsed, E4_HANDSHAKE_SECONDS + 2)
                self.assertTrue(all(row.get("data_valid") is False for row in replies))
                print("PASS no valid frame", round(elapsed, 3), "s", len(replies), w.notice.text(), flush=True)
                w.grab().save(str(root / "timeout.png"))

                replies.clear()
                w.connect_button.click()
                until(lambda: len(replies) >= 2)
                w.disconnect_button.click()
                until(lambda: w.worker is None)
                print("PASS waiting cancelled", w.notice.text())
                replies.clear()
                w.connect_button.click()
                until(lambda: len(replies) >= 2)
                with board.lock:
                    lib.fixture_e2_pause(0)
                    lib.fixture_e2_stream(1)
                until(lambda: w.identity and w.control and w.latest)
                self.assertTrue(any(row.get("data_valid") is True for row in replies))
                self.assertEqual(w.identity["r5_commit"], w.identity["a53_commit"])
                self.assertTrue(power_ready(w.identity))
                self.assertFalse(w.identity.get("read_only"))
                self.assertFalse(w.control["armed"])
                self.assertTrue(w.actions[Action.STOP].isEnabled())
                self.assertFalse(w.actions[Action.PREPARE].isEnabled())
                print("PASS delayed start and recovered pair", w.identity["r5_commit"], "STOP available")
                w.disconnect_button.click()
                until(lambda: w.worker is None)
            finally:
                w.close()
                until(lambda: w.worker is None and not w.library.jobs.pending)


if __name__ == "__main__":
    unittest.main()
