"""聊天 UI 辅助模块（卡通对话气泡）。

该模块将聊天气泡的绘制、布局、动画单独抽离，以便 `pet.py` 仅负责行为逻辑。
设计要点：
- 局部导入 Qt 相关类，避免模块导入时就触发大量 GUI 依赖（便于在无 GUI 环境进行静态检查）
- 使用自定义绘制的 `BubbleWidget` 提供圆角与尾巴（对齐到宠物）
- 使用 QPropertyAnimation 对几何与 windowOpacity 做入场/退场动画
"""

from typing import Optional
import config
from PyQt5.QtCore import Qt


def show_chat_dialog(parent, resp: str, auto_close_ms: Optional[int] = None):
    """在 `parent` 附近显示一个卡通气泡对话框。

    参数说明：
    - parent: 期望为 `DesktopPet` 的实例，需提供 `_log`, mapToGlobal, size 等方法。
    - resp: 要显示的文本（函数内部会转为 str）。
    - auto_close_ms: 自动关闭毫秒数，None 时使用 `config.CHAT_AUTO_CLOSE_MS`。
    """
    parent._log('_show_chat_dialog (delegated) called')

    # 局部导入 Qt 控件，以减少模块导入开销
    from PyQt5.QtWidgets import (
        QDialog, QVBoxLayout, QPushButton, QWidget, QHBoxLayout,
        QSizePolicy, QGraphicsDropShadowEffect, QLabel, QApplication
    )
    from PyQt5.QtCore import QRect, QRectF, QPoint, QTimer
    from PyQt5.QtGui import QPainterPath, QPainter, QColor, QPolygon, QFontMetrics, QFont
    from PyQt5.QtCore import QPropertyAnimation, QParallelAnimationGroup, QEasingCurve

    # 创建无边框、置顶且在关闭时自动删除的对话框
    dlg = QDialog(parent, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
    dlg.setAttribute(Qt.WA_TranslucentBackground, True)
    dlg.setAttribute(Qt.WA_DeleteOnClose, True)

    # 自定义的气泡绘制控件，绘制圆角矩形与尾巴，并允许设置尾巴在左侧或右侧
    class BubbleWidget(QWidget):
        def __init__(self, parent=None, bg_color=QColor('#FFF59D'), text_color=QColor('#3b2f1b'), accent_color=QColor('#D35400')):
            super().__init__(parent)
            self._bg = bg_color
            self._text_color = text_color
            self._accent = accent_color
            self._tail_on_left = True

        def set_tail_left(self, yes: bool):
            self._tail_on_left = bool(yes)
            self.update()

        def paintEvent(self, event):
            r = self.rect()
            painter = QPainter(self)
            painter.setRenderHint(QPainter.Antialiasing)

            radius = 12.0
            # 根据尾巴方向调整圆角矩形的绘制区域，留出尾巴空间
            if self._tail_on_left:
                rect = r.adjusted(8, 4, 0, -4)
            else:
                rect = r.adjusted(0, 4, -8, -4)

            path = QPainterPath()
            path.addRoundedRect(QRectF(rect), radius, radius)
            painter.fillPath(path, self._bg)

            # 使用强调色描边以增强卡通风格
            pen = painter.pen()
            try:
                pen_color = QColor(self._accent) if not isinstance(self._accent, QColor) else self._accent
            except Exception:
                pen_color = QColor(120, 80, 0)
            pen_color.setAlpha(200)
            pen.setColor(pen_color)
            pen.setWidth(2)
            painter.setPen(pen)
            painter.drawPath(path)

            # 绘制尾巴（一个三角形），尽量放置在气泡中部附近
            mid_y = rect.top() + min(max(24, rect.height() // 3), rect.height() - 24)
            if self._tail_on_left:
                poly = QPolygon([QPoint(rect.left() - 2, mid_y), QPoint(rect.left() + 10, mid_y - 10), QPoint(rect.left() + 10, mid_y + 10)])
            else:
                poly = QPolygon([QPoint(rect.right() + 2, mid_y), QPoint(rect.right() - 10, mid_y - 10), QPoint(rect.right() - 10, mid_y + 10)])
            painter.setBrush(self._bg)
            painter.setPen(Qt.NoPen)
            painter.drawPolygon(poly)

    # 从配置中读取配色，否则使用默认色值
    pet_colors = getattr(config, 'CHAT_BUBBLE_COLORS', None)
    if isinstance(pet_colors, dict):
        bg = QColor(pet_colors.get('bg', '#FFF59D'))
        text_col = QColor(pet_colors.get('text', '#3b2f1b'))
        accent = QColor(pet_colors.get('accent', '#D35400'))
    else:
        bg = QColor('#FFF59D')
        text_col = QColor('#3b2f1b')
        accent = QColor('#D35400')

    # 构建 UI 布局：气泡内用 QLabel 显示文字并提供一个关闭按钮
    bubble = BubbleWidget(dlg, bg_color=bg, text_color=text_col, accent_color=accent)
    bubble_layout = QVBoxLayout(bubble)
    bubble_layout.setContentsMargins(12, 10, 12, 10)
    bubble_layout.setSpacing(6)

    text = QLabel()
    text.setTextInteractionFlags(Qt.TextSelectableByMouse)
    text.setWordWrap(True)
    text.setText(str(resp))
    text.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)
    font_size = int(getattr(config, 'CHAT_FONT_SIZE', 12))
    text.setStyleSheet(f"background: transparent; color: {text_col.name()}; font-family: 'Comic Sans MS','Microsoft YaHei',Arial; font-size: {font_size}px; padding:0; margin:0;")

    bubble_layout.addWidget(text)

    # 添加阴影以增强浮起效果
    shadow = QGraphicsDropShadowEffect(bubble)
    shadow.setBlurRadius(18)
    shadow.setOffset(0, 6)
    shadow.setColor(QColor(0, 0, 0, 90))
    bubble.setGraphicsEffect(shadow)

    dlg_layout = QVBoxLayout(dlg)
    dlg_layout.setContentsMargins(0, 0, 0, 0)
    dlg_layout.addWidget(bubble)

    # 自动计算内容区域大小，优先使用字体度量获得更精确的换行高度
    try:
        max_content_width = int(getattr(config, 'CHAT_MAX_WIDTH', 360))
    except Exception:
        max_content_width = 360

    try:
        font = text.font()
        fm = QFontMetrics(font)
        br = fm.boundingRect(0, 0, max_content_width, 10000, Qt.TextWordWrap, str(resp))
        content_w = max(60, br.width())
        content_h = max(20, br.height())
    except Exception:
        # 回退到字符计数估算法
        content_w = min(360, max(120, len(str(resp)) * 6))
        content_h = min(400, max(24, (str(resp).count('\n') + 1) * 18))

    try:
        text.setFixedSize(content_w, content_h)
    except Exception:
        pass

    # 计算对话框总尺寸
    left_pad, top_pad, right_pad, bottom_pad = bubble_layout.getContentsMargins()
    dlg_w = content_w + left_pad + right_pad + 8
    dlg_h = content_h + top_pad + bottom_pad + 8
    try:
        dlg.setMinimumSize(0, 0)
        dlg.setMaximumSize(16777215, 16777215)
    except Exception:
        pass
    dlg.resize(dlg_w, dlg_h)

    # 将对话框安置在宠物旁边，若放不下则换到另一侧或上方
    try:
        pet_pos = parent.mapToGlobal(QPoint(0, 0))
        pet_rect = QRect(pet_pos, parent.size())
        screen = QApplication.primaryScreen()
        if screen:
            avail = screen.availableGeometry()
        else:
            avail = QRect(0, 0, 1920, 1080)

        x = pet_rect.right() + 8
        y = pet_rect.top()
        if x + dlg_w > avail.right():
            x = pet_rect.left() - dlg_w - 8
        if y + dlg_h > avail.bottom():
            y = max(avail.top() + 8, avail.bottom() - dlg_h - 8)
        if y < avail.top() + 8:
            y = avail.top() + 8

        tail_on_left = True
        try:
            tail_on_left = (x > pet_rect.left())
        except Exception:
            tail_on_left = True
        try:
            bubble.set_tail_left(tail_on_left)
        except Exception:
            pass

        dlg.move(x, y)
        parent._log(f'_show_chat_dialog moved to ({x},{y}) size={dlg_w}x{dlg_h} tail_left={tail_on_left}')
    except Exception as e:
        parent._log(f'_show_chat_dialog positioning failed: {e}')

    # 入场动画：从小缩放并淡入
    try:
        dlg.setWindowOpacity(0.0)
    except Exception:
        pass

    try:
        start_w, start_h = max(8, dlg_w // 8), max(8, dlg_h // 8)
        start_rect = QRect(x + dlg_w // 2 - start_w // 2, y + dlg_h // 2 - start_h // 2, start_w, start_h)
    except Exception:
        start_rect = QRect(x, y, max(8, dlg_w // 8), max(8, dlg_h // 8))

    target_rect = QRect(x, y, dlg_w, dlg_h)

    geom_anim = QPropertyAnimation(dlg, b"geometry")
    geom_anim.setDuration(420)
    geom_anim.setStartValue(start_rect)
    geom_anim.setEndValue(target_rect)
    geom_anim.setEasingCurve(QEasingCurve.OutBack)

    opa_anim = QPropertyAnimation(dlg, b"windowOpacity")
    opa_anim.setDuration(300)
    opa_anim.setStartValue(0.0)
    opa_anim.setEndValue(1.0)
    opa_anim.setEasingCurve(QEasingCurve.InOutQuad)

    group = QParallelAnimationGroup(dlg)
    group.addAnimation(geom_anim)
    group.addAnimation(opa_anim)
    try:
        # 保持对动画对象的引用以防被 GC 导致动画提前停止
        dlg._anim_group = group
        dlg._geom_anim = geom_anim
        dlg._opa_anim = opa_anim
        group.finished.connect(lambda: setattr(dlg, '_anim_group', None))
    except Exception:
        pass

    def start_close():
        """启动退场动画并在结束后关闭对话框。"""
        try:
            if getattr(dlg, '_close_anim_group', None):
                return
            cur_geom = dlg.geometry()
            cw, ch = max(8, cur_geom.width() // 8), max(8, cur_geom.height() // 8)
            end_rect = QRect(cur_geom.center().x() - cw // 2, cur_geom.center().y() - ch // 2, cw, ch)

            close_geom = QPropertyAnimation(dlg, b"geometry")
            close_geom.setDuration(280)
            close_geom.setStartValue(cur_geom)
            close_geom.setEndValue(end_rect)
            close_geom.setEasingCurve(QEasingCurve.InBack)

            close_opa = QPropertyAnimation(dlg, b"windowOpacity")
            close_opa.setDuration(220)
            close_opa.setStartValue(dlg.windowOpacity())
            close_opa.setEndValue(0.0)
            close_opa.setEasingCurve(QEasingCurve.InOutQuad)

            close_group = QParallelAnimationGroup(dlg)
            close_group.addAnimation(close_geom)
            close_group.addAnimation(close_opa)
            dlg._close_anim_group = close_group

            def _on_finished():
                try:
                    dlg._close_anim_group = None
                except Exception:
                    pass
                try:
                    dlg.close()
                except Exception:
                    try:
                        dlg.hide()
                    except Exception:
                        pass

            close_group.finished.connect(_on_finished)
            close_group.start()
        except Exception:
            try:
                dlg.close()
            except Exception:
                try:
                    dlg.hide()
                except Exception:
                    pass

    # 关闭按钮已移除，不再连接到 start_close

    dlg.setGeometry(start_rect)
    dlg.show()
    dlg.raise_()
    dlg.activateWindow()
    group.start()

    if auto_close_ms is None:
        auto_close_ms = int(getattr(config, 'CHAT_AUTO_CLOSE_MS', 5000))
    parent._log(f'showing styled non-modal dialog; will auto-close in {auto_close_ms}ms')
    QTimer.singleShot(auto_close_ms, start_close)

