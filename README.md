# 轻影截图打码专家

一个轻量的 Windows 图片编辑器，适合截图后快速打码、标注、裁剪。

**主要功能**：区域打码（可调大小）、红笔自由标记、图片裁剪、滚轮缩放与拖拽平移、剪贴板粘贴/复制、Delete 键清除图片、Ctrl+Z 撤销操作。

---

## 下载安装

### 方式一：直接下载可执行程序（推荐，无需安装 Python）

前往 **[Releases](https://github.com/darkmatter141601/light-image-editor/releases)** 页面，在最新版本的 `Assets` 区域下载对应文件：

| 系统 | 下载文件 | 使用方法 | 验证状态 |
| --- | --- | --- | --- |
| Windows 64 位 | `LightImageEditor-windows-x64.exe` | 双击即可运行 | ✅ 已实测 |
| macOS | `LightImageEditor-macos.zip` | 解压后双击 `.app` | ⚠️ 未实测 |

> **macOS 用户请注意**：macOS 版本由 GitHub Actions 的 Mac 机器自动构建，**未经真实 Mac 设备测试，也未做代码签名与公证**。首次打开可能被系统拦截，请任选一种方式放行：
> - 右键点击 `.app` → 选择「打开」→ 在弹窗中再点「打开」
> - 在终端执行以下命令后再双击打开：
>   ```bash
>   xattr -cr ~/Downloads/LightImageEditor.app
>   ```
> 如果仍然无法运行，建议改用「方式二：从源码运行」，macOS 下源码运行是最稳妥的路径。

#### Windows 版首次运行说明

下载得到的 `LightImageEditor-windows-x64.exe` 是一个**自包含的单文件程序**，无需安装、无需解压、无需单独装 Python，双击即可运行。

**1. 首次启动出现「Windows 已保护你的电脑」蓝屏提示**

这是 Windows 对所有**未数字签名程序**的统一提示，与软件本身无关，属于正常现象：

- 点击提示框左下角的 **「更多信息」**
- 再点击 **「仍要运行」**

同一台电脑上以后再次运行该文件，不会再出现此提示。

**2. 创建桌面快捷方式**

右键点击 `LightImageEditor-windows-x64.exe` → **发送到** → **桌面快捷方式**（Windows 11 需先点「显示更多选项」）。快捷方式会自动带上程序内嵌的图标。

**3. 运行环境要求**

| 系统 | 是否支持 |
| --- | --- |
| Windows 10 / 11（64 位） | ✅ 支持 |
| Windows 7 / 8 | ❌ 不支持，请改用「方式二：从源码运行」 |
| 32 位 Windows | ❌ 不支持 |
| ARM 版 Windows | ⚠️ 不保证，可能需系统转译 |

若运行后无反应，通常是杀毒软件拦截（360、火绒等会静默处理未签名程序），请到杀毒软件的「隔离区 / 信任区」中恢复该文件并添加信任。

### 方式二：从源码运行（适合开发者）

需要 **Windows / macOS** 与 **Python 3.8+**（[下载地址](https://www.python.org/downloads/)）。

> 安装 Python 时，Windows 用户请务必勾选 **"Add Python to PATH"**。

**第一步：获取项目**

```bash
git clone https://github.com/darkmatter141601/light-image-editor.git
cd light-image-editor
```

也可在项目页面点击绿色 **`Code`** 按钮 → **`Download ZIP`** 后解压。

**第二步：安装依赖**

```bash
pip install -r requirements.txt
```

下载缓慢时可使用国内镜像：

```bash
pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
```

**第三步：启动**

- Windows：双击 `启动.bat`（不弹出命令行窗口）
- 任意系统：`python image_editor.py`

### 方式三：自行打包可执行文件

```bash
pip install pyqt5 pyinstaller
pyinstaller build.spec
```

产物位于 `dist/` 目录。也可推送 `v*` 格式的标签（例如 `v1.0.1`），由 GitHub Actions 自动构建 Windows 与 macOS 版本并发布到 Releases。

> 注意：Release 资产的文件名必须使用纯英文，否则 GitHub 上传时会丢弃中文字符。

---

## 使用说明

### 加载图片

- **方法 1**：文件菜单 → 打开图片
- **方法 2**：直接从文件夹**拖拽图片到软件窗口**
- **方法 3**：按 `Ctrl+V` 从剪贴板粘贴图片

### 打码

1. 点击左侧 **Blur** 工具
2. 用滑块调整光标大小（5–100px）
3. 在图片上拖拽绘制黑色矩形覆盖区域

### 红色标记

1. 点击左侧 **Red Marker** 工具
2. 用滑块调整线条粗细
3. 在图片上按住鼠标左键随意拖拽，如同用红笔在纸上写字

### 裁剪

1. 点击左侧 **Crop** 工具
2. 按住鼠标左键拖拽，绘制绿色裁剪框
3. 松开鼠标后弹出确认提示：
   - 点击 **是**：保留框内部分，框外部分舍弃
   - 点击 **否**：取消本次裁剪，撤销框选
4. 裁剪后可用 `Ctrl+Z` 撤销

### 缩放与平移

- 鼠标悬停在图片上，**滚动滚轮**以光标位置为中心缩放
- 点击 **+ / -** 按钮，或按键盘 `+` / `-` 键
- 点击 **重置** 或按 `0` 键恢复 100%
- 放大后可按住左键拖拽移动图片；放大时超出窗口的部分自动裁剪显示

### 常用快捷键

| 快捷键 | 功能 |
| --- | --- |
| `Ctrl+C` | 复制编辑后的图片到剪贴板 |
| `Ctrl+V` | 从剪贴板粘贴图片 |
| `Ctrl+Z` | 撤销上一步编辑（最多 30 步） |
| `Delete` / `Backspace` | 清除当前图片 |
| `+` / `-` / `0` | 放大 / 缩小 / 重置缩放 |
| `Esc` | 切回选择工具 |

**保存**：文件菜单 → 保存

---

## 项目结构

```
light-image-editor/
├── image_editor.py              # 主程序
├── requirements.txt             # Python 依赖
├── 启动.bat                     # Windows 启动脚本
├── build.spec                   # PyInstaller 打包配置
├── app_icon.ico                 # 应用图标
├── .github/workflows/
│   └── build-release.yml        # 自动构建 Windows / macOS 版本
└── README.md
```

## 常见问题

**双击 `启动.bat` 一闪而过？**

说明未检测到 Python。请确认已安装 Python 3.8+ 并在安装时勾选了 "Add Python to PATH"，可在命令行输入 `python --version` 验证。若不想装 Python，请改用 Releases 中的 exe 版本。

**提示 `No module named 'PyQt5'`？**

依赖未安装，请在项目目录执行 `pip install -r requirements.txt`。

**Windows 上 exe 被 SmartScreen 拦截？**

这是未签名程序的常见提示，并非软件有问题。点击「更多信息」→「仍要运行」即可，同一台电脑上只需操作一次。

**双击 exe 没有任何反应？**

多半是杀毒软件静默拦截了未签名程序。请打开杀毒软件（360、火绒、Windows Defender 等）的「隔离区」或「保护历史记录」，找到该文件并选择「恢复」+「添加信任」。

**exe 能在 Windows 7 上运行吗？**

不能。打包工具 PyInstaller 6.x 要求 Windows 10 及以上。Windows 7 / 8 用户请改用「方式二：从源码运行」。

**窗口图标不显示？**

源码运行时请确保 `app_icon.ico` 与 `image_editor.py` 在同一目录下。
