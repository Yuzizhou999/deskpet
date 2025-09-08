# DeskBaby 桌宠

一个轻量的 Windows 桌面宠物样例，集成了对话（可接入 Gemini / google-genai）和本地会话记忆。

## 快速开始

1. 安装依赖（建议在虚拟环境或 conda 环境中）：

```powershell
pip install -r requirements.txt
```

2. 配置（可选）：

- 若使用 Gemini（google-genai），请设置环境变量 `GEMINI_API_KEY`：

```powershell
setx GEMINI_API_KEY "your_key_here"
```

3. 运行程序：

```powershell
& D:/Anaconda/envs/learning/python.exe e:/project/deskpet/main.py
```

或者在激活的虚拟环境中直接：

```powershell
python main.py
```

程序启动后会在托盘显示图标，右键可打开聊天、清空历史等操作；与桌宠交互时会显示简短的聊天气泡。

## 配置项（在 `config.py` 中）

- `CHAT_HISTORY_MAX_ITEMS` (int)：保留的历史条数，默认 12。
- `CHAT_SYSTEM_PROMPT` (str|None)：可选系统提示，会附加到上下文首位。
- `CHAT_AUTO_CLOSE_MS` (int)：气泡自动关闭时间（毫秒），默认 5000。
- `CHAT_FONT_SIZE` (int)：聊天气泡字体大小（px）。
- `CHAT_MAX_WIDTH` (int)：聊天气泡最大宽度（px）。

你可以直接在 `config.py` 中修改这些值以调整行为与外观。

## 聊天历史

- 会话历史保存在项目根目录的 `chat_history.json`，格式为简单的消息数组（时间、角色、内容）。
- 若需要清空本地历史，可以删除该文件或使用托盘菜单里的“清空对话记忆”功能。

## 打包为 Windows 可执行文件

仓库提供了 `build_exe.ps1`（示例打包脚本），基本步骤：

1. 激活你的 Python 环境（例如 conda）：

```powershell
conda activate learning
```

2. 运行打包脚本：

```powershell
.\build_exe.ps1
```

常见自定义（如果你想使用 pyinstaller 直接定制）：

```powershell
pyinstaller --onefile --windowed --add-data "image;image" --icon icon.ico --name DeskBaby main.py
```

注意：
- `google-genai`（或其它大型可选库）可能会显著增加打包体积，且需要在运行时能获取 API Key。建议在 `chat_client.py` 中使用延迟导入以减少打包时的隐含依赖（本仓库已这样做）。

## 常见问题与排障

- 如果遇到与 `google-genai` 相关的错误：
   - 确认已 `pip install google-genai`。
   - 确认环境变量 `GEMINI_API_KEY` 已正确设置并在当前会话可见。

- 如果程序无法创建或写入 `chat_history.json` / `pet.log`：
   - 检查运行目录的写权限；若以系统任务计划方式运行，请使用绝对路径或将工作目录切换到项目目录。

- 打包后程序未显示图像或资源：
   - 确认在 PyInstaller 命令中使用 `--add-data` 将 `image` 目录包含进了打包文件，并在运行时代码使用相对路径加载。

## 开发与贡献

- 代码结构简洁，欢迎提 PR 或 Issue。
- 若你要扩展模型后端（例如接入 OpenAI、Anthropic 等），请在 `chat_client.py` 中添加新的实现并保持接口兼容。
