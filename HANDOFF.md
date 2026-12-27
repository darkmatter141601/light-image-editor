# 任务交接文档 (HANDOFF.md)

## 目标与当前状态
- **目标**：为"轻影截图打码专家"增加录屏转GIF功能，用于向AI大模型发送动态演示。
- **当前状态**：功能已完成并提交到 main 分支（commit `669ce84`），离线编码测试通过，待用户实际运行验证。

## 已完成
1. **工具栏按钮**：新增"录屏转GIF"按钮（image_editor.py:91, 259-265）。
2. **RecordingOverlay 类**（image_editor.py:1078）：
   - 阶段一：全屏遮罩 + 鼠标拖拽框选录制区域（最小50x50px），Esc取消
   - 阶段二：显示录制HUD（计时/剩余时间/Esc提示），QTimer每125ms抓一帧
   - 松手后弹确认框询问是否隐藏主窗口，然后开始录制
   - MAX_SECONDS=60，FPS=8，到时自动停止
3. **GifEncodeThread 类**（image_editor.py:1037）：
   - QThread后台编码，避免阻塞UI
   - `pixmap_to_pil()` 静态方法：QPixmap->PIL.Image.RGBA（必须在主线程调用，QPixmap不可跨线程）
   - `run()`：NEAREST缩放到≤960px宽 + quantize(128色) + PIL GIF编码
   - 信号：`gif_ready(bytes)` / `failed(str)`，用 DirectConnection 连接
4. **主窗口集成**（image_editor.py:967-1020）：
   - `start_record_gif()`：创建并显示 RecordingOverlay
   - `_stop_recording_and_generate()`：收集帧、关闭overlay、启动编码线程
   - `_on_gif_ready()`：保存对话框 + 写文件 + 复制到剪贴板(image/gif MIME)
5. **依赖**：Pillow 13.0.0（已装，无需额外安装）

## 关键参数与决策
| 参数 | 值 | 理由 |
|------|-----|------|
| FPS | 8 | LLM识别UI操作足够，比10FPS省20%体积 |
| 最大宽度 | 960px | 文字/UI元素对模型可读，控制体积 |
| 颜色数 | 128 | 画质/体积平衡点 |
| 缩放算法 | NEAREST | 比LANCZOS快约3倍，UI截图场景差异可忽略 |
| 时长上限 | 60s | 代码只是一个常量，延长不增加复杂度 |
| 信号连接 | DirectConnection | 测试发现AutoConnection在QThread+processEvents模式下偶发丢失 |

## 性能实测（本机 Ryzen 5 4600U / 核显）
- 60s@1920x1080全分辨率：抓帧转换7s + 编码8s ≈ 15s总耗时
- 6s@1920x1080：<1s
- 60s成品体积：约1MB（纯色测试画面；真实UI内容会更大，预计10~25MB）

## 已知坑
1. **QPixmap不能跨线程**：必须在主线程完成QPixmap->PIL转换后再传给子线程。
2. **PIL save() 必须显式指定 format='GIF'**：BytesIO无扩展名，否则报KeyError。
3. **QMimeData 在 PyQt5.QtCore**，不在 QtGui（PyQt5与PyQt6位置不同）。
4. **DirectConnection**：QThread信号用默认AutoConnection在本机测试中偶发收不到，改用DirectConnection稳定。

## 运行与测试命令
```powershell
# 启动软件
python image_editor.py

# 离线编码测试（不启动GUI交互）
python test_gif_encode.py    # 6s/48帧
python test_gif_60s.py       # 60s/480帧极限
```

## 待办
- [ ] 用户实际运行 `python image_editor.py`，点击"录屏转GIF"按钮走完整流程验证
- [ ] 确认真实UI内容的GIF体积是否在可接受范围（预计10~25MB/60s）
- [ ] 如有需要，可调整 FPS/MAX_SECONDS/max_width/colors 四个常量微调画质和体积

## 下一步建议
- 若GIF体积偏大，优先降 max_width（960→800）或 colors（128→96），对LLM识别影响最小
- 若希望支持"直接录全屏不用框选"，可在 mouseReleaseEvent 里加一个"右键=全屏"分支
