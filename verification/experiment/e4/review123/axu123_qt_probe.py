#!/usr/bin/env python3
"""PR123 · Motor Control Studio 波形布局 Qt 离屏复现（仅对可信源码运行）。

  python axu123_qt_probe.py <repo_root>
  python axu123_qt_probe.py <repo_root> --check

读取 scripts/motor_control_studio 下的 workspace.py 与 charts.py。AST 提取
Workspace 的菜单构建与上移方法，另取 Charts.channel_button 的统计动作创建片段。
只在内存中切换统计动作的创建方式，均使用待测仓库的 Workspace 方法。
old-owner / stable-owner 是手写对照。source 才是本次读取的正式源码片段。
默认允许旧基线复现失败，--check 要求正式片段和稳定所有权对照都通过。
若已改用另一种创建方式而提取失败，须调整探针，不能把替身成功当作正式版通过。

采用真实 QAction、QMenu、延迟删除和上移回调。子图、数据、颜色与刷新为替身，
直接调用 aboutToShow 所连的 build_plot_menu，不启动完整 Studio、连接设备或写仓库。
不同 Qt 绑定的生命期语义可能不同。用桌面入口相同解释器复测，另做真实菜单、
图例显隐、保存恢复、自定义布局和速度预设端到端回归。
"""
import argparse
import ast
import os
from pathlib import Path
import sys

os.environ["QT_QPA_PLATFORM"] = "offscreen"
try:
    import PySide6 as binding
    from PySide6.QtCore import QCoreApplication, QEvent, qVersion
    from PySide6.QtGui import QAction
    from PySide6.QtWidgets import QApplication, QMenu, QToolButton, QWidget
    from shiboken6 import isValid
    DEFERRED = QEvent.Type.DeferredDelete
except ModuleNotFoundError as exc:
    if exc.name != "PySide6":
        raise
    import PySide2 as binding
    from PySide2.QtCore import QCoreApplication, QEvent, qVersion
    from PySide2.QtWidgets import QAction, QApplication, QMenu, QToolButton, QWidget
    from shiboken2 import isValid
    DEFERRED = QEvent.DeferredDelete

TITLE = "当前视野统计"
PLOT_PANELS = [(str(i), "", ()) for i in range(19)]
ORDERS = ((3, 12, 1, 2), (3, 12, 2, 1), (3, 2, 12, 1))


def method(path, cls, name):
    root = ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))
    for item in root.body:
        if isinstance(item, ast.ClassDef) and item.name == cls:
            for fn in item.body:
                if isinstance(fn, ast.FunctionDef) and fn.name == name:
                    return fn
    raise ValueError(f"Missing {path.name} {cls}.{name}")


def source_parts(folder):
    ws = folder / "workspace.py"
    methods = {}
    for name in ("build_plot_menu", "reorder"):
        fn = method(ws, "Workspace", name)
        # Substitute the static PLOT_PANELS table, keeping the actual method body.
        fn.body = [s for s in fn.body if not (
            isinstance(s, ast.ImportFrom) and s.module == "charts" and
            [a.name for a in s.names] == ["PLOT_PANELS"])]
        exec(compile(ast.Module([fn], []), str(ws), "exec"), globals(), methods)

    charts = folder / "charts.py"
    body = method(charts, "Charts", "channel_button").body
    start = next((n for n, s in enumerate(body)
                  if isinstance(s, ast.Assign) and any(
                      isinstance(x, ast.Constant) and x.value == TITLE for x in ast.walk(s))), None)
    if start is None:
        raise ValueError("Unsupported stats_action creation in Charts.channel_button")
    stop = start
    while stop < len(body) and isinstance(body[stop], (ast.Assign, ast.Expr)):
        if any(isinstance(x, ast.Attribute) and x.attr == "connect" for x in ast.walk(body[stop])):
            break
        stop += 1
    frag = body[start:stop]
    if not any(isinstance(x, ast.Attribute) and x.attr == "stats_action"
               and isinstance(x.ctx, ast.Store) for s in frag for x in ast.walk(s)):
        raise ValueError("Could not extract self.stats_action assignment")
    print(f"source: {charts.name}:{frag[0].lineno}-{frag[-1].end_lineno}, "
          f"{ws.name}:{methods['build_plot_menu'].__code__.co_firstlineno}")
    return methods, compile(ast.Module(frag, []), str(charts), "exec")


