"""Studio history and independent physical observations for an E3 experiment."""

import csv
import json
from pathlib import Path
import shutil

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QFileDialog, QFrame, QHBoxLayout, QLabel,
                               QPlainTextEdit, QSplitter, QTableWidget, QTableWidgetItem,
                               QTabWidget, QVBoxLayout)

from .e3_records import describe_event, verdict, write_record
from .panels import button, label

CLASSIFICATION = {
    "接口实测": ("NOT_RUN", "通过", "未通过", "待确认"),
    "驱动响应": ("NOT_RUN", "通过", "未通过", "待确认"),
    "综合分类": ("NOT_RUN", "联锁拒绝", "输入未到达", "仅接口通过", "驱动响应通过", "未通过", "待确认"),
}


def read_record(folder):
    with (folder / "record.csv").open(encoding="utf-8-sig", newline="") as stream:
        record = next(csv.DictReader(stream))
    if record.get("实验号") != folder.name:
        raise ValueError("实验号与记录目录不符")
    return record


class History(QSplitter):
    def __init__(self, w):
        super().__init__()
        self.w, self.folder = w, None
        self.drafts = {}
        self.setChildrenCollapsible(False)
        self.tabs = QTabWidget()
        self.summary = QPlainTextEdit(readOnly=True)
        self.raw = QPlainTextEdit(readOnly=True)
        self.tabs.addTab(self.summary, "指令与控制器时刻")
        self.tabs.addTab(self.raw, "高级 · 原始日志")
        self.addWidget(self.tabs)
        panel = QFrame(objectName="paper")
        self.addWidget(panel)
        right = QVBoxLayout(panel)
        right.addWidget(QLabel("现场独立填写", objectName="sectionTitle"))
        right.addWidget(label("控制器受理无法证明接口电平或驱动响应。", "warning"))
        self.draft_hint = label("未保存的编辑仅暂存在本窗口，重选原记录可继续填写。", "detail")
        right.addWidget(self.draft_hint)
        self.table = QTableWidget(0, 1)
        self.table.setHorizontalHeaderLabels(["实测、测点与附件"])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.verticalHeader().setMaximumWidth(170)
        right.addWidget(self.table)
        row = QHBoxLayout()
        self.save_button = button("保存实测", self.save, "primary")
        self.export_button = button("导出本次…", self.choose)
        row.addWidget(self.save_button)
        row.addWidget(self.export_button)
        right.addLayout(row)
        self.setSizes([530, 420])
        self.load("")

    def edits(self):
        changed = {}
        for i in range(self.table.rowCount()):
            key = self.table.verticalHeaderItem(i).text()
            # A live text editor holds the latest value until focus moves.
            field = self.table.cellWidget(i, 0) or self.table.item(i, 0)
            value = field.currentText() if isinstance(field, QComboBox) else field.text()
            if value != self.record.get(key, ""):
                changed[key] = value
        return changed

    def load(self, path):
        if path and path == self.folder:
            return
        if self.folder:
            changes = self.edits()
            if changes:
                self.drafts[self.folder] = changes
        self.draft_hint.setVisible(bool(self.drafts))
        self.folder, self.record = None, {}
        self.table.setRowCount(0)
        self.summary.clear()
        self.raw.clear()
        self.save_button.setEnabled(False)
        self.export_button.setEnabled(False)
        if not path:
            self.summary.setPlainText("请选择接口测试记录")
            return
        try:
            raw = (path / "session.ndjson").read_text(encoding="utf8")
            rows = [json.loads(line) for line in raw.splitlines()]
            record = read_record(path)
            self.raw.setPlainText(raw)
            self.summary.setPlainText(f"{record['项目']}  ·  {record['阶段']}\n{verdict(rows)}\n\n" +
                                      "\n\n".join(describe_event(r) for r in rows))
        except (OSError, ValueError, IndexError, TypeError, StopIteration, KeyError, csv.Error) as exc:
            self.summary.setPlainText(f"记录不完整 · {exc}")
            return
        self.folder, self.record = path, record
        record = record | self.drafts.pop(path, {})
        fields = [*CLASSIFICATION, "继电器吸合和释放声音备注"]
        fields += [key for key in record if key not in fields]
        self.table.setRowCount(len(fields))
        self.table.setVerticalHeaderLabels(fields)
        for i, key in enumerate(fields):
            if key in CLASSIFICATION:
                combo = QComboBox()
                combo.addItems(CLASSIFICATION[key])
                combo.setCurrentText(record[key])
                self.table.setCellWidget(i, 0, combo)
            else:
                item = QTableWidgetItem(record.get(key, ""))
                if key in ("项目", "阶段", "实验号", "日期", "boot", "net_boot", "控制器结果", "STOP后新帧"):
                    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.table.setItem(i, 0, item)
        self.save_button.setEnabled(True)
        self.export_button.setEnabled(True)

    def target(self):
        exp = self.w.experiments
        if (self.folder and self.w.tabs.currentWidget() is exp and exp.selected() in exp.sessions
                and exp.stack.currentWidget() is self and exp.selected() == str(self.folder)
                and self.record["实验号"] == self.folder.name):
            return self.folder
        self.w.report("请重新选中要保存或导出的 E3 记录。")
        return None

    def save(self):
        folder = self.target()
        if not folder:
            return False
        try:
            record = self.record | self.edits()
            if (record["实验号"] != folder.name or not (folder / "session.ndjson").is_file()
                    or read_record(folder) != self.record):
                raise ValueError("实验记录已变更，请重新选中并核对")
            if record != self.record:
                path = folder / "record.csv"
                tmp = path.with_suffix(".tmp")
                write_record(tmp, record)
                tmp.replace(path)
                self.record = record
        except (OSError, ValueError, StopIteration, csv.Error) as exc:
            self.w.experiments.list.clearSelection()
            self.w.report(f"记录未保存 · {exc}")
            return False
        self.draft_hint.setVisible(bool(self.drafts))
        self.w.report("已保存实测分类与备注")
        return True

    def choose(self):
        folder = self.target()
        if not folder:
            return
        parent = QFileDialog.getExistingDirectory(self, "导出本次记录到新子目录")
        if not parent:
            return
        # The dialog runs a nested event loop. Never save before it returns.
        if self.target() != folder:
            self.w.report("选中记录已变化，已取消导出。")
            return
        self.export(Path(parent))

    def export(self, parent):
        folder = self.folder
        if not self.save() or self.target() != folder:
            return
        target = parent / folder.name

        def copy():
            target.mkdir(exist_ok=False)
            for name in ("session.ndjson", "record.csv"):
                shutil.copyfile(folder / name, target / name)
        self.w.library.jobs.submit(copy, lambda _: self.w.report(f"已导出到 {target}"))
