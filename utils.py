import os
import json
from PyQt5.QtGui import QMovie


def load_speed_map(base_dir):
    """从项目目录下的 speeds.json 或 speeds.txt 加载速度映射并返回 dict。

    返回的 mapping 支持三种 key：
    - 绝对路径（abs path）
    - 基文件名（basename），例如 'zoulu.gif'
    - 原始配置 key（如 'click'）

    对异常或格式问题保持容错处理，尽量返回可用的部分数据。
    """
    speed_map = {}
    jpath = os.path.join(base_dir, 'speeds.json')
    tpath = os.path.join(base_dir, 'speeds.txt')
    data = {}
    # 尝试读取 JSON 格式配置
    if os.path.exists(jpath):
        try:
            with open(jpath, 'r', encoding='utf-8') as f:
                raw = json.load(f)
            if isinstance(raw, dict):
                for k, v in raw.items():
                    try:
                        data[str(k).strip()] = int(v)
                    except Exception:
                        pass
        except Exception:
            pass
    # 尝试读取简单的 key=value 文本格式
    if os.path.exists(tpath):
        try:
            with open(tpath, 'r', encoding='utf-8') as f:
                for ln in f:
                    ln = ln.strip()
                    if not ln or ln.startswith('#'):
                        continue
                    if '=' in ln:
                        k, v = ln.split('=', 1)
                        k = k.strip()
                        try:
                            data[k] = int(v.strip())
                        except Exception:
                            pass
        except Exception:
            pass

    # 规范化 key：为可识别的文件路径建立 abs path 映射，同时保留 basename 与原始 key
    for k, v in data.items():
        if not k:
            continue
        abs_k = os.path.join(base_dir, k) if not os.path.isabs(k) else k
        try:
            abs_k = os.path.abspath(abs_k)
        except Exception:
            abs_k = k
        try:
            if os.path.exists(abs_k):
                speed_map[abs_k] = v
        except Exception:
            pass
        try:
            bn = os.path.basename(k)
            if bn:
                speed_map[bn] = v
        except Exception:
            pass
        speed_map[k] = v

    return speed_map


def get_speed_for_path(path, speed_map, special_action_files=None, default=70):
    """根据给定路径在 speed_map 中查找匹配的速度。

    匹配顺序：
    1. 绝对路径（abs）
    2. 基文件名（basename）
    3. special_action_files 的映射（如 click->path）
    4. 根据父目录名称（例如 parent dir 为 'doing' 或 'random'）使用通用配置
    失败时返回 default。
    """
    try:
        if not path:
            return default
        abs_p = os.path.abspath(path)
        if abs_p in speed_map:
            return int(speed_map[abs_p])
        bn = os.path.basename(path)
        if bn in speed_map:
            return int(speed_map[bn])
        if special_action_files:
            for name, p in special_action_files.items():
                try:
                    if os.path.abspath(p) == abs_p and name in speed_map:
                        return int(speed_map[name])
                except Exception:
                    pass
        parent = os.path.basename(os.path.dirname(abs_p)).lower()
        if 'doing' in speed_map and parent == 'doing':
            return int(speed_map.get('doing'))
        if 'random' in speed_map and parent == 'random':
            return int(speed_map.get('random'))
    except Exception:
        pass
    return default

# 暂时弃用的 GIF 时长估算函数保留注释，若需要可重新启用
# def get_gif_duration(path):
#     """尝试用 Pillow 读取 GIF 总时长，失败回退到 QMovie 估算或固定值（毫秒）。"""
#     try:
#         from PIL import Image, ImageSequence
#     except Exception:
#         Image = None
#     if Image:
#         try:
#             total = 0
#             with Image.open(path) as img:
#                 for frame in ImageSequence.Iterator(img):
#                     dur = frame.info.get('duration', 100)
#                     total += dur
#             if total <= 0:
#                 total = 3000
#             return total
#         except Exception:
#             pass
#     try:
#         mv = QMovie(path)
#         fc = mv.frameCount()
#         if fc > 0:
#             return max(500, fc * 100)
#     except Exception:
#         pass
#     return 3000
