"""Run slow work (network, PDF parsing) off the UI thread and report back via Qt signals."""

from __future__ import annotations

import traceback
from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal


class _Signals(QObject):
    done = Signal(object)
    failed = Signal(str)
    progress = Signal(object)


class Task(QRunnable):
    """A unit of background work. `fn` may accept a `progress` keyword to stream updates."""

    _alive: set[Task] = set()

    def __init__(self, fn: Callable[..., Any], *args, wants_progress: bool = False, **kwargs) -> None:
        super().__init__()
        self.setAutoDelete(False)
        self.fn, self.args, self.kwargs = fn, args, kwargs
        self.wants_progress = wants_progress
        self.signals = _Signals()  # created on the UI thread, so emits are queued to it
        self.cancelled = False

    def cancel(self) -> None:
        self.cancelled = True

    def run(self) -> None:
        try:
            if self.wants_progress:
                self.kwargs["progress"] = lambda v: None if self.cancelled else self.signals.progress.emit(v)
            result = self.fn(*self.args, **self.kwargs)
        except Exception as exc:  # noqa: BLE001 - every failure is reported to the UI
            traceback.print_exc()
            if not self.cancelled:
                self.signals.failed.emit(str(exc) or exc.__class__.__name__)
        else:
            if not self.cancelled:
                self.signals.done.emit(result)
        finally:
            Task._alive.discard(self)


def run_async(
    fn: Callable[..., Any],
    *args,
    on_done: Callable[[Any], None] | None = None,
    on_error: Callable[[str], None] | None = None,
    on_progress: Callable[[Any], None] | None = None,
    **kwargs,
) -> Task:
    task = Task(fn, *args, wants_progress=on_progress is not None, **kwargs)
    if on_done:
        task.signals.done.connect(on_done)
    if on_error:
        task.signals.failed.connect(on_error)
    if on_progress:
        task.signals.progress.connect(on_progress)
    Task._alive.add(task)
    QThreadPool.globalInstance().start(task)
    return task
