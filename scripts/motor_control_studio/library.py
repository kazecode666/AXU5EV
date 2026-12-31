"""Category choices and fixed recording destinations for the live and history pages."""

from copy import deepcopy
from datetime import datetime
import json
from pathlib import Path
from uuid import uuid4

from PySide6.QtCore import QStandardPaths, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QComboBox, QFileDialog, QFormLayout, QHBoxLayout, QInputDialog,
                               QLineEdit, QMenu, QPushButton, QWidget)

from .parameters import APP22, ALIGNMENT_FIRMWARE, E4_BUILD
from .archive import (CATEGORIES, DEFAULT_ROOT, META, Jobs, TrendWriter, bundle_sources, discover,
                      reserve, safe, unused_file, write_bundle, write_manifest)


def recover_trace(root, identity, info, category, name, now):
    """Find one unfinished capture from this controller, or reserve a new folder."""
    matches = []
    for path, data in discover(root)[0].items():
        if (data.get("source") == "Trace" and data.get("capture_id") == info["capture_id"]
                and data.get("state") not in ("已保存", "未触发")
                and all(data.get("device", {}).get(k) == identity[k]
                        for k in ("boot", "net_boot", "firmware_commit", "params"))
                and data.get("trigger_tick") in (None, info.get("trigger_tick"))
                and not Path(path).exists()):
            matches.append((Path(path), data))
    if len(matches) == 1:
        return matches[0]
    # Do not attach the present mode or setpoints to a historical recording.
    return reserve(root, category, name, "Trace", dict(time=now, snapshot=None, events=[],
                   device=identity, capture_id=info["capture_id"], trigger_tick=info.get("trigger_tick")))


