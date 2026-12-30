"""Portable experiment directories. File jobs are serialized separately from device I/O."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import json
from pathlib import Path
import re
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZipFile

from PySide6.QtCore import QObject, QTimer

from .telemetry import TrendCsv

DEFAULT_ROOT = r"D:\Project\AXU5EV_Experiments"
CATEGORIES = ("编码器反馈", "电流采样", "驱动与 PWM", "初始位置辨识", "电流环实验", "速度环实验",
              "位置环实验", "控制算法对比", "其他实验", "接口与通信", "零偏校准", "性能分析")
STORE = ThreadPoolExecutor(max_workers=1, thread_name_prefix="StudioArchive")
META = "experiment.json"
RAW = re.compile(r"trend\.csv|trace(?:_\d+)?\.ndjson")


def safe(text):
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", text).strip(" .")[:64].rstrip(" .")
    if not name:
        raise ValueError("请输入有效名称")
    return name


def write_manifest(folder, record):
    path = folder / META
    pending = folder / f"{uuid4().hex}.tmp"
    with pending.open("x", encoding="utf8") as stream:
        json.dump(record, stream, ensure_ascii=False, indent=2, allow_nan=False)
    pending.replace(path)


def reserve(root, category, name, source, record):
    parent = Path(root) / safe(category)
    parent.mkdir(parents=True, exist_ok=True)
    seq = max((int(p.name.rsplit("_", 1)[1]) for p in parent.iterdir()
               if re.fullmatch(r"\d{8}_\d{6}_.+_\d{3,}", p.name)), default=0)
    prefix = datetime.now().strftime("%Y%m%d_%H%M%S_") + safe(name)
    while True:
        seq += 1
        folder = parent / f"{prefix}_{seq:03}"
        try:
            folder.mkdir()
            break
        except FileExistsError:
            continue
    record.update(schema=1, source=source, category=category, name=name, note="", analyses=[], exports=[],
                  raw="trace.ndjson" if source == "Trace" else "trend.csv", state="准备中")
    write_manifest(folder, record)
    return folder / record["raw"], record


def discover(root):
    """Accept a root, a category or a single copied folder. Never follow a raw path out of it."""
    base = Path(root)
    result, errors = {}, []
    for pattern in (META, "*/" + META, "*/*/" + META):
        for manifest in base.glob(pattern):
            try:
                data = json.loads(manifest.read_text(encoding="utf8"))
                if data.get("schema") != 1 or not RAW.fullmatch(data["raw"]):
                    continue
                path = manifest.parent / data["raw"]
                if not all(isinstance(data[k], str) for k in ("name", "time", "category", "source", "note")):
                    raise ValueError("无效实验信息")
                if not isinstance(data["events"], list) or not isinstance(data.get("analyses", []), list):
                    raise ValueError("无效时间线")
                if path.is_symlink() or not path.resolve().is_relative_to(base.resolve()):
                    continue
                if path.is_file():
                    stat = path.stat()
                    if data.get("file") and stat.st_size != data["file"][0]:
                        raise ValueError("原始数据长度已更改")
                    data["file"] = [stat.st_size, stat.st_mtime_ns]
                else:
                    data.pop("file", None)
                    if data.get("state") == "已保存":
                        data["state"] = "缺少原始数据"
                    data["sampling"] = data.get("state", "缺少原始数据")
                result[str(path.absolute())] = data
            except (AttributeError, KeyError, IndexError, TypeError, ValueError, OSError) as error:
                errors.append(f"{manifest} · {error}")
    return result, errors


def _original(path):
    return (not path.is_symlink() and not path.parent.is_symlink() and path.is_file()
            and path.resolve().parent == path.parent.resolve())


def _fault_files(folder, data):
    # FaultCapture embeds the packet before offering a separate JSON save.
    # The same sample number can recur. Only the complete packet proves ownership.
    packet = (data.get("e42") or {}).get("fault_sample")
    if not packet or not packet.get("sample") or not packet.get("latch"):
        return
    for file in sorted(folder.glob("fault_*.json")):
        if not re.fullmatch(r"fault_\d+_\d+_\d+\.json", file.name) or not _original(file):
            continue
        raw = file.read_bytes()
        try:
            if json.loads(raw) == packet:
                yield file.name, raw
        except ValueError:
            continue


def bundle_sources(selected):
    """Freeze the selected manifests and matching sidecars in archive write order."""
    sources = []
    for raw, source, identity in selected:
        folder = raw.parent
        manifest = folder / META
        if not RAW.fullmatch(raw.name) or not _original(manifest) or not _original(raw):
            raise ValueError(f"缺少实验清单或原始数据，无法打包 · {folder}")
        content = manifest.read_bytes()
        data = json.loads(content)
        expected = "PC 趋势" if raw.name == "trend.csv" else "Trace"
        if (data.get("schema") != 1 or data.get("state") != "已保存" or data.get("raw") != raw.name
                or data.get("source") != source or source != expected
                or (data.get("file") and data["file"][0] != identity[0])):
            raise ValueError(f"实验清单与所选记录不符，无法打包 · {folder}")
        sources.append((raw, identity, [(META, content), *_fault_files(folder, data)]))
    return sources


def write_bundle(target, sources):
    """Stream the original data. Numbering also isolates identically named imports."""
    if not sources:
        raise ValueError("请先勾选需要打包的记录")
    try:
        output = target.open("xb")
    except FileExistsError:
        raise ValueError(f"压缩包已存在，请另选文件名 · {target}") from None
    try:
        with output, ZipFile(output, "w", compression=ZIP_DEFLATED, compresslevel=1) as archive:
            for n, (raw, identity, documents) in enumerate(sources, 1):
                prefix = f"{n:03}_{safe(raw.parent.name)}/"
                for name, content in documents:
                    archive.writestr(prefix + name, content)
                before = raw.stat()
                if not _original(raw) or (before.st_size, before.st_mtime_ns) != identity:
                    raise ValueError(f"原始数据已变化，请重新核对 · {raw}")
                archive.write(raw, prefix + raw.name)
                after = raw.stat()
                if (after.st_size, after.st_mtime_ns) != identity:
                    raise ValueError(f"打包时原始数据已变化，请重新核对 · {raw}")
    except Exception:
        target.unlink(missing_ok=True)
        raise


def unused_file(folder, name, suffix):
    for n in range(1, 100000):
        path = folder / f"{name}_{n:03}{suffix}"
        if not path.exists() and not path.with_name(path.name + ".partial").exists():
            return path
    raise OSError("文件序号已用尽")


class Jobs(QObject):
    """Deliver results on the Qt thread without blocking it on a future."""

    def __init__(self, parent, report):
        super().__init__(parent)
        self.pending = []
        self.report = report
        self.poll = QTimer(self, interval=40)
        self.poll.timeout.connect(self.finish)

    def submit(self, work, done=None, failed=None, executor=STORE):
        self.pending.append((executor.submit(work), done, failed))
        # A burst of checkpoints must not postpone earlier completion callbacks.
        if not self.poll.isActive():
            self.poll.start()

    def finish(self):
        for job in tuple(self.pending):
            future, done, failed = job
            if future.done():
                self.pending.remove(job)
                try:
                    result = future.result()
                except Exception as error:
                    (failed or self.report)(f"文件操作失败 · {error}")
                else:
                    if done:
                        done(result)
        if not self.pending:
            self.poll.stop()


class TrendWriter:
    """The single archive thread preserves header, row, close and manifest order."""

    def __init__(self, path, flat, e4=False):
        self.path = path
        self.count = 0
        self.error = None
        self.writer = TrendCsv(path, flat, e4=e4)

    def append(self, sample):
        if self.error:
            raise self.error
        self.count += 1
        STORE.submit(self.write, sample)

    def write(self, sample):
        if self.error is None:
            try:
                self.writer.append(sample)
                self.writer.stream.flush()
            except OSError as error:
                self.error = error

    def close(self):
        self.writer.close()
        if self.error:
            raise self.error
        return self.path.stat()
