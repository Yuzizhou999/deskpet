from PyQt5.QtWidgets import QApplication
from PyQt5.QtCore import Qt
import sys, os
# 程序入口：创建 QApplication、初始化 DesktopPet、展示并进入事件循环
from pet import DesktopPet


def main():
    """主函数：设置高 DPI 支持，创建桌面宠物并启动应用。

    说明：
    - 将 `Qt.AA_EnableHighDpiScaling` 设为 True 以支持高 DPI 屏幕缩放。
    - `pet.gif`（项目根目录）如果存在则作为启动动画资源传入 `DesktopPet`。
    - 程序尝试在启动时展示一个短时的聊天气泡（不会阻塞启动流程）。
    - 任何启动异常会写入 `pet.log` 并打印堆栈以便排查。
    """
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    base_dir = os.path.dirname(os.path.abspath(__file__))
    log_path = os.path.join(base_dir, "pet.log")
    try:
        # 创建 Qt 应用实例
        app = QApplication(sys.argv)
        # 当最后一个窗口关闭时保持进程运行（托盘图标可退出程序）
        app.setQuitOnLastWindowClosed(False)
        # 优先使用根目录下的 pet.gif 作为初始动画
        gif = os.path.join(base_dir, "pet.gif")
        pet = DesktopPet(gif if os.path.exists(gif) else None)
        pet.show()
        # 启动时显示一个短暂的聊天气泡（纯展示，不影响主流程）
        try:
            pet._show_chat_dialog("啊啰哈！", 7000)
        except Exception:
            # 如果展示失败，不阻塞或终止程序
            pass
        # 记录启动日志
        with open(log_path, "a", encoding="utf-8") as f:
            f.write("Started DesktopPet\n")
        # 启动事件循环
        sys.exit(app.exec_())
    except Exception:
        # 将异常写入日志以便离线分析
        import traceback
        with open(log_path, "a", encoding="utf-8") as f:
            f.write("Exception on start:\n")
            traceback.print_exc(file=f)
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
