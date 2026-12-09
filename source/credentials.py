"""Bind a DPAPI-protected provider key to the configured host."""
import base64
import ctypes
from ctypes import wintypes
import json
from tempfile import NamedTemporaryFile

import project


class Blob(ctypes.Structure):
    _fields_ = [("length", wintypes.DWORD), ("buffer", ctypes.POINTER(ctypes.c_ubyte))]


def crypt(raw, decrypt=False):
    buffer = ctypes.create_string_buffer(raw)
    source = Blob(len(raw), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_ubyte)))
    target = Blob()
    dll = ctypes.windll.crypt32
    operation = dll.CryptUnprotectData if decrypt else dll.CryptProtectData
    operation.argtypes = [
        ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
        ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(Blob),
    ]
    operation.restype = wintypes.BOOL
    if not operation(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(target)):
        raise ValueError("无法读取本机加密密钥，请重新输入 API Key。" if decrypt else "无法加密保存 API Key。")
    try:
        return ctypes.string_at(target.buffer, target.length)
    finally:
        free = ctypes.windll.kernel32.LocalFree
        free.argtypes = [ctypes.c_void_p]
        free.restype = ctypes.c_void_p
        free(target.buffer)


def load_key(host):
    path = project.DATA / "api-secret.json"
    if not path.exists():
        return ""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if data["host"] != host:
            return ""
        return crypt(base64.b64decode(data["key"], validate=True), decrypt=True).decode("utf-8")
    except (ValueError, KeyError, TypeError, OSError) as exc:
        raise ValueError("无法读取本机加密密钥，请重新输入 API Key。") from exc


def save_key(host, key):
    project.DATA.mkdir(parents=True, exist_ok=True)
    destination = project.DATA / "api-secret.json"
    if not key:
        destination.unlink(missing_ok=True)
        return
    data = {"host": host, "key": base64.b64encode(crypt(key.encode("utf-8"))).decode("ascii")}
    with NamedTemporaryFile(dir=project.DATA, suffix=".tmp", delete=False, mode="w", encoding="utf-8") as stream:
        temporary = stream.name
        json.dump(data, stream)
    from pathlib import Path
    try:
        Path(temporary).replace(destination)
    finally:
        Path(temporary).unlink(missing_ok=True)
