"""Record-name focus and IME routing on real Studio widgets, without a device or a socket."""
from pathlib import Path
from tempfile import mkdtemp
import unittest
from unittest.mock import patch

from test_motor_control_studio import Action, QApplication, QFontDatabase, QSettings, QTest, Qt, Studio, style, until
from PySide6.QtCore import QPoint
from PySide6.QtGui import QInputMethodEvent
from PySide6.QtTest import QSignalSpy


class RecordName(unittest.TestCase):
    def setUp(self):
        self.app = QApplication.instance() or QApplication([])
        font = Path("C:/Windows/Fonts/msyh.ttc")
        if self.app.platformName() == "offscreen" and font.is_file():
            QFontDatabase.addApplicationFont(str(font))
        style(self.app)
        root = Path(mkdtemp(prefix="studio-record-name-"))
        settings = QSettings(str(root / "isolated.ini"), QSettings.Format.IniFormat)
        settings.setValue("experimentRoot", str(root / "records"))
        with patch("scripts.motor_control_studio.window.QSettings", return_value=settings):
            self.w = w = Studio()
        self.addCleanup(w.close)
        w.identity = {"hardware_profile": 3}
        w.refresh_controls()
        w.resize(1366, 768)
        w.show()
        w.activateWindow()
        until(lambda: w.isActiveWindow() and not w.library.jobs.pending)

    def click(self, widget):
        # Use the actual window dispatch path, including clicks outside the panel.
        pos = widget.mapTo(self.w, widget.rect().center())
        QTest.mouseClick(self.w.windowHandle(), Qt.LeftButton, Qt.NoModifier, pos)
        self.app.processEvents()

    def test_edit_and_record(self):
        w, app = self.w, self.app
        editor = w.record_name
        clicks = [QSignalSpy(b.clicked) for b in (w.start_trend_button, *w.trace_buttons.values())]
        self.click(w.record_button)
        self.click(w.record_group)
        QTest.keyClick(app.focusWindow(), Qt.Key_Down)
        QTest.keyClick(app.focusWindow(), Qt.Key_Return)
        self.assertEqual(w.library.category.currentIndex(), 1)
        self.click(editor)
        self.assertIs(app.focusWidget(), editor)
        self.assertIs(app.focusObject(), editor)
        self.assertEqual(editor.maxLength(), 50)
        self.assertEqual(editor.text(), "")

        # Route through the IME focus object. Sending directly to editor masks the Windows popup bug.
        for pinyin, words, previous in [("zhongwen", "中文", ""), ("ceshi", "测试", "中文")]:
            before = editor.inputMethodQuery(Qt.ImCursorRectangle)
            app.sendEvent(app.focusObject(), QInputMethodEvent(pinyin, []))
            preedit = editor.inputMethodQuery(Qt.ImCursorRectangle)
            self.assertGreater(preedit.x(), before.x())
            ticks = QSignalSpy(w.timer.timeout)
            until(lambda: ticks.count() >= 2)
            self.assertEqual(editor.inputMethodQuery(Qt.ImCursorRectangle), preedit)
            self.assertEqual(w.library.name.text(), previous)
            self.assertIs(app.focusObject(), editor)
            commit = QInputMethodEvent()
            commit.setCommitString(words)
            app.sendEvent(app.focusObject(), commit)
            self.assertEqual(editor.text(), previous + words)
            self.assertEqual(w.library.name.text(), previous + words)

        y = editor.rect().center().y()
        def at(index):
            return next(QPoint(x, y) for x in range(editor.width())
                        if editor.cursorPositionAt(QPoint(x, y)) == index)
        QTest.mousePress(editor, Qt.LeftButton, pos=at(2))
        QTest.mouseMove(editor, at(0))
        w.refresh_controls()
        QTest.mouseRelease(editor, Qt.LeftButton, pos=at(0))
        self.assertEqual(editor.selectedText(), "中文")
        QTest.keyClicks(editor, "AB")
        self.assertEqual(editor.text(), "AB测试")
        QTest.keyClick(editor, Qt.Key_Z, Qt.ControlModifier)
        QTest.keyClick(editor, Qt.Key_End)
        for key in (Qt.Key_Return, Qt.Key_Return, Qt.Key_Space):
            QTest.keyClick(app.focusWindow(), key)
        QTest.keyClicks(editor, "A")
        for key in (Qt.Key_1, Qt.Key_2, Qt.Key_Left, Qt.Key_Right, Qt.Key_Backspace):
            QTest.keyClick(app.focusWindow(), key)
        self.assertEqual(editor.text(), "中文测试 A1")
        if app.platformName() == "offscreen":  # Never write the Windows clipboard.
            app.clipboard().setText("临时")
            QTest.keyClick(app.focusWindow(), Qt.Key_V, Qt.ControlModifier)
            self.assertEqual(editor.text(), "中文测试 A1临时")
            QTest.keyClick(app.focusWindow(), Qt.Key_Z, Qt.ControlModifier)
        self.assertIs(app.focusObject(), editor)
        self.assertTrue(editor.isVisible())
        self.assertFalse(any(spy.count() for spy in clicks))
        self.assertIsNone(w.experiments.pc)
        with patch.object(w, "send_action") as send:
            self.click(w.actions[Action.STOP])
            send.assert_called_once_with(Action.STOP)
        self.assertFalse(editor.isVisible())
        self.click(w.record_button)
        self.assertEqual(w.record_group.currentIndex(), 1)
        self.assertEqual(editor.text(), "中文测试 A1")
        self.click(w.start_trend_button)
        until(lambda: w.trend_file and not w.library.jobs.pending)
        self.assertFalse(editor.isVisible())
        cap = w.experiments.pc
        self.click(w.record_button)
        QTest.keyClicks(editor, "x")
        self.assertEqual(w.library.name.text(), "中文测试 A1x")
        QTest.keyClicks(editor, "x" * 50)
        self.assertEqual(len(w.library.name.text()), 50)
        QTest.keyClick(editor, Qt.Key_A, Qt.ControlModifier)
        QTest.keyClick(editor, Qt.Key_Backspace)
        self.assertEqual(w.library.name.text(), "")
        self.assertIs(w.experiments.pc, cap)
        self.assertEqual(cap.record["name"], "中文测试 A1")
        self.assertIsNone(cap.duration)
        QTest.keyClick(app.focusWindow(), Qt.Key_Escape)
        self.assertFalse(editor.isVisible())
        self.click(w.stop_trend_button)
        until(lambda: not w.library.jobs.pending)
        self.assertEqual(w.experiments.index[str(cap.path)]["name"], "中文测试 A1")
        self.click(w.record_button)
        self.assertEqual(editor.text(), "")
        self.click(w.start_trend_button)
        until(lambda: w.trend_file and not w.library.jobs.pending)
        self.assertRegex(w.experiments.pc.record["name"], r"^\d{4}-\d{2}-\d{2} \d{2}时\d{2}分\d{2}秒$")
        self.click(w.stop_trend_button)
        until(lambda: not w.library.jobs.pending)


if __name__ == "__main__":
    unittest.main()
