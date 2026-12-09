"""Chat Completions transport with multimodal support and self-healing truncation/JSON recovery."""
import json
import re
import urllib.error
import urllib.parse
import urllib.request

import credentials
from project import VERSION


class InvalidResponse(ValueError):
    pass


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def endpoint(value):
    url = value.strip().rstrip("/")
    parts = urllib.parse.urlsplit(url)
    if not parts.hostname or parts.username or parts.password or parts.query or parts.fragment:
        raise ValueError("请填写服务地址，密钥请填入单独的 API Key 栏。")
    loopback = parts.hostname in {"127.0.0.1", "localhost", "::1"}
    if parts.scheme != "https" and not (parts.scheme == "http" and loopback):
        raise ValueError("公网接口请使用 HTTPS。本机接口可使用 HTTP。")
    if parts.path.endswith("/chat/completions"):
        return url, parts.hostname
    if not parts.path and parts.hostname != "api.deepseek.com":
        url += "/v1"
    return url + "/chat/completions", parts.hostname


def _strip_wrappers(text):
    text = (text or "").strip()
    text = re.sub(r"^\s*<think>.*?</think>\s*", "", text, count=1, flags=re.DOTALL)
    if text.startswith("<think>") and "</think>" not in text:
        return ""
    text = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", text, flags=re.IGNORECASE).strip()
    return text


def _extract_json_dict(text):
    cleaned = _strip_wrappers(text)
    if not cleaned:
        return None
    try:
        obj = json.loads(cleaned)
        return obj if isinstance(obj, dict) else None
    except json.JSONDecodeError:
        pass
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end > start:
        try:
            obj = json.loads(cleaned[start:end + 1])
            return obj if isinstance(obj, dict) else None
        except json.JSONDecodeError:
            pass
    return None


def _repair_truncated_json(text):
    """Best-effort salvage of a truncated or slightly malformed JSON object."""
    cleaned = _strip_wrappers(text)
    start = cleaned.find("{")
    if start == -1:
        return None
    s = cleaned[start:]

    def close_fragment(frag):
        in_str, esc, stack = False, False, []
        for ch in frag:
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
            else:
                if ch == '"':
                    in_str = True
                elif ch in "{[":
                    stack.append("}" if ch == "{" else "]")
                elif ch in "}]":
                    if stack and stack[-1] == ch:
                        stack.pop()
        out = frag
        if in_str:
            if esc:
                out = out[:-1]
            out += '"'
        out = re.sub(r"[,:\s]+$", "", out)
        out = re.sub(r',\s*"[^"]*"\s*$', "", out)
        out = re.sub(r"[,:\s]+$", "", out)
        in_str, esc, stack = False, False, []
        for ch in out:
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
            else:
                if ch == '"':
                    in_str = True
                elif ch in "{[":
                    stack.append("}" if ch == "{" else "]")
                elif ch in "}]":
                    if stack and stack[-1] == ch:
                        stack.pop()
        if in_str:
            out += '"'
        out += "".join(reversed(stack))
        out = re.sub(r",\s*([}\]])", r"\1", out)
        try:
            obj = json.loads(out)
            return obj if isinstance(obj, dict) else None
        except json.JSONDecodeError:
            return None

    repaired = close_fragment(s)
    if repaired is not None:
        return repaired

    cut_positions = [m.start() for m in re.finditer(r"[,\}\]\n]", s)]
    for pos in reversed(cut_positions[-80:]):
        repaired = close_fragment(s[:pos])
        if repaired is not None:
            return repaired
    return None


def _send_once(url, host, headers, body):
    message = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), headers=headers)
    try:
        opener = urllib.request.build_opener(NoRedirect())
        timeout = 300 if host in {"127.0.0.1", "localhost", "::1"} else 150
        with opener.open(message, timeout=timeout) as response:
            raw = response.read(2_500_001)
    except urllib.error.HTTPError as exc:
        err_body = ""
        try:
            err_body = exc.read(4096).decode("utf-8", errors="ignore")
        except Exception:
            pass
        raise urllib.error.HTTPError(exc.url, exc.code, err_body or exc.msg, exc.headers, None) from None
    except (urllib.error.URLError, TimeoutError, OSError):
        raise ValueError("无法连接 AI 服务，或请求超时。请检查网络和 AI 设置。") from None
    if len(raw) > 2_500_000:
        raise InvalidResponse("AI 返回内容过大。")
    try:
        choice = json.loads(raw)["choices"][0]
        content = (choice.get("message") or {}).get("content") or ""
        finish = choice.get("finish_reason") or ""
        return content, finish
    except (KeyError, IndexError, AttributeError, TypeError, UnicodeError, json.JSONDecodeError):
        raise InvalidResponse("AI 返回的内容不是有效的响应格式。") from None


def _http_error_message(code):
    hints = {
        400: "接口不接受当前参数。可在设置中尝试关闭 JSON 模式",
        401: "API Key 无效或已失效",
        402: "服务余额不足",
        403: "账号或模型没有访问权限",
        404: "接口地址或模型名称有误",
        429: "服务调用太频繁或额度用完",
    }
    return f"{hints.get(code, 'AI 接口调用失败')}（HTTP {code}）。"


