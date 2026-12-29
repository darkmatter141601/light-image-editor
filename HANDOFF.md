# 任务交接文档 (HANDOFF.md)

## 目标与当前状态
- **项目**：轻影截图打码专家（PyQt5 单文件应用）
- **当前功能**：录屏转GIF、矩形标记、画笔粗细数字输入框已全部完成并已推送 GitHub（最新提交 `512f7eb`）
- **画质参数（已调优到用户满意）**：1440px 宽 / BILINEAR 缩放 / 8 FPS / 128色量化 / 上限60s
- **保存路径**：支持手动设置（工具栏"保存路径：xxx"按钮），持久化到 QSettings；首次使用回退到桌面"录屏"文件夹（自动探测 OneDrive/自定义桌面重定向）
- **鼠标指针合成**：新增 ctypes 模块 `_grab_system_cursor_rgba()`，录制时把系统箭头光标画到每帧上，录屏效果与人眼一致（已修复白色矩形问题）
- **指示器擦除**：RecordingIndicator 固定在屏幕右上角，每帧用相邻像素延伸填充擦除其在 GIF 中的重叠区域，录制时肉眼可见但 GIF 中完全不可见
- **录制体验优化**：GIF编码进度条、移除成功提示弹窗

## 核心文件
- 主程序：[image_editor.py](image_editor.py)（单文件，约1370行）
- 远程仓库：https://github.com/darkmatter141601/light-image-editor.git

## 编辑工具一览（ImageDisplayWidget）
| 工具 | 行为 | 关键方法 |
|------|------|---------|
| select | 左键平移画布 | mousePressEvent is_panning |
| blur | 框选→黑色填充打码 | apply_blur() |
| pen | 自由画笔 | apply_pen_lines() |
| rect | **新增**：拖动框选→在图上画规则矩形边框（不填充），颜色/粗细复用画笔设置 | apply_rect_frame() |
| crop | 框选裁剪 | apply_crop() |

rect 实现要点：painted_items 里临时项 type="rect_preview"（虚线预览），松手后映射到图像坐标、intersected 限制范围、QPen SolidLine + MiterJoin 画到 current_image，先 save_history() 支持 Ctrl+Z。

## 录屏转GIF 架构（关键类与方法）
| 组件 | 位置/说明 |
|------|-----------|
| `start_record_gif()` | 主窗口方法，点击按钮入口：**无条件隐藏主窗口**→延迟400ms→截图框选 |
| `_show_recording_selection()` | 截取整个虚拟桌面作背景，创建 RecordingOverlay |
| `RecordingOverlay` | 纯框选控件（截图背景+暗色遮罩），松手后关闭并回调 `_on_recording_region_selected(rect)`，rect 为虚拟桌面坐标 |
| `_begin_recording_session()` | 启动录制：显示 indicator + 绿色边框窗、注册全局 Esc（QShortcut ApplicationShortcut）、QTimer 每125ms抓帧 |
| `_rec_capture_frame()` | 主线程 grabWindow → **合成鼠标指针**（`_grab_system_cursor_rgba()` + `alpha_composite`）→ `GifEncodeThread.pixmap_to_pil()` 立即转 PIL（QPixmap不可跨线程） |
| `GifEncodeThread` | QThread 后台编码：BILINEAR缩放到≤1440px + quantize(128) + PIL GIF |
| `_rec_stop_and_generate()` | 停止：清定时器/指示器/边框/快捷键，恢复主窗口，启动编码线程 |
| `_on_gif_ready()` | 保存对话框（默认目录来自 `_get_recording_save_dir()`，自动创建）→写文件→剪贴板 setUrls([QUrl.fromLocalFile]) |
| `_get_recording_save_dir()` | 读 QSettings("recording_save_dir")；未设置时按顺序探测：`~/Desktop/录屏`、`~/OneDrive/Desktop/录屏`、Shell API 真实桌面下的"录屏" |
| `set_recording_save_dir()` | 弹文件夹选择框，写入 QSettings 并更新按钮文字 |
| `RecordingIndicator` | 角落浮窗 "● REC x/60s" + "■ 停止"按钮（stop_clicked 信号） |
| `RecordingRegionBorder` | 录制区域绿色边框提示窗（鼠标穿透 WindowTransparentForInput） |

### 鼠标指针合成实现要点
- **模块级函数** `_grab_system_cursor_rgba()`（约 line 18-145）：ctypes 调用 Windows API `GetCursor` + `GetIconInfo` + `GetDIBits`，返回 `(w, h, hot_x, hot_y, rgba_bytes)`
- **AND 掩码优先**：系统箭头光标是黑白配色，AND 掩码（1bpp）直接表示形状，颜色用黑色填充
- **32bpp 回退**：先尝试 `BI_BITFIELDS` 获取彩色 XOR 数据，失败则回退到 AND 掩码（兼容非标准光标）
- **热点偏移**：`ICONINFO.xHotspot/yHotspot` 是光标左上角相对坐标，绘制位置 = `QCursor.pos() - (hot_x, hot_y)`
- **每帧合成**：`_rec_capture_frame()` 里每帧都调用一次（光标可能变化），用 `PIL.Image.alpha_composite` 叠加到帧上

## 常量位置
- `RecordingOverlay.MAX_SECONDS = 60`、`FPS = 8`
- `max_width=1440` 在 `_rec_stop_and_generate()` 内
- `quantize(colors=128)` 在 `GifEncodeThread.run()` 内

## 踩过的坑（重要，勿重蹈）
1. **QTool 窗口不能挂模态 QMessageBox** → 确认框必须挂在主窗口上
2. **QPixmap 不能跨线程** → 主线程抓帧后立即转 PIL Image
3. **PIL save() 写 BytesIO 必须传 format='GIF'**
4. **QMimeData 在 PyQt5.QtCore**（不是 QtGui）
5. **不要 thread.finished.connect(thread.deleteLater)** → 线程对象过早销毁导致事件循环崩溃；改用 `self._rec_encode_thread = thread` 持有引用
6. **子线程 DirectConnection 弹模态对话框会崩溃** → 用默认 AutoConnection（跨线程自动 Queued），回调在主线程执行
7. **主窗口隐藏时 Esc 无人接收** → 用 QShortcut(Qt.ApplicationShortcut) 全局快捷键
8. **方法曾因缩进错误归入 ImageDisplayWidget 类** → 所有录制方法必须在 ImageEditorWindow 类内
9. **ctypes GetDIBits 获取光标颜色失败** → 系统箭头光标的 XOR 位图是 1bpp（无彩色数据），`BI_BITFIELDS` 转换会返回 0；回退方案：直接用 AND 掩码作为形状来源，颜色用黑/白二值
10. **GetIconInfoExW 访问冲突** → 该 API 需要精确的缓冲区大小和 argtypes 声明，容易崩溃；改用 `GetIconInfo` + `GetDIBits` 组合更稳定

## 运行与测试
```powershell
python image_editor.py
```

## 已知待办（用户下次可能提出的修改）
- [ ] 画质进一步调整备选方案：颜色数 128→256（体积再涨一截）
- [ ] 可选增强：右键框选直接录全屏、GIF 生成进度条
