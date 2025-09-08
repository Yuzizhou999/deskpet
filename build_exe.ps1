# PowerShell 打包脚本（Windows）

param(
    [string]$AppName = "DeskBaby",
    [string]$Entry = "main.py",
    [string]$Icon = "icon.ico"
)

Write-Host "Building $AppName from $Entry ..."

# 可选：安装依赖（取消下面两行的注释以启用）
# Write-Host "Installing requirements..."
# pip install -r requirements.txt

# 检查 PyInstaller 是否可用
try {
    pyinstaller --version > $null 2>&1
} catch {
    Write-Host "PyInstaller not found. Installing..."
    pip install pyinstaller
}

# 构建 -- 将 image 目录和可能的配置/资源一并打包
$dataArgs = @()
if (Test-Path -Path "image") {
    # PyInstaller windows 格式: "src;dest"
    $dataArgs += "image;image"
}
if (Test-Path -Path "pet.log") {
    $dataArgs += "pet.log;."
}
if (Test-Path -Path "chat_history.json") {
    $dataArgs += "chat_history.json;."
}
if (Test-Path -Path $Icon) {
    $iconArg = "--icon=$Icon"
} else {
    $iconArg = ""
}

# 构造 --add-data 参数
$addDataParams = $dataArgs | ForEach-Object { "--add-data `"$_`"" } | Out-String
$addDataParams = $addDataParams -replace "\r|\n", ' '

# PyInstaller 命令（窗口程序，单文件）
$cmd = "pyinstaller --noconfirm --onefile --windowed $iconArg $addDataParams $Entry --name $AppName"
Write-Host "Running: $cmd"
Invoke-Expression $cmd

Write-Host "Done. Dist output is in the 'dist' folder. Test the exe locally before distribution."
