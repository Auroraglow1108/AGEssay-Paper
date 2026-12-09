"""Qt adapter for cancellable worker processes."""
import json
import sys

from PySide6.QtCore import QObject, QProcess, Signal


class Job(QObject):
    progress = Signal(str)
    success = Signal(object)
    failure = Signal(str)
    cancelled = Signal()
    done = Signal()

    def __init__(self, request, entry, parent=None):
        super().__init__(parent)
        self.child = QProcess(self)
        self.payload = json.dumps(request, ensure_ascii=False).encode("utf-8")
        self.output = bytearray()
        self.result = None
        self.stopped = False
        self.finished = False
        self.child.setProgram(sys.executable)
        arguments = ["--worker"] if getattr(sys, "frozen", False) else [str(entry), "--worker"]
        self.child.setArguments(arguments)
        self.child.started.connect(self.send)
        self.child.readyReadStandardOutput.connect(self.collect)
        self.child.readyReadStandardError.connect(self.child.readAllStandardError)
        self.child.errorOccurred.connect(self.error)
        self.child.finished.connect(self.finish)

    def start(self):
        self.child.start()

    def send(self):
        self.child.write(self.payload)
        self.payload = b""
        self.child.closeWriteChannel()

    def collect(self):
        self.output.extend(bytes(self.child.readAllStandardOutput()))
        while (split := self.output.find(b"\n")) != -1:
            line = self.output[:split]
            del self.output[:split + 1]
            try:
                packet = json.loads(line)
                kind, value = packet["kind"], packet["value"]
            except (ValueError, KeyError, TypeError):
                continue
            if kind == "progress":
                if not self.stopped:
                    self.progress.emit(value)
            else:
                self.result = (kind, value)

    def error(self, error):
        if error == QProcess.ProcessError.FailedToStart:
            self.finish()

    def finish(self, *_):
        if self.finished:
            return
        self.finished = True
        self.collect()
        if self.stopped:
            self.cancelled.emit()
        elif self.result is None:
            self.failure.emit("后台任务未正常结束，请重新尝试。")
        else:
            kind, value = self.result
            if kind == "success":
                self.success.emit(value)
            else:
                self.failure.emit(value)
        self.done.emit()

    def stop(self):
        self.stopped = True
        if self.child.state() != QProcess.ProcessState.NotRunning:
            self.child.kill()