class Library(QWidget):
    def __init__(self, experiments):
        super().__init__()
        self.e = experiments
        self.w = w = experiments.w
        self.jobs = Jobs(self, w.report)
        self.root = Path(w.settings.value("experimentRoot", DEFAULT_ROOT))
        self.categories = json.loads(w.settings.value("categories", json.dumps(CATEGORIES)))
        self.category = QComboBox()
        self.category.setMinimumContentsLength(6)
        self.category.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.category.addItems(self.categories)
        self.category.setCurrentText(w.settings.value("lastCategory", self.categories[0]))
        self.category.currentTextChanged.connect(lambda s: w.settings.setValue("lastCategory", s))
        self.name = QLineEdit(placeholderText="实验名 · 默认用时间")
        self.name.setMaxLength(50)
        self.busy = False
        self.pending_trace = None
        self.bundle_button = QPushButton("导出本次实验")
        self.bundle_button.setToolTip("导出同一轮全部已保存文件。无本轮标识时按勾选项导出。")
        self.bundle_button.clicked.connect(self.export_round)
        self.category.setToolTip(str(self.root))
        manage = QPushButton("管理")
        menu = QMenu(manage)
        menu.addAction("新增分类", lambda: self.edit(False))
        menu.addAction("重命名当前分类", lambda: self.edit(True))
        menu.addAction("设置实验根目录…", self.choose_root)
        menu.addAction("导入目录 / 重建索引…", self.import_folder)
        menu.addAction("打开所在目录", self.reveal)
        menu.addAction("打包勾选的文件…", self.bundle_selected)
        manage.setMenu(menu)
        form = QFormLayout(self)
        form.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        row.addWidget(self.category, 1)
        row.addWidget(manage)
        form.addRow("分类", row)
        form.addRow("新实验", self.name)
        self.scan(self.root)

    def scan(self, root):
        def done(result):
            (records, errors), sessions = result
            for folder in sessions:
                self.e.add_session(folder)
            for key, data in sorted(records.items(), key=lambda x: x[1]["time"]):
                if key not in self.e.index:
                    self.e.index[key] = data
                    self.e.insert(key)
            self.e.filter(self.e.query.text())
            if records and not self.e.query.text() and self.e.list.currentRow() < 0:
                self.e.list.setCurrentRow(next((i for i in range(self.e.list.count())
                                               if not self.e.list.item(i).isHidden()), -1))
            if errors:
                self.w.report(f"{len(errors)} 份实验清单读取失败 · {errors[0]}")
        def scan_files():
            base = Path(root)
            folders = sorted({p.parent for pattern in ("session.ndjson", "*/session.ndjson", "E3/*/session.ndjson")
                              for p in base.glob(pattern) if p.resolve().is_relative_to(base.resolve())})
            return discover(base), folders
        self.jobs.submit(scan_files, done)

    def choose_root(self):
        folder = QFileDialog.getExistingDirectory(self, "选择实验根目录", str(self.root))
        if folder:
            self.root = Path(folder)
            self.w.settings.setValue("experimentRoot", folder)
            for box in self.w.loop_boxes.values():
                if box.key:
                    box.update_key()
            self.category.setToolTip(folder)
            self.scan(self.root)
            self.w.report(f"新实验目录 · {folder}")

    def import_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "选择实验、分类或根目录", str(self.root))
        if folder:
            self.scan(Path(folder))

    def reveal(self):
        key = self.e.selected()
        path = Path(key) if key else self.root
        if key in self.e.index:
            path = path.parent
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def round_entries(self, entry):
        group = entry.get("round_id")
        device = entry.get("device", {})
        fields = ("boot", "net_boot", "firmware_commit")
        if not group or not all(device.get(k) for k in fields):
            return {}
        entries = dict(self.e.index)
        for cap in (self.e.pc, self.e.trace):
            if cap and hasattr(cap, "record"):
                entries[str(cap.path.absolute())] = cap.record
        return {key: data for key, data in entries.items() if data.get("round_id") == group
                and all(data.get("device", {}).get(k) == device[k] for k in fields)}

    def select_round(self):
        entries = self.round_entries(self.e.index.get(self.e.selected(), {}))
        if not entries:
            self.w.report("记录无本轮标识，请按启动身份与 PL 时间核对后手动勾选。")
            return
        self.e.query.clear()
        report = ["本轮文件 · 已勾选落盘项"]
        for i in range(self.e.list.count()):
            item = self.e.list.item(i)
            data = entries.get(item.data(self.e.path_role), {})
            saved = data.get("state") == "已保存" and data.get("file")
            item.setCheckState(Qt.CheckState.Checked if saved else Qt.CheckState.Unchecked)
        for key, data in sorted(entries.items(), key=lambda pair: pair[1]["time"]):
            label = self.e.action_title(data)
            state = data["state"]
            report.append(f"{label} · {state}")
            evidence = data.get("e42") or {}
            if evidence.get("first_fault"):
                disposition = "随清单保存" if evidence.get("fault_sample") and state == "已保存" else "未落盘或未读取"
                report.append(f"首次故障详情 · {disposition}")
        self.e.overview.setPlainText("\n".join(report))
        self.e.notes.setCurrentIndex(0)

    def export_round(self):
        entry = self.e.index.get(self.e.selected(), {})
        items = self.round_entries(entry)
        if not items:
            return self.bundle_selected()
        self.select_round()
        items = {key: d for key, d in items.items() if d.get("state") != "未触发"}
        if not items:
            self.w.report("单次捕获未触发，没有可导出的波形。")
            return
        missing = []
        for entry in items.values():
            if entry.get("state") == "已保存" and entry.get("file"):
                continue
            state = entry.get("state", "未知")
            if state == "待下载":
                state = "已触发，波形尚未取回"
            missing.append(self.e.action_title(entry) + " · " + state)
        reports = [d.get("e42") or {} for d in items.values()]
        saved_faults = {packet["sample"]["sample_id"] for report in reports
                        if (packet := report.get("fault_sample")) and "sample_id" in packet.get("sample", {})}
        for report in reports:
            fault = report.get("first_fault")
            if fault and fault.get("first_sample") not in saved_faults:
                missing.append("首次故障详情未保存")
                break
        if missing:
            self.w.report("本轮不完整 · " + "，".join(missing) + "。请核对记录，可取回时重试保存。")
            return
        self.bundle_selected(items)

    def bundle_selected(self, entries=None):
        from .panels import FILE_IO

        selected = []
        for row in range(self.e.list.count()):
            item = self.e.list.item(row)
            if entries and item.data(self.e.path_role) not in entries:
                continue
            if not entries and (item.isHidden() or item.checkState() != Qt.CheckState.Checked):
                continue
            key = item.data(self.e.path_role)
            entry = self.e.index.get(key, {})
            if entry.get("state") != "已保存" or entry.get("raw") != Path(key).name or not entry.get("file"):
                self.w.report(f"请仅勾选已保存且有实验清单的记录 · {entry.get('name', key)}")
                return
            selected.append((Path(key), entry["source"], tuple(entry["file"])))
        if not selected:
            self.w.report("请先在列表中勾选需要打包的记录，可同时选择全程记录和单次捕获。")
            return
        home = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
        default = Path(home) / datetime.now().strftime("实验记录_%Y%m%d_%H%M%S.zip")
        name, _ = QFileDialog.getSaveFileName(self.e, "打包所选记录", str(default), "ZIP 压缩包 (*.zip)",
                                             options=QFileDialog.Option.DontConfirmOverwrite)
        if not name:
            return
        target = Path(name if name.lower().endswith(".zip") else name + ".zip")
        self.bundle_button.setEnabled(False)
        self.bundle_button.setText(f"正在打包 {len(selected)} 份记录…")

        def finish(message):
            self.bundle_button.setText("导出本次实验")
            self.bundle_button.setEnabled(True)
            self.w.report(message)

        def ready(sources):
            # Compression must not delay the live trend writer.
            self.jobs.submit(lambda: write_bundle(target, sources),
                             lambda _: finish(f"已打包 {len(selected)} 份记录 · {target.name}"), finish, FILE_IO)

        # Queue behind any outstanding manifest or independent snapshot saves.
        self.jobs.submit(lambda: bundle_sources(selected), ready, finish)

    def edit(self, rename):
        text, ok = QInputDialog.getText(self, "重命名分类" if rename else "新增分类", "新记录使用此名称，已有目录保持原位",
                                        text=self.category.currentText() if rename else "")
        if not ok:
            return
        try:
            text = safe(text)
        except ValueError as error:
            self.w.report(str(error))
            return
        if text in self.categories:
            self.w.report("已有同名分类")
            return
        if rename:
            n = self.category.currentIndex()
            previous = self.categories[n]
            self.categories[n] = text
            self.category.setItemText(n, text)
            for i in range(self.e.list.count()):
                item = self.e.list.item(i)
                key = item.data(self.e.path_role)
                if key not in self.e.index:
                    continue
                entry = self.e.index[key]
                if entry.get("category") == previous:
                    entry["category"] = text
                    self.e.title(item, entry)
                    self.save(key, entry)
        else:
            self.categories.append(text)
            self.category.addItem(text)
        self.category.setCurrentText(text)
        self.w.settings.setValue("categories", json.dumps(self.categories, ensure_ascii=False))

    def save(self, path, data, cap=None, *, complete=None):
        if data.get("raw"):
            record = deepcopy(data)

            def failed(message):
                if complete:
                    data["state"] = "清单保存失败"
                    data.pop("file", None)
                    complete(False)
                self.w.recording_failed(cap, message)

            self.jobs.submit(lambda: write_manifest(Path(path).parent, record),
                             (lambda _: complete(True)) if complete else None, failed)

    def fail(self, message):
        self.busy = False
        self.w.trend_status.setText("记录失败 · 请检查实验目录")
        self.w.report(message)
        self.w.refresh_controls()

    def fast_window(self):
        w = self.w
        state = w.fresh_status().get("e4", {})
        if (w.identity.get("firmware_commit") in (APP22, ALIGNMENT_FIRMWARE) and not state.get("wait")
                and state.get("state") in (5, 6, 7, 8, 9) and state.get("flags", 0) & 64):
            return state["state"]
        return None

    def verified_trace(self, info):
        """Only on explicit start/download. A cached index must not unlock the controller."""
        key = self.e.saved_capture(info)
        if not key:
            return None
        path, data = Path(key), self.e.index[key]
        try:
            stat = path.stat()
            manifest = json.loads((path.parent / META).read_text(encoding="utf8"))
            if (not path.is_symlink() and path.is_file() and manifest.get("raw") == path.name
                    and manifest.get("file") == data["file"] == [stat.st_size, stat.st_mtime_ns]
                    and all(manifest.get(k) == data.get(k)
                            for k in ("state", "device", "capture_id", "trigger_tick"))):
                return path
        except (OSError, ValueError, AttributeError):
            pass
        data["state"] = "原始数据或清单已变化 · 待重新下载"
        data.pop("file", None)
        return None

    def begin(self, source, *, require_fast=False):
        w = self.w
        trace = source == "Trace"
        fast = self.fast_window() if trace else None
        if require_fast and not fast:
            w.report("驱动使能后等待手动启动，或在运行中等待下一次给定采用。")
            return
        if self.busy or not w.identity or w.disconnecting or (not trace and w.trend_file):
            return
        if trace and (not w.records.start.isEnabled() or self.pending_trace):
            return
        if trace and self.e.awaiting_download():
            w.report("请先保存上次捕获，再开始下一次。")
            return
        from .experiments import Capture
        worker, cap, root = w.worker, Capture(w), self.root
        n = self.category.currentIndex()
        category = f"{n+1:02}_{self.categories[n]}"
        name = self.name.text().strip() or datetime.now().strftime("%Y-%m-%d %H时%M分%S秒")
        pc = self.e.pc if trace else None
        parent = getattr(pc, "record", {})
        round_id = parent.get("round_id") or uuid4().hex
        if parent.get("round_id"):
            category, name = pc.path.parent.parent.name, parent["name"]
        self.busy = True
        w.trend_status.setText("正在创建实验…")
        flat = w.is_an706() and w.trend_flat_adc.isChecked()

        identity = dict(w.identity)
        mask = w.trace_trigger.currentData() if fast else 15

        def prepare():
            record = dict(time=cap.time, snapshot=cap.params, events=[], sampling="", device=identity)
            if trace:
                record["channel_mask"] = mask
            if identity.get("build_id") == E4_BUILD:
                from .e42_recording import studio_revision
                record.update(studio_revision=studio_revision(), round_id=round_id)
            path, data = reserve(root, category, name, source, record)
            return path, data, None if trace else TrendWriter(path, flat, e4=identity.get("build_id") == E4_BUILD)

        def ready(result):
            self.busy = False
            cap.path, cap.record, writer = result
            if (w.worker is not worker or not w.identity or w.disconnecting or w.closing or
                    (trace and (not w.records.start.isEnabled() or fast != self.fast_window())) or (not trace and w.trend_file)):
                if writer:
                    self.jobs.submit(writer.close)
                self.checkpoint(cap, "未开始 · 设备状态已变化")
                self.fail("设备状态已变化，未开始记录")
                return
            cap.mark_start(w)
            cap.record.update(time=cap.time, snapshot=cap.params)
            cap.record["category"] = category.split("_", 1)[1]
            if trace:
                self.pending_trace = cap
                self.e.auto_attempt = None
                w.trace_state.setText("等待高速采样回执")
                info = w.records.info
                saved = ()
                if identity.get("e4_schema") in (8, 9, 10) and info.get("count"):
                    if not self.verified_trace(info):
                        self.pending_trace = None
                        self.checkpoint(cap, "未开始 · 上一窗未保存")
                        self.fail("上一窗的原始文件或清单缺失或已变化，请重新下载")
                        return
                    saved = (info["capture_id"],)
                w.send("request", "trace-start", mask, *saved)
            else:
                w.begin_trend(cap.path, writer, cap)
                self.checkpoint(cap, "记录中")

        self.jobs.submit(prepare, ready, self.fail)

    def checkpoint(self, cap, state):
        if cap and hasattr(cap, "record"):
            if cap.evidence:
                cap.record["e42"] = cap.evidence.report
            if cap.record.get("channel_mask") in (31, 47) or (cap.record.get("capture") or {}).get("channel_mask") in (31, 47):
                label = "已就绪" if state == "高速记录中" else state
                sampling = f"高速采样 · 10 kHz · {label}"
            else:
                sampling = f"{state} · {cap.elapsed():.2f} s"
            cap.record.update(state=state, events=cap.events, snapshot=cap.params,
                              sampling=sampling, capture_id=cap.capture_id)
            self.save(cap.path, cap.record, cap)

    def download(self):
        cap = self.e.trace
        r = self.w.records
        recover = self.w.identity.get("e4_schema") in (8, 9, 10) and r.info.get("count")
        if recover and (prior := self.verified_trace(r.info)):
            self.w.report(f"已下载 · {prior}")
            return
        if cap and hasattr(cap, "record") and cap.capture_id == r.info.get("capture_id"):
            if cap.record["state"] == "已保存" and cap.path.is_file():
                self.w.report(f"已下载 · {cap.path}")
                return
            if cap.path.exists() or cap.path.with_name(cap.path.name + ".partial").exists():
                # A replacement shares the experiment manifest. Retire only the stale index key.
                key = str(cap.path.absolute())
                if self.e.index.get(key) is cap.record:
                    self.e.index.pop(key)
                    self.e.remove_item(key)
                cap.path = unused_file(cap.path.parent, "trace", ".ndjson")
                cap.record["raw"] = cap.path.name
            r.begin_download(cap.path)
        elif recover:
            from .experiments import Capture, stamp
            if self.busy or r.downloading:
                return
            info, identity, root = dict(r.info), dict(self.w.identity), self.root
            worker, now = self.w.worker, stamp()
            n = self.category.currentIndex()
            category = f"{n+1:02}_{self.categories[n]}"
            name = self.name.text().strip() or f"恢复采样_{info['capture_id']}"
            self.busy = True

            def ready(result):
                self.busy = False
                if (worker is not self.w.worker or not r.download.isEnabled()
                        or any(r.info.get(k) != info.get(k) for k in ("capture_id", "trigger_tick"))):
                    self.w.report("控制器或采样状态已变化，请重新读取记录状态")
                    return
                cap = self.e.trace = Capture(self.w)
                cap.path, cap.record = result
                cap.record["channel_mask"] = info["channel_mask"]
                cap.params, cap.time = cap.record.get("snapshot"), cap.record["time"]
                cap.events = cap.record["events"]
                cap.duration, cap.evidence, cap.capture_id = 0, None, info["capture_id"]
                self.download()

            self.jobs.submit(lambda: recover_trace(root, identity, info, category, name, now), ready, self.fail)
        else:
            r.choose_download()

    def finish_pc(self, recording, cap):
        def failed(message):
            cap.record.update(interrupted=True, incomplete=True)
            self.checkpoint(cap, "写入中止 · 保留已有数据")
            self.fail(f"记录不完整 · {message}")

        def done(stat):
            self.e.register(recording.path, cap, stat=stat, background=True)

        self.jobs.submit(recording.close, done, failed)
