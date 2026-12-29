"""Optional read-only check against the first E4-4A PC trend and short window."""
import hashlib
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch
from uuid import uuid4
from zipfile import ZipFile

from test_motor_control_studio import (QApplication, QFontDatabase, QSettings, Qt, QTest,
                                       ROOT, Studio, style, until)
from scripts.motor_control_studio.charts import VOLTAGE_PHASES
from scripts.motor_control_studio.telemetry import load_record
from scripts.motor_control_studio.trend_reader import PageStart, read_page


@unittest.skipUnless(os.environ.get("E44_FIELD_DIR"), "Requires the two original E4-4A folders")
class FieldReplay(unittest.TestCase):
    def test_first_alignment(self):
        category = Path(os.environ["E44_FIELD_DIR"]).resolve(strict=True)
        pc, = category.glob("20261229_140518_*/trend.csv")
        trace, = category.glob("20261229_142617_*/trace.ndjson")
        originals = (pc, trace, pc.with_name("experiment.json"), trace.with_name("experiment.json"))
        def hashes():
            return {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in originals}
        before = hashes()
        self.addCleanup(lambda: self.assertEqual(hashes(), before))
        self.assertEqual(before[pc], "5b1a46cb839e8869fdce6959d6368259f605a4a8a4ddd575b2f29885ca8c034d")
        self.assertEqual(before[trace], "256a946a2eb8370e33bc690ca0d85530a7a8a6dc68904080253db6771c925d82")
        a, b = (json.loads(p.read_bytes()) for p in originals[2:])
        for key in ("boot", "net_boot", "firmware_commit"):
            self.assertEqual(a["device"][key], b["device"][key])
        info, rows = load_record(trace)
        self.assertEqual((len(rows), info["missed"]), (52, 5))
        # sample_id wraps three times in this recording. Locate the enclosing
        # PC interval solely by ticks from the same boot, then check the latch.
        start = PageStart()
        pages, previous, after, wraps, points = [], None, None, 0, 0
        while start:
            page, following = read_page(pc, start)
            for _, sample in page:
                if not sample:
                    continue
                points += 1
                if previous:
                    self.assertGreater(sample["tick"], previous["tick"])
                    wraps += sample["sample_id"] < previous["sample_id"]
                if after is None and sample["tick"] > rows[-1]["tick"]:
                    self.assertLess(previous["tick"], rows[0]["tick"])
                    after = sample
                    target_page = len(pages)
                    bracket = (previous["tick"], after["tick"])
                previous = sample
            pages.append(start)
            start = following
        self.assertEqual((points, wraps), (22808, 3))
        self.assertEqual(bracket, (115301095000, 115307960000))
        self.assertEqual((rows[0]["tick"], rows[-1]["tick"]), (115306975000, 115307255000))
        self.assertEqual(after["e4"]["first_sample"], rows[-1]["sample_id"] + 500)
        self.assertIn("电流超限", after["e4_events"])
        self.assertEqual(after["e4"]["first_reason"], 13)
        self.assertEqual(after["e4"]["first_peak_q24"], 25379397)

        out = ROOT / ".runtime/e4/review115/replay" / uuid4().hex
        self.assertFalse(out.is_relative_to(category))
        out.mkdir(parents=True)
        print("Local replay", out, "ticks", bracket, "pages", len(pages), "wraps", wraps, flush=True)
        settings = QSettings(str(out / "replay.ini"), QSettings.Format.IniFormat)
        settings.setValue("experimentRoot", str(out / "isolated"))
        app = QApplication.instance() or QApplication([])
        QFontDatabase.addApplicationFont("C:/Windows/Fonts/msyh.ttc")
        style(app)
        with patch("scripts.motor_control_studio.window.QSettings", return_value=settings), \
                patch("socket.create_connection", side_effect=AssertionError("offline only")), \
                patch("scripts.motor_control_studio.library.write_manifest", side_effect=AssertionError("read only")):
            w = Studio()
            try:
                w.resize(1710, 1020)
                w.show()
                w.nav[2].click()
                w.library.scan(pc.parent)
                w.library.scan(trace.parent)
                until(lambda: not w.library.jobs.pending, 20)
                e, r = w.experiments, w.records
                items = {Path(item.data(e.path_role)): item for item in
                         (e.list.item(i) for i in range(e.list.count()))}
                for path in (pc, trace):
                    e.list.setCurrentItem(items[path])
                    e.open_entry()
                    until(lambda: e.opened_path == str(path), 20)
                    if path == pc:
                        r.csv_pages = pages[:target_page+1]
                        r.request_page(target_page)
                        until(lambda: r.csv_index == target_page and not r.csv_job, 20)
                    graph = r.charts
                    graph.presets[VOLTAGE_PHASES].trigger()
                    QTest.qWait(250)
                    self.assertEqual(graph.indices, VOLTAGE_PHASES)
                    if path == pc:
                        event, = [line for line in graph.event_lines.values()
                                  if "电流超限" in line.toolTip()]
                        self.assertIn("事件标在下一次 PC 采样处", event.toolTip())
                        self.assertIn("相电流超限", event.label.toPlainText())
                        self.assertIn("1.51273", event.toolTip())
                        self.assertIn("1.5", event.toolTip())
                        self.assertIn(after["tick"], [s["tick"] for _, s in graph.rows if s])
                    else:
                        self.assertIn("5.6 ms", e.heading.text())
                        self.assertIn("5.6 ms", e.overview.toPlainText())
                        self.assertNotIn("856.39", e.overview.toPlainText())
                        self.assertIn("采集漏 5", r.file_state.text())
                        for key in ("ia_a", "ib_a", "ic_a"):
                            self.assertAlmostEqual(graph.curves[key].yData[0], rows[0][key])
                    items[path].setCheckState(Qt.CheckState.Checked)
                    self.assertTrue(w.grab().save(str(out / (path.stem + ".png"))))
                bundle = out / "E4-4A.zip"
                with patch("scripts.motor_control_studio.library.QFileDialog.getSaveFileName",
                           return_value=(str(bundle), "")):
                    QTest.mouseClick(w.library.bundle_button, Qt.MouseButton.LeftButton)
                until(lambda: not w.library.jobs.pending, 30)
                self.assertTrue(bundle.exists(), w.notice.text())
                with ZipFile(bundle) as z:
                    self.assertEqual(len(z.namelist()), 4)
                    for p in originals:
                        key, = [n for n in z.namelist() if n.endswith(f"_{p.parent.name}/{p.name}")]
                        self.assertEqual(hashlib.sha256(z.read(key)).hexdigest(), before[p])
                print("PASS same-boot trend + trace, trigger gap, four byte-exact ZIP members", flush=True)
            finally:
                w.close()
                until(lambda: w.worker is None and not w.library.jobs.pending, 20)


if __name__ == "__main__":
    unittest.main()