def request(settings, system, input_data, *, key=None, max_tokens=4096, images=None):
    url, host = endpoint(settings["api_url"])
    model = settings["api_model"].strip()
    if not model:
        raise ValueError("请先在设置中填写模型名称。")
    if key is None:
        key = credentials.load_key(host)
    headers = {"Content-Type": "application/json", "User-Agent": f"AGEssay/{VERSION}"}
    if key:
        headers["Authorization"] = f"Bearer {key}"

    text_payload = json.dumps(input_data, ensure_ascii=False)
    if images:
        user_content = [{"type": "text", "text": text_payload}]
        for item in images:
            if item.get("label"):
                user_content.append({"type": "text", "text": f"[Attached Figure Page: {item['label']}]"})
            user_content.append({
                "type": "image_url",
                "image_url": {"url": item["data_url"], "detail": "high"},
            })
    else:
        user_content = text_payload

    use_json_mode = bool(settings.get("json_mode", True))
    cur_tokens = max(int(max_tokens), 128)

    def make_body(sys_prompt, messages, tok, json_mode):
        b = {
            "model": model,
            "messages": [{"role": "system", "content": sys_prompt}, *messages],
            "stream": False,
            "max_tokens": tok,
            "temperature": 0.1,
        }
        if json_mode:
            b["response_format"] = {"type": "json_object"}
        if host == "api.deepseek.com":
            b["thinking"] = {"type": "disabled"}
        return b

    def call_with_400_fallback(sys_prompt, messages, tok):
        try:
            return _send_once(url, host, headers, make_body(sys_prompt, messages, tok, use_json_mode))
        except urllib.error.HTTPError as exc:
            if exc.code == 400:
                if images and any(k in (exc.msg or "").lower() for k in ("image", "vision", "multimodal", "content")):
                    raise ValueError(_http_error_message(exc.code)) from None
                safe_tok = min(tok, 4096)
                try:
                    return _send_once(url, host, headers, make_body(sys_prompt, messages, safe_tok, False))
                except urllib.error.HTTPError as exc2:
                    raise ValueError(_http_error_message(exc2.code)) from None
            raise ValueError(_http_error_message(exc.code)) from None

    # ---- Attempt 1: Standard call ----
    base_messages = [{"role": "user", "content": user_content}]
    content, finish = call_with_400_fallback(system, base_messages, cur_tokens)
    if finish not in {"length", "content_filter"}:
        parsed = _extract_json_dict(content)
        if parsed is not None:
            return parsed

    # ---- Self-Healing Path A: Truncated by max_tokens (finish_reason == "length") ----
    if finish == "length":
        # 1) Try stitching via a continuation turn if we already have partial JSON
        partial = _strip_wrappers(content)
        if partial and "{" in partial:
            cont_msgs = [
                {"role": "user", "content": user_content},
                {"role": "assistant", "content": partial},
                {"role": "user", "content": "Your previous JSON output was cut off. Continue EXACTLY from the last character to finish the JSON object without repeating earlier text. Output raw JSON continuation only."},
            ]
            try:
                cont_text, _ = call_with_400_fallback(system, cont_msgs, max(cur_tokens, 4096))
                combined = partial + _strip_wrappers(cont_text)
                parsed = _extract_json_dict(combined) or _repair_truncated_json(combined)
                if parsed is not None:
                    return parsed
            except ValueError:
                pass

        # 2) Retry fresh with larger token budget + explicit conciseness constraint
        concise_sys = (
            system
            + "\nCRITICAL: Keep every explanation concise and compact so the ENTIRE JSON object finishes completely without truncation."
        )
        bigger_tok = min(max(cur_tokens * 2, 8192), 12000)
        try:
            content2, finish2 = call_with_400_fallback(concise_sys, base_messages, bigger_tok)
            parsed = _extract_json_dict(content2)
            if parsed is not None and finish2 != "length":
                return parsed
            best = content2 if len(content2) >= len(content) else content
            repaired = _repair_truncated_json(best)
            if repaired is not None:
                return repaired
        except ValueError:
            repaired = _repair_truncated_json(content)
            if repaired is not None:
                return repaired

    # ---- Self-Healing Path B: Content filter false-positive on scientific terms ----
    if finish == "content_filter":
        neutral_sys = (
            "Context: Objective academic peer-review of a scientific/engineering research manuscript. "
            + system
            + "\nKeep phrasing strictly technical and concise. Return ONLY valid JSON."
        )
        content_cf, finish_cf = call_with_400_fallback(neutral_sys, base_messages, max(cur_tokens, 4096))
        if finish_cf != "content_filter":
            parsed = _extract_json_dict(content_cf) or _repair_truncated_json(content_cf)
            if parsed is not None:
                return parsed

    # ---- Self-Healing Path C: Malformed JSON -> local repair, then 1 strict retry ----
    repaired = _repair_truncated_json(content)
    if repaired is not None:
        return repaired

    strict_sys = system + "\nReturn ONLY a single valid, complete JSON object with no markdown fences and no extra prose."
    content3, _ = call_with_400_fallback(strict_sys, base_messages, max(cur_tokens, 6144))
    parsed = _extract_json_dict(content3) or _repair_truncated_json(content3)
    if parsed is not None:
        return parsed

    raise InvalidResponse("AI 多次自动续写与修复后仍未能返回有效 JSON，请尝试切换模型或适当缩短输入。")


def check_connection(settings, key=None):
    answer = request(
        settings,
        'Return only the JSON object {"ok":true}.',
        {"check": "AGEssay connection test"}, key=key, max_tokens=128,
    )
    if answer.get("ok") is not True:
        raise ValueError("服务已返回，但模型没有给出预期的 JSON 结果。")
    return True
