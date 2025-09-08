from PyQt5.QtWidgets import QLabel, QMenu, QAction, QSystemTrayIcon, QApplication
from PyQt5.QtCore import Qt, QPoint, QTimer, QSize, pyqtSignal
from PyQt5.QtGui import QMovie, QIcon, QPixmap, QPainter, QColor
from PyQt5.QtWidgets import QMessageBox
import glob
import random
import time
import os
import sys

import config
import utils
import threading
import chat_client

# -----------------------------
# 下面为该模块添加大量中文注释，说明每行或每个逻辑块的作用。
# 注释目的：帮助维护者逐行理解代码意图与行为；不改变程序逻辑。
# 我尽量做到接近逐行说明，但对重复或自解释的语句会合并说明以保持可读性。
# -----------------------------


class DesktopPet(QLabel):
    """桌面宠物主类（继承自 QLabel，用作顶层可移动窗口）

    这个类负责：
    - 加载并播放 GIF（作为宠物动画）
    - 管理各种状态（doing/random/special action）和计时器
    - 响应鼠标交互（拖拽、点击）
    - 提供聊天入口并显示聊天气泡（通过信号/槽）

    设计原则：尽量在可能失败的位置捕获异常并记录日志，而不是崩溃程序。
    """

    # 定义一个 Qt 信号：当聊天结果准备好时发射，携带一个字符串（模型回复）
    chat_response = pyqtSignal(str)

    def __init__(self, asset_path=None, size=96):
        """构造函数：初始化 UI、计时器、路径列表和默认状态。

        参数:
          asset_path: 可选的 GIF 路径，用作优先的随机动画
          size: 宠物显示的像素尺寸（宽高相等）
        """
        # 调用父类构造器，QLabel 做为一个窗口小部件
        super().__init__()
        # 设置窗口标志：无标题栏、置顶、工具窗口（不在任务栏出现）
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        # 支持透明背景，使圆角绘制或 GIF 边缘透明
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)

        # ---------------- 基本状态 ----------------
        # 鼠标拖拽相关的临时变量
        self.offset = QPoint()      # 鼠标按下位置到窗口左上角的偏移
        self._pressed = False       # 标记鼠标是否按下
        self._press_pos = None      # 鼠标按下的坐标
        self._dragging = False      # 是否处于拖拽中
        # 宠物显示尺寸（像素）
        self.w = int(size)
        self.h = int(size)

        # ---------------- 路径与播放状态 ----------------
        # 当前正在播放或将要播放的文件路径追踪
        self._movie_path = None            # 当前加载的 GIF 路径
        self._current_random_path = None   # 最近随机播放的路径
        self._prev_path = None             # 上一次的路径（用于 revert）
        self._special_active = None        # 特殊动作名（如 click/drag/eat）或 None

        # 取得当前文件夹路径作为基准目录
        base_dir = os.path.dirname(os.path.abspath(__file__))
        # 尝试读取 config 中的 SPEEDS 映射，用于调整每个 GIF 的播放速度
        try:
            cfg_speeds = getattr(config, 'SPEEDS', None)
            if isinstance(cfg_speeds, dict):
                # 克隆字典，避免修改原始 config
                self._speed_map = dict(cfg_speeds)
            else:
                self._speed_map = {}
            self._log('using config.SPEEDS for movie speed mapping')
        except Exception:
            # 发生异常也不致命，使用空映射
            self._speed_map = {}

        # 日志文件路径，供 _log 使用
        self._log_path = os.path.join(base_dir, 'pet.log')

        # 资源目录（image, action, random 等）
        image_dir = os.path.join(base_dir, 'image')
        action_dir = os.path.join(image_dir, 'action')
        random_dir = os.path.join(image_dir, 'random')

        # 如果存在 random 目录，则把里面的 gif 列表作为随机动画池
        self.random_paths = sorted(glob.glob(os.path.join(random_dir, '*.gif'))) if os.path.exists(random_dir) else []

        # 加载一些预定义的特殊动作（click, drag, eat）路径，存入字典
        self.special_action_files = {}
        for name in ('click', 'drag', 'eat'):
            p = os.path.join(action_dir, f"{name}.gif")
            if os.path.exists(p):
                self.special_action_files[name] = p

        # 查找 intro 与 doing 的动画文件（优先 intro）
        intro_candidates = [os.path.join(image_dir, 'intro.gif'), os.path.join(action_dir, 'intro.gif')]
        # 选第一个存在的 intro 文件（或 None）
        self._intro_path = next((p for p in intro_candidates if os.path.exists(p)), None)
        self._intro_played = False

        # 查找 doing 目录里的 gif，优先使用名称为 'zoulu.gif' 的文件（走路）
        doing_dir = os.path.join(image_dir, 'doing')
        self._doing_path = None
        self._doing_end_time = 0
        self._doing_active = False
        if os.path.exists(doing_dir):
            intro_do = os.path.join(doing_dir, 'intro.gif')
            if os.path.exists(intro_do):
                # 如果 doing/intro.gif 存在，则把它当作全局 intro
                self._intro_path = intro_do
            cand = sorted(glob.glob(os.path.join(doing_dir, '*.gif')))
            if cand:
                prefer = os.path.join(doing_dir, 'zoulu.gif')
                # 如果有 zoulu.gif 则优先使用，否则使用列表中的第一个
                self._doing_path = prefer if prefer in cand else cand[0]

        # 如果构造时传入 asset_path 并且存在，且不在随机池中，则把它插到随机池最前
        if asset_path and os.path.exists(asset_path) and asset_path not in self.random_paths:
            self.random_paths.insert(0, asset_path)

        # ---------------- 初始化 movie 与计时器 ----------------
        self.movie = None
        # 自动随机播放计时器（用于闲置时循环随机播放）
        self._auto_timer = QTimer(self)
        self._auto_timer.setSingleShot(True)
        self._auto_timer.timeout.connect(self._start_random_play)

        # 启动时根据资源情况选择初始行为：优先 intro，再 doing，再 random，最后静态帧
        if self._intro_path:
            # 如果有 intro 文件，先播放 intro
            QTimer.singleShot(0, lambda: self._play_intro(self._intro_path))
        elif self._doing_path:
            # 如果有 doing（走动）路径，启动 doing 并在 DOING_RANDOM_MIN 后触发随机动作
            QTimer.singleShot(0, lambda: self._start_doing_then_delay(self._doing_path, config.DOING_RANDOM_MIN))
        elif self.random_paths:
            # 否则进入随机播放流程
            QTimer.singleShot(0, self._start_random_play)
        else:
            # 最后备选：寻找根目录和 image 下的 gif，作为静态/默认动画
            root_gifs = sorted(glob.glob(os.path.join(image_dir, '*.gif'))) if os.path.exists(image_dir) else []
            root_gifs.extend(sorted(glob.glob(os.path.join(base_dir, '*.gif'))))
            if asset_path and os.path.exists(asset_path):
                # 如果提供了 asset_path，尝试加载
                ok = self._load_movie(asset_path)
                if not ok:
                    self.movie = None
            elif root_gifs:
                # 否则尝试加载第一个根目录 gif
                ok = self._load_movie(root_gifs[0])
                if not ok:
                    self.movie = None

            if not self.movie:
                # 如果仍未加载任何 movie，则使用自绘的静态帧与帧计时器
                self.frames = self._build_frames(self.w, self.h)
                self.frame_index = 0
                self.setPixmap(self.frames[0])
                self.timer = QTimer(self)
                self.timer.timeout.connect(self._next_frame)
                self.timer.start(config.DEFAULT_FRAME_INTERVAL)

        # revert 计时器（用于从特殊动作恢复到自动行为）
        self._revert_timer = QTimer(self)
        self._revert_timer.setSingleShot(True)
        self._revert_timer.timeout.connect(self._revert_to_auto)

        # doing 状态下用于安排临时随机动作的定时器（单次触发）
        self._doing_random_timer = QTimer(self)
        self._doing_random_timer.setSingleShot(True)
        self._doing_random_timer.timeout.connect(self._play_random_once_during_doing)

        # ---------------- 系统托盘相关 ----------------
        icon_path = os.path.join(base_dir, 'icon.ico')
        self.tray = None
        # 如果系统托盘可用则创建托盘图标和右键菜单
        if QSystemTrayIcon.isSystemTrayAvailable():
            if os.path.exists(icon_path):
                icon = QIcon(icon_path)
            elif self.pixmap():
                # 如果 QLabel 有 pixmap，则把它作为图标
                icon = QIcon(self.pixmap())
            else:
                # 否则绘制一个简单的圆形图标作为回退
                pm = QPixmap(16, 16)
                pm.fill(Qt.transparent)
                p = QPainter(pm)
                p.setRenderHint(QPainter.Antialiasing)
                p.setBrush(QColor(255, 200, 150))
                p.setPen(Qt.NoPen)
                p.drawEllipse(0, 0, 16, 16)
                p.end()
                icon = QIcon(pm)

            # 创建托盘并添加菜单项
            self.tray = QSystemTrayIcon(icon)
            tray_menu = QMenu()
            chat_act = QAction("跟我聊天")
            # 聊天菜单项触发弹出对话并开始聊天
            chat_act.triggered.connect(lambda: (self._log('tray chat triggered'), self._prompt_and_start_chat()))
            tray_menu.addAction(chat_act)

            quit_act = QAction("退出")
            quit_act.triggered.connect(QApplication.instance().quit)
            tray_menu.addAction(quit_act)
            self.tray.setContextMenu(tray_menu)

            self.tray.show()

        # 右键菜单支持
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self.show_context_menu)

        # 尝试把窗口放到屏幕右下角（使用可用区域）
        self.setFixedSize(self.w, self.h)
        screen = QApplication.primaryScreen()
        if screen:
            avail = screen.availableGeometry()
            x = avail.right() - self.w - 10
            y = avail.bottom() - self.h - 10
            self.move(x, y)
        else:
            # 没有可用屏幕信息时放到 (100,100)
            self.move(100, 100)
        self._log(f"DesktopPet initialized at ({self.x()},{self.y()}) size={self.w}x{self.h}")

        # 连接聊天结果信号到显示气泡的槽
        try:
            self.chat_response.connect(self._show_chat_dialog)
            self._log('chat_response connected')
        except Exception as e:
            self._log(f'chat_response connect failed: {e}')

    def _build_frames(self, w, h):
        frames = []
        p0 = QPixmap(w, h)
        p0.fill(Qt.transparent)
        painter = QPainter(p0)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setBrush(QColor(255, 200, 150))
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(0, 10, w, h - 20)
        painter.setBrush(QColor(255, 255, 255))
        painter.drawEllipse(36, 40, 25, 20)
        painter.drawEllipse(66, 40, 25, 20)
        painter.setBrush(QColor(0, 0, 0))
        painter.drawEllipse(48, 48, 8, 8)
        painter.drawEllipse(78, 48, 8, 8)
        painter.end()
        frames.append(p0)

        p1 = QPixmap(w, h)
        p1.fill(Qt.transparent)
        painter = QPainter(p1)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setBrush(QColor(255, 200, 150))
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(0, 10, w, h - 20)
        painter.setPen(QColor(0, 0, 0))
        painter.setBrush(Qt.NoBrush)
        painter.drawRect(40, 50, 20, 4)
        painter.drawRect(70, 50, 20, 4)
        painter.end()
        frames.append(p1)
        return frames

    def _log(self, msg):
        """Timestamped log helper. Internal exceptions are swallowed to avoid cascading errors."""
        t = time.strftime('%Y-%m-%d %H:%M:%S')
        with open(getattr(self, '_log_path', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'pet.log')), 'a', encoding='utf-8') as f:
            f.write(f"[{t}] {msg}\n")


    def _start_chat(self, prompt: str = None):
        """Start a background thread to call chat_client.generate_text_with_memory and log the response."""
        if prompt is None:
            prompt = "你是蜡笔小新，请以蜡笔小新的身份跟我对话，回复限制在20字以内，语气活泼幽默风趣，可爱调皮，偶尔卖萌撒娇，回答时不要带有任何提示性文字。"

        def _job():
            try:
                # include memory; use config options if present
                sys_prompt = getattr(config, 'CHAT_SYSTEM_PROMPT', None)
                max_items = int(getattr(config, 'CHAT_HISTORY_MAX_ITEMS', 12))
                resp = chat_client.generate_text_with_memory(
                    prompt,
                    model="gemini-2.5-flash",
                    system_prompt=sys_prompt,
                    max_items=max_items,
                )
            except Exception as e:
                self._log(f"CHAT ERROR generating: {e}")
                return

            # 写入日志
            self._log(f"CHAT prompt={prompt} response={resp}")

            # 通过 signal 将显示安排在主线程；只传递 response 文本
            try:
                self._log('emitting chat_response signal')
                self.chat_response.emit(resp)
            except Exception as e:
                self._log(f'emit failed: {e}, using QTimer fallback')
                QTimer.singleShot(0, lambda: self._show_chat_dialog(resp))

        t = threading.Thread(target=_job, daemon=True)
        t.start()

    def _prompt_and_start_chat(self):
        """Open a small input dialog to let the user type a prompt, then start chat."""
        try:
            from PyQt5.QtWidgets import QInputDialog
            text, ok = QInputDialog.getText(self, '对话', '请输入:', text='')
            if ok and text and text.strip():
                prompt = text.strip()
                self._log(f'user prompt entered: {prompt}')
                self._start_chat(prompt)
        except Exception as e:
            self._log(f'_prompt_and_start_chat failed: {e}')

    def _show_chat_dialog(self, resp: str, auto_close_ms: int = None):
        """Delegate to chat_ui.show_chat_dialog to keep UI code modular.

        The wrapper keeps the original signature for compatibility with
        signal connections and callers in the project.
        """
        try:
            # lazy import to avoid adding module-level GUI dependency
            from chat_ui import show_chat_dialog
            show_chat_dialog(self, resp, auto_close_ms=auto_close_ms)
        except Exception as e:
            # fallback: log and no-op so the pet still runs
            try:
                self._log(f'_show_chat_dialog delegation failed: {e}')
            except Exception:
                pass
        return

    def _get_speed_for_path(self, path):
        # prefer config.SPEEDS if present, otherwise fall back to loaded speed map
        try:
            speed_map = getattr(config, 'SPEEDS', None) or self._speed_map
        except Exception:
            speed_map = self._speed_map
        return utils.get_speed_for_path(path, speed_map, self.special_action_files, default=config.DEFAULT_MOVIE_SPEED)

    def _load_movie(self, path):
        mv = QMovie(path)
        mv.setCacheMode(QMovie.CacheAll)
        mv.setScaledSize(QSize(self.w, self.h))
        try:
            speed = self._get_speed_for_path(path)
            mv.setSpeed(int(speed))
        except Exception:
            mv.setSpeed(config.DEFAULT_MOVIE_SPEED)
        self.setMovie(mv)
        self.movie = mv
        self._movie_path = path
        mv.start()
        return True

    def _switch_action(self):
    # 保留的占位方法：设计上可以用于在不同动作之间切换或实现更复杂的动作调度逻辑。
    # 当前项目中没有使用该 hook，但保留以便未来扩展或向后兼容调用。
        return

    def _get_gif_duration(self, path):
        """尝试返回给定 GIF 的估算总时长（毫秒）。

        优先调用 utils.get_gif_duration，如果该函数由于依赖缺失或其他原因失败，
        则返回一个合理的默认时长以保证调用方可以继续安排后续动作。
        """
        try:
            return utils.get_gif_duration(path)
        except Exception:
            # 如果 utils 无法估算，则回退到一个安全的最小时长
            return max(config.MIN_RANDOM_DURATION, 3000)

    def _start_random_play(self):
        if getattr(self, '_special_active', None):
            return
        if not getattr(self, 'random_paths', None):
            return
        path = random.choice(self.random_paths)
        self._log(f"_start_random_play selected {path}")
        self._current_random_path = path
        if getattr(self, 'movie', None):
            try:
                self.movie.stop()
            except Exception:
                pass
        ok = self._load_movie(path)
        if not ok:
            QTimer.singleShot(3000, self._start_random_play)
            return
        duration = random.randint(config.MIN_RANDOM_DURATION, config.MAX_RANDOM_DURATION)
        self._log(f"_start_random_play playing {path} duration={duration}ms")
        if hasattr(self, '_auto_timer'):
            if self._auto_timer.isActive():
                self._auto_timer.stop()
            self._auto_timer.start(duration)
            self._log(f"_start_random_play scheduled next in {duration}ms")
        else:
            QTimer.singleShot(duration, self._start_random_play)

    def _play_random_once_during_doing(self):
        if not getattr(self, '_doing_active', False):
            return
        if not getattr(self, 'random_paths', None):
            return
        path = random.choice(self.random_paths)
        self._log(f"doing->play_random_once {path}")
        if getattr(self, 'movie', None):
            try:
                self.movie.stop()
            except Exception:
                pass
        ok = self._load_movie(path)
        if not ok:
            QTimer.singleShot(config.MIN_RANDOM_DURATION, self._play_random_once_during_doing)
            return
        dur = random.randint(config.MIN_RANDOM_DURATION, config.MAX_RANDOM_DURATION)
        self._log(f"doing temp random play {path} duration={dur}ms")

        def _end_temp():
            if getattr(self, '_doing_path', None):
                self._load_movie(self._doing_path)
            interval = random.randint(config.DOING_RANDOM_MIN, config.DOING_RANDOM_MAX)
            self._doing_random_timer.start(interval)
            self._log(f"done temp random, next in {interval}ms")

        QTimer.singleShot(dur, _end_temp)

    def _play_intro(self, path):
        if not path or not os.path.exists(path):
            self._log('intro not found, skipping')
            self._intro_played = True
            if getattr(self, 'random_paths', None):
                QTimer.singleShot(0, self._start_random_play)
            return
        if hasattr(self, '_auto_timer') and self._auto_timer.isActive():
            self._auto_timer.stop()
        self._log(f"intro start {path}")
        ok = self._load_movie(path)
        if not ok:
            self._log('intro load failed')
            self._intro_played = True
            if getattr(self, 'random_paths', None):
                QTimer.singleShot(0, self._start_random_play)
            return
        self._intro_played = True
        if hasattr(self, 'timer') and self.timer.isActive():
            self.timer.stop()
        try:
            dur = self._get_gif_duration(path)
        except Exception:
            dur = max(config.MIN_RANDOM_DURATION, 3000)

        def _after_intro():
            self._log(f"intro finished {path}")
            self._special_active = None
            if getattr(self, '_doing_path', None):
                # after intro, start doing and wait at least DOING_RANDOM_MIN before random plays
                self._start_doing_then_delay(self._doing_path, config.DOING_RANDOM_MIN)
                return
            if getattr(self, 'random_paths', None):
                self._log('intro -> starting random play')
                self._start_random_play()
            else:
                self._revert_to_auto()

        QTimer.singleShot(dur, _after_intro)

    def _start_doing_then_delay(self, path, delay_ms):
        if not path or not os.path.exists(path):
            if getattr(self, 'random_paths', None):
                QTimer.singleShot(0, self._start_random_play)
            return
        if hasattr(self, '_auto_timer') and self._auto_timer.isActive():
            self._auto_timer.stop()
        self._log(f"doing start {path} delay={delay_ms}")
        ok = self._load_movie(path)
        if not ok:
            self._log('doing load failed')
            if getattr(self, 'random_paths', None):
                QTimer.singleShot(0, self._start_random_play)
            return
        self._doing_active = True
        try:
            self._doing_end_time = int(time.time() * 1000) + int(delay_ms)
        except Exception:
            self._doing_end_time = 0
        if self._doing_random_timer.isActive():
            self._doing_random_timer.stop()
        self._doing_random_timer.start(delay_ms)

    def _perform_special_action(self, name, duration=3000):
        path = self.special_action_files.get(name)
        if not path or not os.path.exists(path):
            return False
        self._log(f"perform_special_action {name} duration={duration}")
        if hasattr(self, '_auto_timer') and self._auto_timer.isActive():
            self._auto_timer.stop()
        self._prev_path = getattr(self, '_movie_path', None) or getattr(self, '_current_random_path', None)
        if hasattr(self, 'action_timer') and self.action_timer.isActive():
            self.action_timer.stop()
        if self.movie:
            try:
                self.movie.stop()
            except Exception:
                pass
        ok = self._load_movie(path)
        if not ok:
            return False
        self._special_active = name
        if duration is not None:
            if hasattr(self, '_revert_timer') and self._revert_timer.isActive():
                self._revert_timer.stop()
            self._revert_timer.start(duration)
        return True

    def _revert_to_auto(self):
        # 尝试从特殊动作或 doing 状态恢复到自动播放状态。
        restored = False
        self._log('revert_to_auto called')
        now_ms = int(time.time() * 1000)

        # 优先检查如果正在 doing 且还未到结束时间，则恢复 doing 动画
        if getattr(self, '_doing_path', None) and getattr(self, '_doing_end_time', 0) and now_ms < getattr(self, '_doing_end_time', 0):
            if self._load_movie(self._doing_path):
                restored = True

        # 如果没有 restored，尝试恢复上一个路径（_prev_path），通常是被临时 action 覆盖前的路径
        prev = getattr(self, '_prev_path', None)
        if not restored and prev and os.path.exists(prev):
            if self._load_movie(prev):
                restored = True

        # 再次尝试恢复最近的随机播放路径
        if not restored:
            cur = getattr(self, '_current_random_path', None)
            if cur and os.path.exists(cur) and self._load_movie(cur):
                restored = True

        # 如果仍没有恢复到任何 movie，则回退到自绘静态帧并启动帧动画
        if not restored:
            self.movie = None
            self.frames = self._build_frames(self.w, self.h)
            self.frame_index = 0
            self.setPixmap(self.frames[0])
            if hasattr(self, 'timer'):
                self.timer.start(config.DEFAULT_FRAME_INTERVAL)

        # 清除特殊动作标志
        self._special_active = None

        # 如果存在随机池，则安排一次随机播放（延迟为 MIN_RANDOM_DURATION..MAX_RANDOM_DURATION）
        if getattr(self, 'random_paths', None):
            if hasattr(self, '_auto_timer'):
                if self._auto_timer.isActive():
                    self._auto_timer.stop()
                # 确保 timeout 只连接一次（connect 多次会重复触发），这里采取尽量幂等的连接
                self._auto_timer.timeout.connect(self._start_random_play)
                self._auto_timer.start(random.randint(config.MIN_RANDOM_DURATION, config.MAX_RANDOM_DURATION))
            else:
                QTimer.singleShot(random.randint(config.MIN_RANDOM_DURATION, config.MAX_RANDOM_DURATION), self._start_random_play)

    def _next_frame(self):
    # 轮询本地静态帧（当没有 movie 可播放时使用）
        self.frame_index = (self.frame_index + 1) % len(self.frames)
        self.setPixmap(self.frames[self.frame_index])

    def mousePressEvent(self, event):
        # 鼠标按下处理：记录按下位置，标记为按下但尚未拖拽
        if event.button() == Qt.LeftButton:
            self._pressed = True
            self._press_pos = event.pos()
            self._dragging = False
            self.offset = event.pos()
            self._log('mousePressEvent')

    def mouseMoveEvent(self, event):
        # 鼠标移动处理：如果左键按住且尚未进入拖拽状态则开始拖拽并触发 drag 动作
        if event.buttons() & Qt.LeftButton:
            if not self._dragging:
                self._dragging = True
                # 拖拽时播放 drag 动画，duration=None 表示持续到释放
                self._perform_special_action('drag', duration=None)
                self._log('mouseMoveEvent drag start')
            # 移动窗口到鼠标全局位置减去按下时的偏移，保持光标在相对位置
            self.move(self.mapToGlobal(event.pos() - self.offset))

    def mouseReleaseEvent(self, event):
        # 鼠标释放：如果没有拖拽则视为点击（触发 click 动作），否则在拖拽结束后恢复到之前的 doing 或 revert
        if event.button() == Qt.LeftButton:
            if self._pressed and not self._dragging:
                self._perform_special_action('click', duration=2000)
                self._log('mouseReleaseEvent click')
            if self._dragging:
                if getattr(self, '_doing_active', False) and getattr(self, '_doing_path', None):
                    # 如果之前处于 doing 状态，尝试恢复 doing 动画
                    self._log('mouseReleaseEvent drag release -> restore doing')
                    if not self._load_movie(self._doing_path):
                        # 恢复失败则 fallback 到自动行为
                        self._revert_to_auto()
                else:
                    self._log('mouseReleaseEvent drag release -> revert')
                    self._revert_to_auto()
        # 重置按下与拖拽标志
        self._pressed = False
        self._press_pos = None
        self._dragging = False

    def show_context_menu(self, pos):
        # 右键菜单：包含聊天、清空记忆、喂食和退出等操作
        menu = QMenu()
        # 聊天菜单项
        chat_act = QAction("跟我聊天", self)
        chat_act.triggered.connect(lambda: (self._log('context menu chat triggered'), self._prompt_and_start_chat()))
        menu.addAction(chat_act)
        # 清空聊天记忆（调用 chat_client 提供的 clear_history）
        clear_act = QAction('记忆消除器', self)
        def _clear_history():
            try:
                chat_client.clear_history()
                self._log('chat history cleared')
            except Exception as e:
                self._log(f'clear history failed: {e}')
        clear_act.triggered.connect(_clear_history)
        menu.addAction(clear_act)
        menu.addSeparator()
        # 喂食动作（播放 eat 动画若存在）
        feed_act = QAction('喂食', self)
        feed_act.triggered.connect(lambda: self._perform_special_action('eat', duration=3500))
        menu.addAction(feed_act)
        menu.addSeparator()
        # 退出菜单项
        quit_act = QAction('退出', self)
        quit_act.triggered.connect(QApplication.instance().quit)
        menu.addAction(quit_act)
        # 在点击位置弹出菜单（将局部坐标转换为全局）
        menu.exec_(self.mapToGlobal(pos))

