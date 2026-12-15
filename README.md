# 轻影截图打码专家

一个轻量的 Windows 图片编辑器，适合截图后快速打码、标注、裁剪。

**主要功能**：区域打码（可调大小）、红笔自由标记、图片裁剪、滚轮缩放与拖拽平移、剪贴板粘贴/复制、Delete 键清除图片、Ctrl+Z 撤销操作。

---

## 安装与运行

### 环境要求

- **Windows** 10 或更高版本
- **Python 3.8+**（[下载地址](https://www.python.org/downloads/)）

> 安装 Python 时，请务必勾选 **"Add Python to PATH"**，否则脚本找不到 Python。

### 第一步：获取项目

**方式 A：直接下载（推荐给普通用户）**

1. 打开本项目页面，点击绿色的 **`Code`** 按钮
2. 选择 **`Download ZIP`**
3. 解压到任意文件夹（例如 `D:\Tools\light-image-editor`）

**方式 B：使用 Git**

```bash
git clone https://github.com/darkmatter141601/light-image-editor.git
cd light-image-editor
```

### 第二步：安装依赖

打开命令行（在项目文件夹空白处按住 `Shift` 右键 → "在此处打开 PowerShell 窗口"），执行：

```bash
pip install -r requirements.txt
```

如果下载缓慢，可使用国内镜像：

```bash
pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
```

### 第三步：启动

**双击 `启动.bat`** 即可运行，不会弹出黑色命令行窗口。

也可以用命令行启动：

```bash
python image_editor.py
```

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
├── image_editor.py          # 主程序
├── requirements.txt         # Python 依赖
├── 启动.bat                 # Windows 启动脚本
├── app_icon.ico             # 应用图标
└── README.md
```

## 常见问题

**双击 `启动.bat` 一闪而过？**

说明未检测到 Python。请确认已安装 Python 3.8+ 并在安装时勾选了 "Add Python to PATH"，可在命令行输入 `python --version` 验证。

**提示 `No module named 'PyQt5'`？**

依赖未安装，请在项目目录执行 `pip install -r requirements.txt`。

**窗口图标不显示？**

请确保 `app_icon.ico` 与 `image_editor.py` 在同一目录下。
