"""Gemini（google-genai）调用封装 + 轻量会话记忆。

此模块目标：
- 对外提供简单的 `generate_text` 与 `generate_text_with_memory` 接口。
- 在本地保持一个可选的 JSON 持久化会话（`chat_history.json`），用于保留上下文。

实现要点：
- 导入 google.genai 延迟失败处理（如果未安装库，在使用时抛出友好错误）。
- ChatSession 使用线程锁保护并在每次写入后保存到磁盘。
"""

from typing import Optional, List, Dict
import os
import json
import threading
try:
    # 尝试导入 google.genai；如果不可用，后续调用会抛出可读错误，避免在模块导入时崩溃
    from google import genai
except Exception:
    genai = None


def _ensure_client(api_key: Optional[str] = None):
    """确保可用的 Gemini 客户端；若库不存在则抛出 RuntimeError。"""
    if genai is None:
        raise RuntimeError("google-genai 库未安装或不可用，请运行: pip install -U google-genai")
    if api_key:
        client = genai.Client(api_key=api_key)
    else:
        client = genai.Client()
    return client


def generate_text(prompt: str, model: str = "gemini-2.5-flash", api_key: Optional[str] = None) -> str:
    """直接调用 Gemini 生成文本（无本地会话）。

    返回模型文本；在库缺失或 API 调用失败时会抛出 RuntimeError，调用方应捕获处理。
    """
    client = _ensure_client(api_key)
    try:
        response = client.models.generate_content(model=model, contents=prompt)
        # 不同版本的客户端可能通过 .text 字段或其他方式暴露结果
        text = getattr(response, 'text', None)
        if not text:
            # 最后回退到 str(response) 以保证可读性
            text = str(response)
        return text
    except Exception as e:
        raise RuntimeError(f"Gemini API 调用失败: {e}") from e


# -----------------------------
# 会话记忆支持
# -----------------------------

_BASE_DIR = os.path.dirname(os.path.abspath(__file__))
_DEFAULT_HISTORY_PATH = os.path.join(_BASE_DIR, "chat_history.json")


class ChatSession:
    """线程安全的内存会话，支持可选 JSON 持久化。

    内部存储结构为消息列表：
      [{"role": "user"|"model", "text": "..."}, ...]
    每次追加消息后会尝试写入磁盘，避免 crash 时丢失会话。
    """

    def __init__(self, persist_path: Optional[str] = _DEFAULT_HISTORY_PATH):
        self._lock = threading.RLock()
        self._messages: List[Dict[str, str]] = []
        self._persist_path = persist_path
        self._load()

    def _load(self):
        """从磁盘加载历史（若存在），如果文件损坏则安静忽略。"""
        if not self._persist_path:
            return
        try:
            if os.path.exists(self._persist_path):
                with open(self._persist_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, list):
                    # 仅接受合法格式的消息条目
                    self._messages = [m for m in data if isinstance(m, dict) and m.get("role") in ("user", "model") and isinstance(m.get("text"), str)]
        except Exception:
            # 忽略加载错误，以免阻塞主流程
            pass

    def _save(self):
        """将内存中的消息持久化到磁盘（覆盖写入）。"""
        if not self._persist_path:
            return
        try:
            with open(self._persist_path, "w", encoding="utf-8") as f:
                json.dump(self._messages, f, ensure_ascii=False, indent=2)
        except Exception:
            # 忽略写入错误，不应抛出
            pass

    def clear(self):
        with self._lock:
            self._messages.clear()
            self._save()

    def append_user(self, text: str):
        if not isinstance(text, str):
            text = str(text)
        with self._lock:
            self._messages.append({"role": "user", "text": text})
            self._save()

    def append_model(self, text: str):
        if not isinstance(text, str):
            text = str(text)
        with self._lock:
            self._messages.append({"role": "model", "text": text})
            self._save()

    def trim_tail(self, max_items: int):
        """将消息队列修剪到尾部最新的 `max_items` 条，避免历史无限增长。"""
        if max_items is None or max_items <= 0:
            return
        with self._lock:
            if len(self._messages) > max_items:
                self._messages = self._messages[-max_items:]
                self._save()

    def build_contents(self, system_prompt: Optional[str] = None, include_all: bool = True) -> List[dict]:
        """把内部消息转换成 google-genai 接口接受的 contents 格式。

        返回格式示例：[{"role": "user", "parts": [{"text": "hi"}]}]
        """
        with self._lock:
            msgs = list(self._messages) if include_all else []
        contents: List[dict] = []
        if system_prompt:
            # 将系统提示当作一条 user role 的内容放在最前
            contents.append({"role": "user", "parts": [{"text": system_prompt}]})
        for m in msgs:
            contents.append({"role": m["role"], "parts": [{"text": m["text"]}]})
        return contents


_SESSION = ChatSession()


def clear_history():
    """清空默认会话的内存与持久化历史。"""
    _SESSION.clear()


def generate_text_with_memory(
    user_text: str,
    model: str = "gemini-2.5-flash",
    api_key: Optional[str] = None,
    system_prompt: Optional[str] = None,
    max_items: Optional[int] = None,
) -> str:
    """使用本地会话历史调用 Gemini 并保存模型回复。

    流程：
      1) 将用户输入追加到本地会话
      2) 根据 max_items 修剪历史窗口
      3) 构造 contents（可包含系统提示）并发送给 Gemini
      4) 将模型回复追加到会话并返回文本
    """
    if not isinstance(user_text, str):
        user_text = str(user_text)

    # 1. 追加用户消息
    _SESSION.append_user(user_text)

    # 2. 修剪历史窗口
    if isinstance(max_items, int) and max_items > 0:
        _SESSION.trim_tail(max_items)

    # 3. 构造 contents
    contents = _SESSION.build_contents(system_prompt=system_prompt)

    # 4. 调用 Gemini
    client = _ensure_client(api_key)
    try:
        response = client.models.generate_content(model=model, contents=contents)
        text = getattr(response, 'text', None)
        if not text:
            text = str(response)
    except Exception as e:
        # 当请求失败时，将错误向上抛出供调用方处理
        raise RuntimeError(f"Gemini API 调用失败: {e}") from e

    # 5. 保存模型回复
    _SESSION.append_model(text)

    # 6. 可能再次修剪
    if isinstance(max_items, int) and max_items > 0:
        _SESSION.trim_tail(max_items)

    return text
