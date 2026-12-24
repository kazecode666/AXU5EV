"""Studio history and independent physical observations for an E3 experiment."""

import csv
import json
from pathlib import Path
import shutil

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QFileDialog, QFrame, QHBoxLayout, QLabel, QListWidget,
                               QPlainTextEdit, QSplitter, QTableWidget, QTableWidgetItem,
                               QTabWidget, QVBoxLayout)

from .e3_records import describe_event, verdict, write_record
from .panels import button, label

CLASSIFICATION = {
    "接口实测": ("NOT_RUN", "通过", "未通过", "待确认"),
    "驱动响应": ("NOT_RUN", "通过", "未通过", "待确认"),
    "综合分类": ("NOT_RUN", "联锁拒绝", "输入未到达", "仅接口通过", "驱动响应通过", "未通过", "待确认"),
}


class History(QSplitter):
    def __init__(self, w):
        super().__init__()
        self.w, self.folder = w, None
        self.setChildrenCollapsible(False)
        side = QFrame(objectName="paper")
        self.addWidget(side)
        left = QVBoxLayout(side)
        left.addWidget(QLabel("E3  ·  逐次记录", objectName="sectionTitle"))
        self.list = QListWidget()
        self.list.currentTextChanged.connect(self.load)
        left.addWidget(self.list)
        left.addWidget(button("刷新目录", self.refresh))
        self.tabs = QTabWidget()
        self.summary = QPlainTextEdit(readOnly=True)
        self.raw = QPlainTextEdit(readOnly=True)
        self.tabs.addTab(self.summary, "指令与控制器时刻")
        self.tabs.addTab(self.raw, "session.ndjson")
        self.addWidget(self.tabs)
        panel = QFrame(objectName="paper")
        self.addWidget(panel)
        right = QVBoxLayout(panel)
        right.addWidget(QLabel("现场独立填写", objectName="sectionTitle"))
        right.addWidget(label("控制器受理无法证明接口电平或驱动响应。", "warning"))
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
        self.setSizes([270, 530, 420])
        self.load("")

    def refresh(self, selected=None):
        self.root = self.w.library.root / "E3"
        names = sorted((p.parent.name for p in self.root.glob("*/session.ndjson")), reverse=True)
        current = selected.name if selected else self.list.currentItem().text() if self.list.currentItem() else ""
        self.list.clear()
        self.list.addItems(names)
        self.list.setCurrentRow(names.index(current) if current in names else 0)
        self.list.setToolTip(str(self.root))

    def load(self, name):
        self.folder = None
        self.table.setRowCount(0)
        self.summary.clear()
        self.raw.clear()
        self.save_button.setEnabled(False)
        self.export_button.setEnabled(False)
        if not name:
            return
        path = self.root / name
        try:
            raw = (path / "session.ndjson").read_text(encoding="utf8")
            rows = [json.loads(line) for line in raw.splitlines()]
            with (path / "record.csv").open(encoding="utf-8-sig", newline="") as stream:
                record = next(csv.DictReader(stream))
            self.raw.setPlainText(raw)
            self.summary.setPlainText(f"{record['项目']}  ·  {record['阶段']}\n{verdict(rows)}\n\n" +
                                      "\n\n".join(describe_event(r) for r in rows))
        except (OSError, ValueError, IndexError, TypeError, StopIteration, KeyError, csv.Error) as exc:
            self.summary.setPlainText(f"记录不完整 · {exc}")
            return
        self.folder, self.record = path, record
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

    def save(self):
        if not self.folder:
            return False
        for i in range(self.table.rowCount()):
            key = self.table.verticalHeaderItem(i).text()
            combo = self.table.cellWidget(i, 0)
            self.record[key] = combo.currentText() if combo else self.table.item(i, 0).text()
        try:
            path = self.folder / "record.csv"
            tmp = path.with_suffix(".tmp")
            write_record(tmp, self.record)
            tmp.replace(path)
        except OSError as exc:
            self.w.report(f"记录未保存 · {exc}")
            return False
        self.w.report("已保存实测分类与备注")
        return True

    def choose(self):
        if self.save():
            parent = QFileDialog.getExistingDirectory(self, "导出本次记录到新子目录")
            if parent:
                self.export(Path(parent))

    def export(self, parent):
        folder = self.folder
        target = parent / folder.name

        def copy():
            target.mkdir(exist_ok=False)
            for name in ("session.ndjson", "record.csv"):
                shutil.copyfile(folder / name, target / name)
        self.w.library.jobs.submit(copy, lambda _: self.w.report(f"已导出到 {target}"))
