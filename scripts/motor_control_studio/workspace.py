"""Persist view preferences only. No operation, permission or setpoint is serialized."""

import json
from time import monotonic

from PySide6.QtCore import Qt, QSize
from PySide6.QtWidgets import (QComboBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QMenu, QSizePolicy, QSplitter,
                                QSplitterHandle, QToolButton, QVBoxLayout, QWidget)
from scripts.motor_control_client import Action
from .panels import button
from .monitor import FIELDS
from .tuning import NAMES, Tuning

RATIOS = {"标准布局": (18, 62, 20), "波形优先": (15, 85, 0), "控制优先": (28, 52, 20),
          "调参优先": (15, 55, 30), "全屏观测": (0, 100, 0)}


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
        self.tuning.setMinimumWidth(372)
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
        self.band.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        bar = QHBoxLayout(self.band)
        bar.setContentsMargins(0, 1, 0, 0)
        bar.setSpacing(8)
        self.quick = {}
        self.dividers = []
        for op, text in ((Action.CLEAR, "清除故障"), (Action.RELAY, "请求继电器吸合"),
                         (Action.ENABLE, "请求驱动使能"), (Action.ALIGN_START, "开始对齐")):
            if self.quick:
                divider = QFrame(objectName="divider")
                divider.setFixedSize(1, 21)
                bar.addWidget(divider)
                self.dividers.append(divider)
            block = QHBoxLayout()
            block.setSpacing(8)
            btn = button(text, lambda _, action=op: self.quick_action(action))
            result = QLabel("", objectName="metricName")
            result.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
            result.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.quick[op] = (btn, result)
            block.addWidget(btn)
            block.addWidget(result)
            bar.addLayout(block)
            bar.addSpacing(3)
        bar.addStretch()
        self.layouts = QComboBox()
        self.layouts.setMinimumWidth(127)
        self.layouts.setMaximumWidth(185)
        self.layouts.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        self.layouts.addItems([*RATIOS, *self.custom])
        self.layouts.setPlaceholderText("自定义")
        self.layouts.textActivated.connect(self.activate)
        bar.addWidget(self.layouts)
        self.manage = button("管理", self.manage_layouts)
        self.manage.setToolTip("保存、更新或恢复标准工作区")
        bar.addWidget(self.manage)
        self.folds = {}
        for side, name in ((0, "控制"), (2, "调参")):
            item = button(name, lambda checked=False, i=side: self.fold(i))
            item.setCheckable(True)
            bar.addWidget(item)
            self.folds[side] = item
        self.zoom = w.full_plot
        w.header_tools.addWidget(self.band, 1)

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

    def quick_action(self, action):
        if self.w.e3.enabled:
            self.w.e3.shortcut(action)
        else:
            self.w.actions[action].click()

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
            self.w.sections[1].setChecked(self.height() >= 750)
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
        for i in self.folds:
            self.columns.widget(i).setVisible(self.weights[i] > 0)
            self.folds[i].setChecked(self.weights[i] > 0)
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
        compact = sizes[1] < 850
        if compact != self.compact:
            self.compact = compact
            self.w.fit.setText("缩放" if compact else "自动缩放")
            self.w.pause_draw.setText("绘图已暂停" if self.w.pause_draw.isChecked() else "暂停绘图")
            self.w.trend_window.setFixedWidth(92 if compact else 108)
            for item in (self.w.fit, self.w.charts.mode_button, self.w.pause_draw, self.w.plot_config,
                         self.w.record_button, self.w.trend_window, self.w.channel_menu):
                item.setIconSize(QSize(0, 0) if compact else QSize(16, 16))
            self.w.full_plot.setVisible(not compact)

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
        if self.weights[side]:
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
            t.filter.setCurrentText(data["group_name"])
        else:
            t.filter.setCurrentIndex((0, 0, 2, 7, 3, 8)[data["group"]])
        t.query.clear()
        t.by_mode()
        for i, (button_widget, checked) in enumerate(zip(self.w.sections, data["sections"])):
            button_widget.setChecked(checked and not (self.short and i in (1, 2)
                                                      and data.get("height", 0) > self.height()+100))
        self.restore_pins(data)
        self.layouts.setCurrentIndex(self.layouts.findText(data["name"]))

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
        state = w.fresh_status()
        for op, (btn, result) in self.quick.items():
            source = w.actions[op]
            btn.setEnabled(source.isEnabled() and not source.isHidden())
            if op in (Action.ENABLE, Action.RELAY):
                btn.setText(source.text() if w.identity.get("t11_preview") else
                            "请求驱动使能" if op == Action.ENABLE else "请求继电器吸合")
            if not w.identity:
                reason = ""
            elif w.identity.get("read_only"):
                reason = "只读"
            elif not state:
                reason = "等待状态"
            elif op in w.results and monotonic()-w.results[op][0] < 5:
                reason = w.results[op][1].split("，")[0]
            elif op == Action.CLEAR and state.get("clear_confirmed"):
                reason = "已确认"
            elif source.isEnabled() and not source.isHidden():
                reason = "可请求"
            elif not w.identity.get("mbdl4_control") and not w.identity.get("t11_preview"):
                reason = "当前配置受限"
            elif op == Action.ALIGN_START and state.get("selected_mode") != 4:
                reason = "未选对齐模式"
            elif (state.get("drive_status") or 0) & {Action.RELAY: 1, Action.ENABLE: 2}.get(op, 0):
                reason = "逻辑已开启"
            elif not state.get("armed"):
                reason = "无运行许可"
            else:
                reason = "等待逻辑读回"
            tooltip = source.toolTip() or reason
            if op in (Action.RELAY, Action.ENABLE) and w.identity:
                mask = 1 if op == Action.RELAY else 2
                bits = state.get("drive_status")
                logic = "逻辑未知" if bits is None else "逻辑开" if bits & mask else "逻辑关"
                if op == Action.RELAY:
                    request = {"是*": "已请求*", "否*": "未请求*"}.get(relay_request, "请求未知")
                    if w.e4.active:
                        request = {"是": "已请求", "否": "未请求"}.get(relay_request, "请求未知")
                    logic = f"{request} · {logic}"
                    tooltip = w.indicators[1][0].toolTip() + "\n" + tooltip
                tooltip = f"{logic} · 物理状态未测\n{tooltip}"
                if not w.e4.active and reason not in ("逻辑已开启", "等待逻辑读回", "等待状态"):
                    logic += " · " + reason
                reason = logic
            result.setVisible(bool(reason))
            result.setText(reason)
            result.setToolTip(tooltip)
        for proxy, source in w.shortcuts:
            proxy.setEnabled(source.isEnabled() and not source.isHidden())
            proxy.setToolTip(source.toolTip())
        if self.tuning.isVisible():
            self.tuning.refresh()
