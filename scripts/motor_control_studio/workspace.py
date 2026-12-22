"""Persist view preferences only. No operation, permission or setpoint is serialized."""

import json
from time import monotonic

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QMenu, QSplitter,
                                QSplitterHandle, QToolButton, QVBoxLayout, QWidget)
from scripts.motor_control_client import Action
from .panels import button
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
        self.tuning.setMinimumWidth(312)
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
        outer.setSpacing(5)
        self.band = QFrame(objectName="paper")
        bar = QHBoxLayout(self.band)
        bar.setContentsMargins(8, 4, 8, 4)
        self.quick = {}
        for op, text in ((Action.CLEAR, "清除故障"), (Action.RELAY, "请求继电器吸合"),
                         (Action.ENABLE, "请求驱动使能"), (Action.ALIGN_START, "开始对齐")):
            block = QVBoxLayout()
            block.setSpacing(1)
            btn = button(text, w.actions[op].click)
            result = QLabel("", objectName="metricName")
            result.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.quick[op] = (btn, result)
            block.addWidget(btn)
            block.addWidget(result)
            bar.addLayout(block)
        bar.addStretch()
        self.layouts = QComboBox()
        self.layouts.setMinimumWidth(115)
        self.layouts.setMaximumWidth(185)
        self.layouts.addItems([*RATIOS, *self.custom])
        self.layouts.setPlaceholderText("自定义")
        self.layouts.textActivated.connect(self.activate)
        bar.addWidget(self.layouts)
        self.manage = button("管理", self.manage_layouts)
        bar.addWidget(self.manage)
        self.folds = {}
        for side, name in ((0, "控制"), (2, "调参")):
            item = button(name, lambda checked=False, i=side: self.fold(i))
            item.setCheckable(True)
            bar.addWidget(item)
            self.folds[side] = item
        self.zoom = button("最大化波形", self.maximize)
        bar.addWidget(self.zoom)
        outer.addWidget(self.band)

        self.editor = QWidget()
        line = QHBoxLayout(self.editor)
        line.setContentsMargins(0, 0, 0, 0)
        self.name = QLineEdit(placeholderText="工作区名称")
        self.name.setMaxLength(42)
        line.addWidget(self.name)
        for title, fn in (("另存", self.save_as), ("更新", self.replace), ("重命名", self.rename),
                          ("删除此布局", self.remove), ("恢复标准", lambda: self.activate("标准布局"))):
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
        self.zoom.setText("还原分栏" if self.before_zoom else "最大化波形")
        width = max(1, self.width() - 6*(sum(bool(v) for v in self.weights)-1))
        self.columns.setSizes([round(width*v/100) for v in self.weights])
        self.columns.widget(0).set_wide(self.columns.sizes()[0] >= 465)

    def dragged(self, *_):
        sizes = self.columns.sizes()
        self.weights = [100*s/max(1, sum(sizes)) for s in sizes]
        self.columns.widget(0).set_wide(sizes[0] >= 465)
        if self.layouts.currentText() not in self.custom:
            self.layouts.setCurrentIndex(-1)

    def home(self, side):
        self.weights[side] = [18, 62, 20][side]
        self.weights[1] = max(1, 100-self.weights[0]-self.weights[2])
        self.apply_sizes()

    def fold(self, side):
        if self.before_zoom:
            self.maximize()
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
        self.layouts.setCurrentText(name)
        self.before_zoom = None
        if name in RATIOS:
            self.weights = list(RATIOS[name])
            self.apply_sizes()
        elif name in self.custom:
            self.restore(self.custom[name])

    def snapshot(self):
        c, t = self.charts, self.tuning
        return dict(widths=list(self.weights), previous=list(self.previous), zoom=self.before_zoom,
                    indices=list(c.indices), heights=c.heights(), colors=dict(c.colors), solo=c.solo,
                    visible=[key for key, a in c.channels.items() if a.isChecked()],
                    seconds=self.w.trend_window.currentData(), absolute=c.absolute,
                    stats=c.stats_action.isChecked(), more=c.more.isChecked(), stat=c.selection.currentData(),
                    keys=list(t.keys), favorites=sorted(t.favorites), manual=t.order_manual,
                    group=t.filter.currentIndex(), sections=[x.isChecked() for x in self.w.sections],
                    name=self.layouts.currentText())

    def restore(self, data):
        self.weights, self.previous = list(data["widths"]), list(data["previous"])
        self.before_zoom = list(data["zoom"]) if data.get("zoom") else None
        self.apply_sizes()
        c, t = self.charts, self.tuning
        for key, color in data["colors"].items():
            if key in c.colors and color != c.colors[key]:
                c.set_color(key, color)
        for key, action in c.channels.items():
            action.setChecked(key in data["visible"])
        c.set_preset(data["indices"])
        c.resize_plots(data["heights"])
        c.timebase.setChecked(data["absolute"])
        self.w.trend_window.setCurrentIndex(self.w.trend_window.findData(data["seconds"]))
        c.stats_action.setChecked(data["stats"])
        c.more.setChecked(data["more"])
        c.selection.setCurrentIndex(c.selection.findData(data["stat"]))
        if data.get("solo") in c.indices:
            c.maximize(data["solo"])
        t.keys = [k for k in data["keys"] if k in NAMES]
        t.favorites = set(data["favorites"]) & NAMES.keys()
        t.order_manual = data["manual"]
        t.filter.setCurrentIndex(data["group"])
        t.query.clear()
        t.by_mode()
        for button_widget, checked in zip(self.w.sections, data["sections"]):
            button_widget.setChecked(checked)
        self.layouts.setCurrentIndex(self.layouts.findText(data["name"]))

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

    def refresh(self):
        w = self.w
        state = w.fresh_status()
        for op, (btn, result) in self.quick.items():
            source = w.actions[op]
            btn.setEnabled(source.isEnabled() and not source.isHidden())
            if not w.identity:
                reason = "未连接"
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
            elif not state.get("armed"):
                reason = "无运行许可"
            else:
                reason = "等待逻辑读回"
            result.setText(reason)
            result.setToolTip(source.toolTip() or reason)
        for proxy, source in w.shortcuts:
            proxy.setEnabled(source.isEnabled() and not source.isHidden())
            proxy.setToolTip(source.toolTip())
        adc, qep = [x.text().split("        ")[-1].replace("›", "").strip() for x in w.conditions[:2]]
        w.prep_summary.setText(f"准备  ·  {adc}  |  编码器{qep}")
        if self.tuning.isVisible():
            self.tuning.refresh()
