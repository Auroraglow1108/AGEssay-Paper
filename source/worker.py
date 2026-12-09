"""Private subprocess protocol. Manuscript content travels through local pipes."""
from dataclasses import asdict
import json
import os
import sys


def stream(standard_id, fallback, mode):
    if fallback is not None:
        return fallback.buffer
    import ctypes
    from ctypes import wintypes
    import msvcrt

    get_handle = ctypes.windll.kernel32.GetStdHandle
    get_handle.argtypes = [wintypes.DWORD]
    get_handle.restype = wintypes.HANDLE
    handle = get_handle(standard_id & 0xffffffff)
    if handle is None or handle == ctypes.c_void_p(-1).value:
        raise OSError("Could not open the worker pipe.")
    flags = os.O_BINARY | (os.O_RDONLY if mode == "rb" else os.O_WRONLY)
    return os.fdopen(msvcrt.open_osfhandle(handle, flags), mode, buffering=0)


def main():
    input_pipe = stream(-10, sys.stdin, "rb")
    output_pipe = stream(-11, sys.stdout, "wb")

    def send(kind, value):
        raw = (json.dumps({"kind": kind, "value": value}, ensure_ascii=False) + "\n").encode("utf-8")
        pending = memoryview(raw)
        while pending:
            count = output_pipe.write(pending)
            pending = pending[count:]
        output_pipe.flush()

    try:
        request = json.loads(input_pipe.read())
        task = request["task"]
        if task == "import":
            from manuscript import from_file
            result = asdict(from_file(request["path"]))
        elif task == "review":
            from review import run
            result = run(request["manuscript"], request["settings"], lambda message: send("progress", message))
        elif task == "connection":
            from api import check_connection
            result = check_connection(request["settings"], request.get("key"))
        elif task == "export":
            from pdf_report import export
            result = export(request["report"], request["path"])
        else:
            raise ValueError("无法识别后台任务。")
        send("success", result)
    except (PermissionError, FileNotFoundError):
        send("error", "文件不存在或当前无法访问。请检查路径、权限及文件是否被占用。")
    except ValueError as error:
        send("error", str(error))
    except Exception as error:
        send("error", f"操作未完成。请检查文件格式和设置后重试（{type(error).__name__}）。")
