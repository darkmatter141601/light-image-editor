# 任务交接文档 (HANDOFF.md)

## 目标与当前状态
- **目标**：为"轻影截图打码专家"增加录屏转GIF功能，用于向AI大模型发送动态演示。
- **当前状态**：功能已完成并通过端到端自动化测试（框选→确认→录制→停止→编码→保存全流程跑通），已提交到 main 分支。

## 已完成
1. **工具栏按钮**："录屏转GIF"按钮（image_editor.py 约第91行）。
2. **RecordingOverlay**（纯框选控件）：全屏遮罩 + 鼠标拖拽框选，最小50x50px，Esc取消。松手后关闭自身并通知主窗口。
3. **RecordingIndicator**（轻量浮窗）：录制中显示在屏幕角落的小指示器（280x60），不遮挡录制区域，显示计时和"按Esc停止"提示。
4. **主窗口录制逻辑**（ImageEditorWindow 内）：
   - `start_record_gif()` → 创建 overlay
   - `_confirm_and_start_recording()` → overlay 关闭后弹确认框
   - `_begin_recording_session()` → 正式启动录制（隐藏主窗口、显示 indicator、启动 QTimer 抓帧）
   - `_rec_capture_frame()` → 每125ms抓一帧（QPixmap→PIL 在主线程转换）
   - `_rec_tick()` → 更新 indicator 计时，到时自动停止
   - `_rec_stop_and_generate()` → 停止录制、启动 GifEncodeThread
   - `_on_gif_ready()` → 保存文件 + 复制到剪贴板(image/gif MIME)
5. **GifEncodeThread**：QThread 后台编码，NEAREST缩放≤960px + quantize(128色) + PIL GIF编码。

## 关键参数
| 参数 | 值 | 位置 |
|------|-----|------|
| FPS | 8 | `RecordingOverlay.FPS` |
| 时长上限 | 60s | `RecordingOverlay.MAX_SECONDS` |
| 最大宽度 | 960px | `_rec_stop_and_generate()` 中 `max_width=960` |
| 颜色数 | 128 | `GifEncodeThread.run()` 中 `quantize(colors=128)` |

## 踩过的坑（重要）
1. **方法缩进错误**：录制方法曾被错误地放进 `ImageDisplayWidget` 类（缩进层级问题），导致 `hasattr(win, 'start_record_gif')` 为 False。
2. **QTool 窗口不能挂模态对话框**：`QMessageBox.question(tool_window, ...)` 会崩溃。必须在主窗口上弹。
3. **QPixmap 不能跨线程**：必须在主线程完成 QPixmap→PIL 转换。
4. **PIL save() 写 BytesIO 必须传 `format='GIF'`**。
5. **QMimeData 在 PyQt5.QtCore**（不是 QtGui）。
6. **thread.finished→deleteLater 会导致崩溃**：线程对象在 gif_ready 信号处理完毕前被销毁，事件循环访问已删除对象。解决：不连接 finished→deleteLater，用 `self._rec_encode_thread = thread` 持有引用。
7. **DirectConnection 下从子线程弹模态对话框会崩溃**：改用 AutoConnection（跨线程自动变 Queued），回调在主线程执行。

## 运行命令
```powershell
python image_editor.py
```

## 待办
- [ ] 用户实际手动操作验证（点击按钮→框选→录制→停止→查看GIF）
- [ ] 确认真实 UI 内容的 GIF 体积是否可接受（预计 10~25MB/60s）
- [ ] 如需调整画质/体积：改 FPS / MAX_SECONDS / max_width / colors 四个值

## 下一步建议
- 若体积偏大：优先降 max_width（960→800）或 colors（128→96）
- 若需支持"直接录全屏"：在 RecordingOverlay.mouseReleaseEvent 加右键分支