class ChartsStub(QWidget):
    def __init__(self, owner, fragment):
        super().__init__()
        button = self.button = QToolButton(self)
        menu = QMenu(button)
        if owner == "source":
            exec(fragment, globals(), {"self": self, "menu": menu, "button": button})
        else:
            if owner == "old-owner":
                self.stats_action = menu.addAction(TITLE)
            else:
                self.stats_action = QAction(TITLE, self)
                menu.addAction(self.stats_action)
            self.stats_action.setCheckable(True)
            self.stats_action.setChecked(True)
        button.setMenu(menu)
        self.indices = ORDERS[0]
        self.series = [[] for _ in PLOT_PANELS]

    def set_preset(self, indices):
        self.indices = tuple(indices)

    def export_view(self):
        pass

    def restore(self):
        pass


class WorkspaceStub(QWidget):
    def maximize(self):
        pass


def pump():
    QCoreApplication.sendPostedEvents(None, DEFERRED)
    QApplication.processEvents()


def run(owner, move, methods, fragment, rounds):
    w = WorkspaceStub()
    w.charts = c = ChartsStub(owner, fragment)
    c.setParent(w)
    w.plot_menu = QMenu(w)
    for name, fn in methods.items():
        setattr(w, name, fn.__get__(w, WorkspaceStub))
    label = owner + (" / 4->3->2" if move else " / reopen")
    errors = []
    old_hook = sys.excepthook
    sys.excepthook = lambda kind, exc, tb: errors.append(str(exc))
    try:
        for n in range(rounds):
            w.build_plot_menu()
            actions = w.plot_menu.actions()
            panels = [a.menu() for a in actions if a.menu() and a.text().startswith("图 ")]
            action = c.stats_action
            if not isValid(action) or action not in actions or len(panels) != 4:
                raise AssertionError("missing stats action or submenus")
            if not any(a.text() == "均分高度" for a in actions):
                raise AssertionError("missing equal-height action")
            if move and n < 2:
                panel = panels[c.indices.index(2)]
                up, = [a for a in panel.actions() if a.text() == "上移"]
                up.trigger()
            expected = ORDERS[min(n + 1, 2) if move else 0]
            if c.indices != expected:
                raise AssertionError((c.indices, expected))
            before = action.isChecked()
            action.trigger()
            pump()
            if action.isChecked() == before or errors:
                raise AssertionError(errors or "stats action failed to toggle")
        print(f"PASS {label} rounds={rounds} order={c.indices}")
        return True
    except Exception as exc:
        items = [a.text() for a in w.plot_menu.actions()]
        print(f"FAIL {label} round={n + 1} {type(exc).__name__}: {exc} items={items}")
        return False
    finally:
        sys.excepthook = old_hook
        w.deleteLater()
        pump()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo_root", type=Path)
    parser.add_argument("--check", action="store_true", help="require source to pass")
    parser.add_argument("--rounds", type=int, default=10)
    args = parser.parse_args()
    if args.rounds < 3:
        parser.error("--rounds must be >= 3")
    print(f"{binding.__name__} {binding.__version__}, Qt {qVersion()}, offscreen")
    methods, fragment = source_parts(args.repo_root / "scripts" / "motor_control_studio")
    app = QApplication.instance() or QApplication([])
    results = {}
    for owner in ("old-owner", "source", "stable-owner"):
        results[owner] = [run(owner, move, methods, fragment, args.rounds) for move in (False, True)]
    if all(results["old-owner"]):
        print("NOTE: the old-owner defect did not reproduce with this Qt binding.")
    if not all(results["source"]) and not args.check:
        print("NOTE: source failed. Diagnostic mode only. Use --check for acceptance.")
    return int(not all(results["stable-owner"]) or (args.check and not all(results["source"])))


if __name__ == "__main__":
    sys.exit(main())

