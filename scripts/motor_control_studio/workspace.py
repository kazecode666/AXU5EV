"""Persist view preferences only. No operation, permission or setpoint is serialized."""

import json
from .drive_strip import DriveStrip

from PySide6.QtCore import Qt, QSize
from PySide6.QtWidgets import (QComboBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QMenu, QSizePolicy, QSplitter,
                                QSplitterHandle, QToolButton, QVBoxLayout, QWidget)
from scripts.motor_control_client import Action
from .panels import button
from .monitor import FIELDS
from .tuning import LEGACY_GROUPS, NAMES, Tuning

RATIOS = {"标准布局": (18, 62, 20), "波形优先": (15, 85, 0), "控制优先": (28, 52, 20),
          "参数优先": (15, 55, 30), "全屏观测": (0, 100, 0)}


class Handle(QSplitterHandle):
    def mouseDoubleClickEvent(self, event):
        splitter = self.splitter()
        index = splitter.indexOf(self)
        splitter.home(0 if abs(index) == 1 else 2)
        event.accept()


class Columns(QSplitter):
    def createHandle(self):
        return Handle(self.orientation(), self)


class Workspace(QWidget):
    def __init__(self, w, columns):
        super().__init__()
        self.w = w
        self.columns = columns
        self.charts = w.charts
        self.tuning = Tuning(w)
        self.tuning.setMinimumWidth(310)
        self.tuning.setMaximumWidth(1000)
        columns.addWidget(self.tuning)
        columns.home = self.home
        columns.setHandleWidth(6)
        self.weights = [18, 62, 20]
        self.previous = [18, 62, 20]
        self.before_zoom = None
        self.custom = json.loads(w.settings.value("workspaces", "{}"))
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(8)
        self.band = QWidget()
        self.band.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        bar = QHBoxLayout(self.band)
        bar.setContentsMargins(0, 1, 0, 0)
        bar.setSpacing(8)
        self.drive = DriveStrip(w)
        self.quick = self.drive.quick
        w.header_tools.addWidget(self.drive)
        w.header_tools.addStretch()
        self.layouts = QComboBox()
        self.layouts.setMinimumWidth(127)
        self.layouts.setMaximumWidth(185)
        self.layouts.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        self.layouts.setToolTip("工作区布局 · 三栏宽度和显示偏好")
        self.layouts.setAccessibleName("工作区布局")
        self.layouts.addItems([*RATIOS, *self.custom])
        self.layouts.setPlaceholderText("自定义")
        self.layouts.textActivated.connect(self.activate)
        bar.addWidget(self.layouts)
        self.manage = button("管理", self.manage_layouts)
        self.manage.setToolTip("保存、更新或恢复标准工作区")
        bar.addWidget(self.manage)
        self.folds = {}
        for side, name in ((0, "控制"), (2, "参数")):
            item = button(name, lambda checked=False, i=side: self.fold(i))
            item.setCheckable(True)
            bar.addWidget(item)
            self.folds[side] = item
        self.zoom = w.full_plot
        self.more = QToolButton()
        self.more.setText("工作区")
        self.more.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.more.setMenu(QMenu(self.more))
        self.more.menu().aboutToShow.connect(self.workspace_menu)
        bar.addWidget(self.more)
        w.header_tools.addWidget(self.band)

        self.editor = QWidget()
        line = QHBoxLayout(self.editor)
        line.setContentsMargins(0, 0, 0, 0)
        self.name = QLineEdit(placeholderText="工作区名称")
        self.name.setMaxLength(42)
        line.addWidget(self.name)
        for title, fn in (("另存", self.save_as), ("更新", self.replace), ("重命名", self.rename),
                          ("删除此布局", self.remove), ("恢复标准", self.reset_standard)):
            line.addWidget(button(title, fn))
        outer.addWidget(self.editor)
        self.editor.hide()
        outer.addWidget(columns, 1)
        self.plot_menu = QMenu(self)
        self.plot_menu.aboutToShow.connect(self.build_plot_menu)
        w.plot_config.setMenu(self.plot_menu)
        self.cached = json.loads(w.settings.value("lastWorkspace", "null"))
        columns.splitterMoved.connect(self.dragged)
        self.ready = False
        self.compact = None
        self.auto_expand = not self.cached
        self.short = False
        for section in w.sections[1:3]:
            section.clicked.connect(self.manual_sections)

    def arrange_header(self):
        compact = self.w.width() < 1370
        self.more.setVisible(compact)
        for item in (self.layouts, self.manage, *self.folds.values()):
            item.setVisible(not compact)

    def workspace_menu(self):
        menu = self.more.menu()
        menu.clear()
        for name in (*RATIOS, *self.custom):
            menu.addAction(name, lambda checked=False, key=name: self.activate(key))
        menu.addSeparator()
        for item in self.folds.values():
            menu.addAction(item.text(), item.click)
        menu.addAction("管理工作区布局", self.manage_layouts)

    def manual_sections(self):
        self.auto_expand = False

    def adapt_height(self):
        self.columns.widget(0).set_compact(self.height() < 625 or self.columns.sizes()[0] < 310)
        if self.height() < 680 and not self.short:
            self.short = True
            self.w.sections[1].setChecked(False)
            self.w.sections[2].setChecked(False)
        elif self.height() >= 680:
            self.short = False
        if self.auto_expand:
            self.w.sections[1].setChecked(False)
            self.w.sections[2].setChecked(False)

    def showEvent(self, event):
        super().showEvent(event)
        if not self.ready:
            self.ready = True
            if self.cached:
                self.restore(self.cached)
            else:
                self.apply_sizes()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.ready:
            self.apply_sizes()

    def apply_sizes(self):
        # Compact windows show one side at a time without overwriting saved ratios.
        for i in self.folds:
            visible = self.weights[i] > 0 and not (self.width() < 1120 and i == 2 and self.weights[0])
            self.columns.widget(i).setVisible(visible)
            self.folds[i].setChecked(visible)
        if not self.weights[0]:
            self.w.e3.cancel()
            self.w.e4.cancel()
        self.zoom.setText("还原" if self.before_zoom else "最大化")
        width = max(1, self.width() - 6*(sum(bool(v) for v in self.weights)-1))
        self.columns.setSizes([round(width*v/100) for v in self.weights])
        self.adapt_height()
        self.adapt_columns()

    def adapt_columns(self):
        sizes = self.columns.sizes()
        self.columns.widget(0).set_wide(sizes[0] >= 514)
        compact = sizes[1] < 955
        self.w.channel_menu.setProperty("compact", compact)
        self.w.charts.update_titles()
        self.w.plot_config.setText("布局" if compact else "波形布局")
        self.w.plot_config.setAccessibleName("波形布局")
        self.w.full_plot.setVisible(sizes[1] >= 675)
        for item in (self.w.pause_draw, self.w.fit, self.w.charts.mode_button):
            item.setVisible(sizes[1] >= 565)
        self.w.charts.more.setVisible(sizes[1] >= 565)

        if compact != self.compact:
            self.compact = compact
            self.w.fit.setText("缩放" if compact else "自动缩放")
            self.w.pause_draw.setText("继续刷新" if self.w.pause_draw.isChecked() else "暂停刷新")
            self.w.trend_window.setFixedWidth(92 if compact else 108)
            for item in (self.w.fit, self.w.charts.mode_button, self.w.pause_draw, self.w.plot_config,
                         self.w.record_button, self.w.trend_window, self.w.channel_menu):
                item.setIconSize(QSize(0, 0) if compact else QSize(16, 16))

    def dragged(self, *_):
        sizes = self.columns.sizes()
        self.weights = [100*s/max(1, sum(sizes)) for s in sizes]
        self.adapt_columns()
        if self.layouts.currentText() not in self.custom:
            self.layouts.setCurrentIndex(-1)

    def home(self, side):
        self.before_zoom = None
        self.weights[side] = [18, 62, 20][side]
        self.weights[1] = max(1, 100-self.weights[0]-self.weights[2])
        self.apply_sizes()

    def fold(self, side):
        if self.before_zoom:
            self.maximize()
            if self.weights[side]:
                return
        if self.width() < 1120 and self.columns.widget(side).isHidden():
            self.weights[side] = self.previous[side]
            self.weights[2-side] = 0
        elif self.weights[side]:
            self.previous[side] = self.weights[side]
            self.weights[side] = 0
        else:
            self.weights[side] = self.previous[side]
        self.weights[1] = max(1, 100-self.weights[0]-self.weights[2])
        self.apply_sizes()

    def maximize(self):
        if self.before_zoom:
            self.weights, self.before_zoom = self.before_zoom, None
        else:
            self.before_zoom = list(self.weights)
            self.weights = [0, 100, 0]
        self.apply_sizes()

    def activate(self, name):
        self.w.e3.cancel()
        self.w.e4.cancel()
        name = "参数优先" if name == "调参优先" and name not in self.custom else name
        self.layouts.setCurrentText(name)
        self.before_zoom = None
        if name in RATIOS:
            self.previous = [value or old for value, old in zip(self.weights, self.previous)]
            self.weights = list(RATIOS[name])
            self.apply_sizes()
        elif name in self.custom:
            self.restore(self.custom[name])

    def reset_standard(self):
        self.activate("标准布局")
        c = self.charts
        for key, action in c.channels.items():
            action.setChecked(key in ("ia_a", "ib_a", "ic_a"))
        c.choose((0,))
        self.w.show_mode.setChecked(True)
        c.stats_action.setChecked(True)
        c.scope_range.setCurrentIndex(0)
        c.select_stat("ia_a")
        c.update_stats()
        self.persist()

    def snapshot(self):
        c, t = self.charts, self.tuning
        return dict(height=self.height(), widths=list(self.weights), previous=list(self.previous), zoom=self.before_zoom,
                    indices=list(c.indices), heights=c.heights(), colors=dict(c.colors), solo=c.solo,
                    styles=c.styles.copy(), targets=c.targets.copy(),
                    visible=[key for key, a in c.channels.items() if a.isChecked()],
                    seconds=self.w.trend_window.currentData(), absolute=c.absolute,
                    stats=c.stats_action.isChecked(), more=c.more.isChecked(), stat=c.selection.currentData(),
                    keys=list(t.keys), favorites=sorted(t.favorites), manual=t.order_manual,
                    group=t.filter.currentIndex(), group_name=t.filter.currentText(), sections=[x.isChecked() for x in self.w.sections],
                    pins=list(self.w.monitor.keys), name=self.layouts.currentText())

    def restore(self, data):
        self.w.e3.cancel()
        self.w.e4.cancel()
        self.auto_expand = False
        self.weights, self.previous = list(data["widths"]), list(data["previous"])
        self.before_zoom = list(data["zoom"]) if data.get("zoom") else None
        self.apply_sizes()
        c, t = self.charts, self.tuning
        for key, color in data["colors"].items():
            if key in c.colors and color != c.colors[key]:
                c.set_color(key, color)
        for key, action in c.channels.items():
            action.setChecked(key in data["visible"])
        c.targets = data.get("targets", {}).copy()
        for key, style in data.get("styles", {}).items():
            c.configure(key, *style)
        c.set_preset(data["indices"])
        c.resize_plots(data["heights"])
        c.timebase.setChecked(data["absolute"])
        self.w.trend_window.setCurrentIndex(self.w.trend_window.findData(data["seconds"]))
        c.stats_action.setChecked(data["stats"])
        c.more.setChecked(data["more"])
        c.select_stat(data["stat"])
        if data.get("solo") in c.indices:
            c.maximize(data["solo"])
        t.keys = [k for k in data["keys"] if k in NAMES]
        t.favorites = set(data["favorites"]) & NAMES.keys()
        t.order_manual = data["manual"]
        if "group_name" in data:
            name = data["group_name"]
            t.filter.setCurrentIndex(LEGACY_GROUPS.get(name, max(0, t.filter.findText(name))))
        else:
            t.filter.setCurrentIndex((0, 0, 2, 7, 3, 8)[data["group"]])
        t.query.clear()
        t.by_mode()
        for i, (button_widget, checked) in enumerate(zip(self.w.sections, data["sections"])):
            button_widget.setChecked(checked and not (self.short and i in (1, 2)
                                                      and data.get("height", 0) > self.height()+100))
        self.restore_pins(data)
        name = data["name"]
        self.layouts.setCurrentText("参数优先" if name == "调参优先" and name not in self.custom else name)

    def restore_pins(self, data):
        pins = data.get("pins", [])
        if 4 <= len(pins) <= 8 and set(pins) <= FIELDS.keys():
            self.w.watch.apply(pins)

    def manage_layouts(self):
        self.editor.setVisible(self.editor.isHidden())
        self.name.setText(self.layouts.currentText() if self.layouts.currentText() in self.custom else "")

    def save_as(self):
        name = self.name.text().strip()
        if not name or name in self.custom or name in RATIOS:
            self.w.report("请输入未使用的工作区名称。")
            return
        self.layouts.addItem(name)
        self.layouts.setCurrentText(name)
        self.custom[name] = self.snapshot()
        self.persist()

    def replace(self):
        name = self.layouts.currentText()
        if name in self.custom:
            self.custom[name] = self.snapshot()
            self.persist()
        else:
            self.w.report("请先选择自定义布局或另存。")

    def rename(self):
        old, new = self.layouts.currentText(), self.name.text().strip()
        if old in self.custom and new and new not in self.custom and new not in RATIOS:
            self.custom[new] = self.custom.pop(old)
            self.custom[new]["name"] = new
            self.layouts.setItemText(self.layouts.currentIndex(), new)
            self.persist()
        else:
            self.w.report("请选中自定义布局，输入未使用的新名称。")

    def remove(self):
        old = self.layouts.currentText()
        if old in self.custom:
            self.custom.pop(old)
            self.layouts.removeItem(self.layouts.currentIndex())
            self.activate("标准布局")
            self.persist()

    def persist(self):
        self.w.settings.setValue("workspaces", json.dumps(self.custom, ensure_ascii=False))
        self.w.settings.setValue("lastWorkspace", json.dumps(self.snapshot(), ensure_ascii=False))
        self.editor.hide()

    def build_plot_menu(self):
        from .charts import PLOT_PANELS
        menu, c = self.plot_menu, self.charts
        menu.clear()
        menu.addAction("最大化波形 / 还原", self.maximize)
        for item in (self.w.pause_draw, self.w.fit, self.w.charts.mode_button):
            if item.isHidden():
                menu.addAction(item.text(), item.click)
        menu.addAction(c.stats_action)
        for pos, i in enumerate(c.indices):
            sub = menu.addMenu(f"图 {pos+1} · {PLOT_PANELS[i][0]}")
            sub.addAction("最大化 / 还原", lambda checked=False, n=i: c.maximize(n))
            if pos:
                sub.addAction("上移", lambda checked=False, n=pos: self.reorder(n))
            if len(c.indices) > 1:
                sub.addAction("移除子图", lambda checked=False, n=i: c.set_preset(tuple(x for x in c.indices if x != n)))
            for title, key, *_ in c.series[i]:
                colors = sub.addMenu(title + " · 颜色")
                for name, value in (("蓝", "#2264ad"), ("青", "#007B74"), ("橙", "#D87C18"),
                                    ("紫", "#754591"), ("红", "#c72b3b")):
                    colors.addAction(name, lambda checked=False, k=key, v=value: c.set_color(k, v))
        menu.addAction("均分高度", lambda: c.resize_plots([]))

    def reorder(self, pos):
        order = list(self.charts.indices)
        order[pos], order[pos-1] = order[pos-1], order[pos]
        self.charts.set_preset(order)

    def refresh(self, relay_request):
        w = self.w
        self.drive.refresh(relay_request)
        for proxy, source in w.shortcuts:
            proxy.setEnabled(source.isEnabled() and not source.isHidden())
            proxy.setToolTip(source.toolTip())
        if self.tuning.isVisible():
            self.tuning.refresh()
