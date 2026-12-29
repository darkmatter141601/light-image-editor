"""
简易图片编辑软件
功能：打码（可调光标大小）、红色标记、图片缩放
支持拖拽加载图片、Ctrl+V 粘贴图片、Ctrl+C 保存图片
"""

import sys
import os
import io
import time
from PyQt5.QtWidgets import (QApplication, QMainWindow, QWidget, QAction,
                             QFileDialog, QMessageBox, QSlider, QLabel,
                             QHBoxLayout, QVBoxLayout, QPushButton, QStatusBar, QComboBox, QShortcut, QSpinBox)
from PyQt5.QtGui import QPixmap, QPainter, QColor, QPen, QBrush, QIcon, QDropEvent, QKeySequence, QClipboard, QScreen, QImage, QCursor
import ctypes
from ctypes import wintypes
from PyQt5.QtCore import Qt, QPoint, QPointF, QRectF, QRect, QFile, QTimer, QThread, pyqtSignal, QMimeData, QSettings
from PIL import Image

# ==================== Windows 光标抓取（ctypes） ====================
_user32 = ctypes.windll.user32 if os.name == "nt" else None
_gdi32 = ctypes.windll.gdi32 if os.name == "nt" else None


class _BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG),
                ("biHeight", wintypes.LONG), ("biPlanes", wintypes.WORD),
                ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
                ("biYPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD),
                ("biClrImportant", wintypes.DWORD)]


class _BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", _BITMAPINFOHEADER), ("bmiColors", wintypes.DWORD * 4)]


class _ICONINFO(ctypes.Structure):
    _fields_ = [("fIcon", wintypes.BOOL), ("xHotspot", wintypes.UINT),
                ("yHotspot", wintypes.UINT), ("hbmMask", wintypes.HBITMAP),
                ("hbmColor", wintypes.HBITMAP)]


def _grab_system_cursor_rgba():
    """
    获取当前系统鼠标光标的 RGBA 字节流和热点位置。
    返回 (width, height, hotspot_x, hotspot_y, rgba_bytes) 或 None（失败时）。
    使用 AND 掩码作为形状来源，颜色用黑/白二值（系统箭头光标是黑白配色）。
    """
    if not _user32 or not _gdi32:
        return None
    hcursor = _user32.GetCursor()
    if not hcursor:
        return None
    icon_info = _ICONINFO()
    if not _user32.GetIconInfo(wintypes.HICON(hcursor), ctypes.byref(icon_info)):
        return None
    hot_x, hot_y = icon_info.xHotspot, icon_info.yHotspot
    xor_h = int(icon_info.hbmMask)
    and_h = int(icon_info.hbmColor)

    dc = _user32.GetDC(0)
    _gdi32.GetDIBits.argtypes = [wintypes.HDC, wintypes.HBITMAP, wintypes.ULONG,
                                 wintypes.ULONG, ctypes.c_void_p,
                                 ctypes.POINTER(_BITMAPINFO), wintypes.ULONG]
    _gdi32.GetDIBits.restype = wintypes.INT

    # 查询位图尺寸
    bmp_info = _BITMAPINFO()
    bmp_info.bmiHeader.biSize = ctypes.sizeof(_BITMAPINFOHEADER)
    _gdi32.GetDIBits(dc, wintypes.HBITMAP(xor_h), 0, 0, None,
                     ctypes.byref(bmp_info), 0)
    w = abs(bmp_info.bmiHeader.biWidth)
    h = abs(bmp_info.bmiHeader.biHeight)
    if w <= 0 or h <= 0:
        _user32.ReleaseDC(0, dc)
        _gdi32.DeleteObject(wintypes.HBITMAP(xor_h))
        _gdi32.DeleteObject(wintypes.HBITMAP(and_h))
        return None

    # 获取 AND 掩码（1bpp）：1=不透明可见，0=透明
    row_bytes_and = ((w + 31) // 32) * 4
    and_buf = ctypes.create_string_buffer(row_bytes_and * h)
    bi_and = _BITMAPINFO()
    bi_and.bmiHeader.biSize = ctypes.sizeof(_BITMAPINFOHEADER)
    bi_and.bmiHeader.biWidth = w
    bi_and.bmiHeader.biHeight = -h  # top-down
    bi_and.bmiHeader.biPlanes = 1
    bi_and.bmiHeader.biBitCount = 1
    bi_and.bmiHeader.biCompression = 0
    ok_and = _gdi32.GetDIBits(dc, wintypes.HBITMAP(and_h), 0, h, and_buf,
                              ctypes.byref(bi_and), 0)
    if ok_and != h:
        _user32.ReleaseDC(0, dc)
        _gdi32.DeleteObject(wintypes.HBITMAP(xor_h))
        _gdi32.DeleteObject(wintypes.HBITMAP(and_h))
        return None
    and_raw = bytes(and_buf[:row_bytes_and * h])

    # 尝试获取 XOR 颜色（32bpp BI_BITFIELDS），失败则回退到 AND 掩码（黑白二值）
    xor_buf = ctypes.create_string_buffer(w * h * 4)
    bi_xor = _BITMAPINFO()
    bi_xor.bmiHeader.biSize = ctypes.sizeof(_BITMAPINFOHEADER)
    bi_xor.bmiHeader.biWidth = w
    bi_xor.bmiHeader.biHeight = -h
    bi_xor.bmiHeader.biPlanes = 1
    bi_xor.bmiHeader.biBitCount = 32
    bi_xor.bmiHeader.biCompression = 3  # BI_BITFIELDS
    bi_xor.bmiColors[0] = 0x00FF0000
    bi_xor.bmiColors[1] = 0x0000FF00
    bi_xor.bmiColors[2] = 0x000000FF
    bi_xor.bmiColors[3] = 0xFF000000
    ok_xor = _gdi32.GetDIBits(dc, wintypes.HBITMAP(xor_h), 0, h, xor_buf,
                              ctypes.byref(bi_xor), 3)
    use_32bit = (ok_xor == h)

    _user32.ReleaseDC(0, dc)
    _gdi32.DeleteObject(wintypes.HBITMAP(xor_h))
    _gdi32.DeleteObject(wintypes.HBITMAP(and_h))

    # 合成 RGBA（简化：只用 AND 掩码判断可见性，颜色用黑色）
    out = bytearray(w * h * 4)
    for y in range(h):
        for x in range(w):
            byte_idx = y * row_bytes_and + (x // 8)
            bit_mask = 0x80 >> (x % 8)
            a_and = (and_raw[byte_idx] & bit_mask) != 0

            # AND 掩码：1=不透明可见（黑色），0=透明
            if a_and:
                r, g, b, alpha = 0, 0, 0, 255
            else:
                r, g, b, alpha = 0, 0, 0, 0

            o = (y * w + x) * 4
            out[o], out[o+1], out[o+2], out[o+3] = r, g, b, alpha

    return w, h, hot_x, hot_y, bytes(out)


def _erase_rect_from_frame(img, rect):
    """
    用相邻像素延伸填充擦除帧中指定矩形区域。
    img: PIL.Image (RGB)
    rect: (x, y, w, h) 要擦除的区域（图像坐标）
    策略：从矩形上方/下方/左方/右方各取一条参考线，向矩形内部线性渐变填充，
          这样能较好地模拟背景延续，避免生硬的纯色块。
    """
    x, y, w, h = rect
    if w <= 0 or h <= 0:
        return img

    # 裁剪边界
    x1, y1 = max(0, x), max(0, y)
    x2, y2 = min(img.width, x + w), min(img.height, y + h)
    cw, ch = x2 - x1, y2 - y1
    if cw <= 0 or ch <= 0:
        return img

    # 获取四条边外的参考线（如果存在）
    top_line = None    # y1-1 行
    bottom_line = None # y2 行
    left_line = None   # x1-1 列
    right_line = None  # x2 列

    if y1 > 0:
        top_line = [img.getpixel((xx, y1 - 1)) for xx in range(x1, x2)]
    if y2 < img.height:
        bottom_line = [img.getpixel((xx, y2)) for xx in range(x1, x2)]
    if x1 > 0:
        left_line = [img.getpixel((x1 - 1, yy)) for yy in range(y1, y2)]
    if x2 < img.width:
        right_line = [img.getpixel((x2, yy)) for yy in range(y1, y2)]

    # 对矩形内每个像素，按距离加权混合可用的参考线颜色
    pixels = []
    for dy in range(ch):
        row = []
        for dx in range(cw):
            # 计算该点到四条边的归一化距离权重
            weights = []  # (weight, color)
            if top_line is not None:
                weights.append((dy / max(ch - 1, 1), top_line[dx]))
            if bottom_line is not None:
                weights.append(((ch - 1 - dy) / max(ch - 1, 1), bottom_line[dx]))
            if left_line is not None:
                weights.append((dx / max(cw - 1, 1), left_line[dy]))
            if right_line is not None:
                weights.append(((cw - 1 - dx) / max(cw - 1, 1), right_line[dy]))

            if not weights:
                row.append((128, 128, 128))
                continue

            # 加权平均
            total_w = sum(wgt for wgt, _ in weights)
            r = int(sum(wgt * c[0] for wgt, c in weights) / total_w) if total_w > 0 else 128
            g = int(sum(wgt * c[1] for wgt, c in weights) / total_w) if total_w > 0 else 128
            b = int(sum(wgt * c[2] for wgt, c in weights) / total_w) if total_w > 0 else 128
            row.append((r, g, b))
        pixels.append(row)

    # 用 putdata 一次性写入
    flat = [px for row in pixels for px in row]
    region = img.crop((x1, y1, x2, y2))
    region.putdata(flat)
    img.paste(region, (x1, y1))
    return img


class ImageEditorWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.original_image = None
        self.current_image = None
        self.history_stack = []
        self.max_history = 30
        self.zoom_level = 1.0
        self.pan_offset = QPointF(0, 0)

        # 工具状态
        self.current_tool = "select"  # select, blur, pen, crop

        # 录屏时鼠标指针缓存（供 _rec_capture_frame 合成到帧上）
        self._rec_cursor_img = None
        self._rec_cursor_pos = None
        self.brush_size = 5
        self.brush_color = QColor(255, 0, 0)  # 默认红色
        self.color_map = {
            "红色": QColor(255, 0, 0),
            "橙色": QColor(255, 140, 0),
            "黄色": QColor(255, 215, 0),
            "绿色": QColor(0, 180, 0),
            "青色": QColor(0, 206, 209),
            "蓝色": QColor(0, 102, 204),
            "紫色": QColor(138, 43, 226)
        }
        self.mouse_pressed = False
        self.mouse_pos = None
        self.mark_start_pos = None

        # 设置持久化（录屏默认保存路径等）
        self.settings = QSettings("轻影截图打码专家", "ImageEditor")

        # 启用拖拽和剪贴板
        self.setAcceptDrops(True)

        self.init_ui()

    def init_ui(self):
        self.setWindowTitle("轻影截图打码专家")
        icon_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "app_icon.ico")
        if os.path.exists(icon_path):
            self.setWindowIcon(QIcon(icon_path))
        self.setGeometry(100, 100, 1200, 800)

        # 中心 widget
        central_widget = QWidget()
        self.setCentralWidget(central_widget)

        # 主布局
        main_layout = QHBoxLayout(central_widget)

        # 左侧工具栏
        toolbar = self.create_toolbar()
        main_layout.addWidget(toolbar, 1)

        # 右侧图像显示区
        image_widget = ImageDisplayWidget(self)
        main_layout.addWidget(image_widget, 4)

        # 状态栏
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.status_bar.showMessage("请加载图片 (或拖拽图片到窗口)")

        # GIF 编码进度条（默认隐藏）
        from PyQt5.QtWidgets import QProgressBar
        self.gif_progress = QProgressBar()
        self.gif_progress.setRange(0, 100)
        self.gif_progress.setValue(0)
        self.gif_progress.setFixedWidth(200)
        self.gif_progress.hide()
        self.status_bar.addPermanentWidget(self.gif_progress)

        # 设置快捷键
        self.set_clipboard()

        # 初始化默认工具状态
        self.set_tool("select")

    def create_toolbar(self):
        """创建左侧工具栏"""
        toolbar = QWidget()
        layout = QVBoxLayout(toolbar)

        # 工具选择
        tool_label = QLabel("工具:")
        layout.addWidget(tool_label)

        self.tool_buttons = {}
        for tool, label in [("select", "选择/平移"), ("blur", "打码"), ("pen", "画笔"), ("rect", "矩形标记"), ("crop", "裁剪"), ("whiteboard", "新建白板"), ("screenshot", "屏幕截图"), ("record_gif", "录屏转GIF")]:
            btn = QPushButton(label)
            if tool in ["whiteboard", "screenshot", "record_gif"]:
                btn.clicked.connect(lambda checked, t=tool: self.on_action_tool_clicked(t))
            else:
                btn.clicked.connect(lambda checked, t=tool: self.set_tool(t))
            self.tool_buttons[tool] = btn
            layout.addWidget(btn)

        # 录屏默认保存路径设置（放在"录屏转GIF"按钮下方）
        self.rec_dir_btn = QPushButton("设置保存路径…")
        self.rec_dir_btn.setToolTip("设置录屏 GIF 的默认保存文件夹")
        self.rec_dir_btn.clicked.connect(self.set_recording_save_dir)
        layout.addWidget(self.rec_dir_btn)
        self._update_rec_dir_label()

        layout.addSpacing(15)

        # 画笔颜色选择
        color_label = QLabel("画笔颜色:")
        layout.addWidget(color_label)

        self.color_combo = QComboBox()
        self.color_combo.addItems(list(self.color_map.keys()))
        self.color_combo.setCurrentText("红色")
        self.color_combo.currentTextChanged.connect(self.update_brush_color)
        layout.addWidget(self.color_combo)

        layout.addSpacing(15)

        # 画笔大小
        size_label = QLabel("画笔粗细:")
        layout.addWidget(size_label)

        self.size_slider = QSlider(Qt.Horizontal)
        self.size_slider.setMinimum(1)
        self.size_slider.setMaximum(50)
        self.size_slider.setValue(self.brush_size)
        self.size_slider.valueChanged.connect(self.update_brush_size)
        layout.addWidget(self.size_slider)

        self.size_label = QLabel(f"{self.brush_size}px")
        layout.addWidget(self.size_label)

        # 画笔粗细手动输入框（与滑块双向同步）
        self.size_spinbox = QSpinBox()
        self.size_spinbox.setRange(1, 50)
        self.size_spinbox.setValue(self.brush_size)
        self.size_spinbox.valueChanged.connect(self.update_brush_size)
        layout.addWidget(self.size_spinbox)

        layout.addSpacing(20)

        # 缩放控制
        zoom_label = QLabel("缩放:")
        layout.addWidget(zoom_label)

        self.zoom_in_btn = QPushButton("+")
        self.zoom_in_btn.setFixedSize(40, 30)
        self.zoom_in_btn.clicked.connect(self.zoom_in)
        layout.addWidget(self.zoom_in_btn)

        self.zoom_out_btn = QPushButton("-")
        self.zoom_out_btn.setFixedSize(40, 30)
        self.zoom_out_btn.clicked.connect(self.zoom_out)
        layout.addWidget(self.zoom_out_btn)

        self.reset_zoom_btn = QPushButton("重置")
        self.reset_zoom_btn.setFixedSize(60, 30)
        self.reset_zoom_btn.clicked.connect(self.reset_zoom)
        layout.addWidget(self.reset_zoom_btn)

        self.zoom_label = QLabel("100%")
        layout.addWidget(self.zoom_label)

        layout.addSpacing(20)

        # 文件操作
        open_action = QAction("打开图片", self)
        open_action.triggered.connect(self.open_image)

        save_action = QAction("保存", self)
        save_action.triggered.connect(self.save_image)

        quit_action = QAction("退出", self)
        quit_action.triggered.connect(self.close)

        menubar = self.menuBar()
        file_menu = menubar.addMenu("文件")
        file_menu.addAction(open_action)
        file_menu.addAction(save_action)
        file_menu.addSeparator()
        file_menu.addAction(quit_action)

        layout.addStretch()

        return toolbar

    def create_whiteboard(self):
        """创建一个空白白板（1200x800 白色画布）"""
        self.save_history()
        self.original_image = QPixmap(1200, 800)
        self.original_image.fill(Qt.white)
        self.current_image = self.original_image.copy()
        self.history_stack = []
        self.zoom_level = 1.0
        self.pan_offset = QPointF(0, 0)
        self.painted_items = []
        self.update_zoom_display()
        self.status_bar.showMessage("已创建新白板，可以用画笔在上面自由绘画")
        self.refresh_image_display()

    def update_brush_color(self, color_name):
        """更新画笔颜色"""
        if color_name in self.color_map:
            self.brush_color = self.color_map[color_name]
            self.status_bar.showMessage(f"画笔颜色：{color_name}")

    def start_screenshot(self):
        """开始屏幕截图"""
        reply = QMessageBox.question(
            self, "屏幕截图设置",
            "截图时是否隐藏本软件界面？\n（点击“是”将隐藏窗口后截屏，点击“否”包含本窗口截屏）",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.Yes
        )
        hide_main = (reply == QMessageBox.Yes)

        if hide_main:
            self.hide()
            # 延时 300ms 确保窗口完全隐藏
            QTimer.singleShot(300, lambda: self._perform_screenshot(True))
        else:
            # 延时 150ms 确保提示对话框完全关闭消失
            QTimer.singleShot(150, lambda: self._perform_screenshot(False))

    def _perform_screenshot(self, hide_main):
        screens = QApplication.screens()
        if not screens:
            return

        # 计算所有屏幕的合并几何范围（支持多显示器/扩展屏）
        min_x = min(s.geometry().x() for s in screens)
        min_y = min(s.geometry().y() for s in screens)
        max_x = max(s.geometry().x() + s.geometry().width() for s in screens)
        max_y = max(s.geometry().y() + s.geometry().height() for s in screens)
        total_w = max_x - min_x
        total_h = max_y - min_y

        desktop = QApplication.desktop()
        primary_screen = QApplication.primaryScreen()

        # 使用主屏抓取整个虚拟桌面区域
        pixmap = primary_screen.grabWindow(desktop.winId(), min_x, min_y, total_w, total_h)

        # 遮罩窗口定位到虚拟桌面的左上角，覆盖所有屏幕
        self.screenshot_overlay = ScreenshotOverlay(
            self, pixmap, hide_main,
            virtual_origin_x=min_x, virtual_origin_y=min_y,
            virtual_width=total_w, virtual_height=total_h
        )
        self.screenshot_overlay.move(min_x, min_y)
        self.screenshot_overlay.resize(total_w, total_h)
        self.screenshot_overlay.show()

    def load_pixmap_directly(self, pixmap):
        """直接加载 QPixmap 作为当前图片"""
        if not pixmap.isNull():
            self.save_history()
            self.original_image = pixmap
            self.current_image = pixmap.copy()
            self.history_stack = []
            self.zoom_level = 1.0
            self.pan_offset = QPointF(0, 0)
            self.painted_items = []
            self.update_zoom_display()
            self.refresh_image_display()
            self.status_bar.showMessage(f"已截取屏幕图像 ({pixmap.width()}x{pixmap.height()})")

    def on_action_tool_clicked(self, tool):
        if tool == "whiteboard":
            self.create_whiteboard()
        elif tool == "screenshot":
            self.start_screenshot()
        elif tool == "record_gif":
            self.start_record_gif()

    def set_tool(self, tool):
        """设置当前工具"""
        self.current_tool = tool
        self.status_bar.showMessage(f"当前工具：{tool}")

        # 更新按钮状态
        for name, btn in self.tool_buttons.items():
            if name in ["whiteboard", "screenshot", "record_gif"]:
                btn.setStyleSheet("")
            elif name == tool:
                btn.setStyleSheet("background-color: #4CAF50; color: white;")
            else:
                btn.setStyleSheet("")

        # 更新光标
        central_widget = self.centralWidget()
        for i in range(central_widget.layout().count()):
            widget = central_widget.layout().itemAt(i).widget()
            if isinstance(widget, ImageDisplayWidget):
                if tool == "select":
                    widget.setCursor(Qt.OpenHandCursor)
                else:
                    widget.setCursor(Qt.CrossCursor)
                break

        # 如果是画笔或矩形标记工具，显示提示
        if tool in ("pen", "rect"):
            color_name = self.color_combo.currentText()
            size_desc = f"，粗细：{self.brush_size}px" if tool == "rect" else ""
            name = "矩形标记" if tool == "rect" else "画笔"
            self.status_bar.showMessage(f"{name}工具已激活，颜色：{color_name}{size_desc}")

    def set_clipboard(self):
        """设置 Ctrl+C 复制、Ctrl+V 粘贴和 Ctrl+Z 撤销快捷键"""
        # Ctrl+C - 复制当前编辑的图片到剪贴板
        copy_action = QAction("复制", self)
        copy_action.setShortcut(QKeySequence.Copy)
        copy_action.triggered.connect(self.copy_to_clipboard)
        self.addAction(copy_action)

        # Ctrl+V - 从剪贴板粘贴图片
        paste_action = QAction("粘贴", self)
        paste_action.setShortcut(QKeySequence.Paste)
        paste_action.triggered.connect(self.paste_from_clipboard)
        self.addAction(paste_action)

        # Ctrl+Z - 撤销上一步编辑操作
        undo_action = QAction("撤销", self)
        undo_action.setShortcut(QKeySequence.Undo)
        undo_action.triggered.connect(self.undo)
        self.addAction(undo_action)

    def save_history(self):
        """保存当前图像状态到撤销栈"""
        if self.current_image is not None:
            self.history_stack.append(self.current_image.copy())
            if len(self.history_stack) > self.max_history:
                self.history_stack.pop(0)

    def undo(self):
        """撤销上一步对图像的编辑操作"""
        if self.current_image is None:
            return
        if not self.history_stack:
            self.status_bar.showMessage("没有可撤销的操作")
            return
        self.current_image = self.history_stack.pop()
        self.refresh_image_display()
        self.status_bar.showMessage(f"已撤销上一步操作（剩余可撤销 {len(self.history_stack)} 步）")

    def copy_to_clipboard(self):
        """将编辑后的图片复制到剪贴板"""
        if self.current_image is None:
            QMessageBox.warning(self, "警告", "请先加载图片")
            return

        clipboard = QApplication.clipboard()
        clipboard.setPixmap(self.current_image)
        self.status_bar.showMessage("图片已复制到剪贴板")

    def paste_from_clipboard(self):
        """从剪贴板粘贴图片"""
        clipboard = QApplication.clipboard()
        pixmap = clipboard.pixmap()
        if not pixmap.isNull():
            self.original_image = pixmap
            self.current_image = pixmap.copy()
            self.history_stack = []
            self.zoom_level = 1.0
            self.pan_offset = QPointF(0, 0)
            self.painted_items = []
            self.update_zoom_display()
            self.status_bar.showMessage("已从剪贴板粘贴图片")
            self.refresh_image_display()
        else:
            QMessageBox.information(self, "提示", "剪贴板中没有图片")

    def dragEnterEvent(self, event):
        """拖拽进入事件"""
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent):
        """拖拽放置事件"""
        urls = event.mimeData().urls()
        for url in urls:
            file_path = url.toLocalFile()
            if file_path.lower().endswith(('.png', '.jpg', '.jpeg', '.bmp')):
                self.load_image(file_path)
                break

    def update_brush_size(self, value):
        """更新画笔粗细（滑块与输入框双向同步）"""
        self.brush_size = value
        self.size_label.setText(f"{value}px")
        if self.size_slider.value() != value:
            self.size_slider.setValue(value)
        if self.size_spinbox.value() != value:
            self.size_spinbox.setValue(value)

    def zoom_in(self):
        """放大"""
        if self.current_image is not None:
            self.zoom_level = min(self.zoom_level * 1.2, 10.0)
            self.update_zoom_display()
            self.refresh_image_display()

    def zoom_out(self):
        """缩小"""
        if self.current_image is not None:
            self.zoom_level = max(self.zoom_level / 1.2, 0.05)
            self.update_zoom_display()
            self.refresh_image_display()

    def reset_zoom(self):
        """重置缩放"""
        self.zoom_level = 1.0
        self.pan_offset = QPointF(0, 0)
        self.update_zoom_display()
        self.refresh_image_display()

    def update_zoom_display(self):
        """更新缩放显示"""
        self.zoom_label.setText(f"{int(self.zoom_level * 100)}%")

    def refresh_image_display(self):
        """刷新图像显示"""
        central_widget = self.centralWidget()
        for i in range(central_widget.layout().count()):
            widget = central_widget.layout().itemAt(i).widget()
            if isinstance(widget, ImageDisplayWidget):
                widget.refresh()
                break

    def open_image(self):
        """打开图片"""
        file_path, _ = QFileDialog.getOpenFileName(
            self, "打开图片", "", "Image Files (*.png *.jpg *.jpeg *.bmp)"
        )

        if file_path:
            self.load_image(file_path)

    def load_image(self, file_path):
        """加载图片"""
        self.original_image = QPixmap(file_path)
        self.current_image = self.original_image.copy()
        self.history_stack = []
        self.zoom_level = 1.0
        self.pan_offset = QPointF(0, 0)
        self.painted_items = []
        self.update_zoom_display()
        self.status_bar.showMessage(f"已加载：{os.path.basename(file_path)}")

        self.refresh_image_display()

    def save_image(self):
        """保存图片"""
        if self.current_image is None:
            QMessageBox.warning(self, "警告", "请先加载图片")
            return

        file_path, _ = QFileDialog.getSaveFileName(
            self, "保存图片", "", "Image Files (*.png *.jpg *.jpeg)"
        )

        if file_path:
            if self.current_image.save(file_path):
                QMessageBox.information(self, "成功", f"图片已保存到:\n{file_path}")
                self.status_bar.showMessage(f"已保存：{file_path}")
            else:
                QMessageBox.warning(self, "错误", "保存失败")

    def keyPressEvent(self, event):
        """键盘事件处理"""
        # 录制中 Esc 优先停止录制
        if getattr(self, "_rec_phase", None) == "recording" and event.key() == Qt.Key_Escape:
            self._rec_stop_and_generate()
            return
        if event.key() == Qt.Key_Escape:
            self.set_tool("select")
        elif event.key() == Qt.Key_Delete or event.key() == Qt.Key_Backspace:
            if self.current_image is not None:
                self.original_image = None
                self.current_image = None
                self.history_stack = []
                self.zoom_level = 1.0
                self.pan_offset = QPointF(0, 0)
                self.update_zoom_display()
                self.refresh_image_display()
                self.status_bar.showMessage("已清除图片，请加载新图片")
        elif event.key() == Qt.Key_Plus or event.key() == Qt.Key_Equal:
            self.zoom_in()
        elif event.key() == Qt.Key_Minus:
            self.zoom_out()
        elif event.key() == Qt.Key_0:
            self.reset_zoom()
        super().keyPressEvent(event)

    def apply_crop(self, img_rect):
        """按图像坐标裁剪当前图片"""
        if self.current_image is None:
            return

        img_rect = img_rect.intersected(
            QRectF(0, 0, self.current_image.width(), self.current_image.height())
        ).toRect()

        if img_rect.isEmpty() or img_rect.width() < 2 or img_rect.height() < 2:
            self.status_bar.showMessage("裁剪区域太小，已取消")
            return

        self.save_history()

        cropped_pixmap = self.current_image.copy(img_rect)
        if cropped_pixmap.isNull():
            self.status_bar.showMessage("裁剪失败，已取消")
            return

        self.current_image = cropped_pixmap
        self.original_image = cropped_pixmap.copy()

        # 重置缩放和平移
        self.zoom_level = 1.0
        self.pan_offset = QPointF(0, 0)

        self.update_zoom_display()
        self.refresh_image_display()
        self.status_bar.showMessage(
            f"已裁剪图片到新尺寸：{cropped_pixmap.width()}x{cropped_pixmap.height()}")

    # ==================== 录屏转GIF ====================

    def _get_recording_save_dir(self):
        """获取录屏 GIF 默认保存目录（持久化设置，首次使用回退到桌面"录屏"文件夹）"""
        d = self.settings.value("recording_save_dir", "")
        if not d:
            candidates = [
                os.path.join(os.path.expanduser("~"), "Desktop", "录屏"),
                os.path.join(os.path.expanduser("~"), "OneDrive", "Desktop", "录屏"),
            ]
            # 用 .NET API 获取真实桌面路径（处理 OneDrive/自定义桌面重定向）
            try:
                import ctypes
                from ctypes import wintypes
                buf = wintypes.LPWSTR()
                result = ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0x20, wintypes.byref(buf))
                if result == 0 and buf.value:
                    candidates.append(os.path.join(buf.value, "录屏"))
            except Exception:
                pass
            for c in candidates:
                if os.path.isdir(c):
                    d = c
                    break
            else:
                d = candidates[0]
        return d

    def set_recording_save_dir(self):
        """手动设置录屏 GIF 默认保存路径"""
        current = self._get_recording_save_dir()
        d = QFileDialog.getExistingDirectory(
            self, "选择录屏 GIF 默认保存文件夹", current)
        if d:
            self.settings.setValue("recording_save_dir", d)
            self._update_rec_dir_label()
            self.status_bar.showMessage(f"录屏保存路径已更新：{d}")

    def _update_rec_dir_label(self):
        """按钮文字显示当前保存路径的末级目录名"""
        d = self._get_recording_save_dir()
        name = os.path.basename(os.path.normpath(d)) or d
        self.rec_dir_btn.setText(f"保存路径：{name}")

    def start_record_gif(self):
        """启动录屏转GIF：无条件自动隐藏主窗口，然后截图供框选"""
        self.hide()
        # 延时 400ms 确保主窗口完全隐藏且不留痕迹
        QTimer.singleShot(400, lambda: self._show_recording_selection())

    def _show_recording_selection(self):
        """截取当前屏幕作为背景，弹出框选 overlay"""
        screens = QApplication.screens()
        if not screens:
            self.show()
            return
        min_x = min(s.geometry().x() for s in screens)
        min_y = min(s.geometry().y() for s in screens)
        max_x = max(s.geometry().x() + s.geometry().width() for s in screens)
        max_y = max(s.geometry().y() + s.geometry().height() for s in screens)
        total_w = max_x - min_x
        total_h = max_y - min_y

        desktop = QApplication.desktop()
        primary = QApplication.primaryScreen()
        pixmap = primary.grabWindow(desktop.winId(), min_x, min_y, total_w, total_h)

        # 传入 hide_main=True，让 overlay 关闭或取消时自动恢复主窗口
        self.recording_overlay = RecordingOverlay(
            self, pixmap, hide_main=True,
            virtual_origin_x=min_x, virtual_origin_y=min_y,
            virtual_width=total_w, virtual_height=total_h)
        self.recording_overlay.move(min_x, min_y)
        self.recording_overlay.resize(total_w, total_h)
        self.recording_overlay.show()

    def _on_recording_region_selected(self, region_rect):
        """框选完成后：region_rect 是虚拟桌面坐标，直接开始录制"""
        self._begin_recording_session(region_rect)

    def _begin_recording_session(self, region_rect):
        """正式启动录制（主窗口此时已隐藏或用户选择保留）"""
        self._rec_region = region_rect
        self._rec_frames = []
        self._rec_t0 = time.time()
        self._rec_phase = "recording"

        # 确保主窗口隐藏（如果用户之前选了隐藏）
        if not self.isVisible():
            pass  # 已经隐藏了
        else:
            self.hide()

        # 显示轻量级录制指示器
        self._rec_indicator = RecordingIndicator(self, region_rect)
        self._rec_indicator.stop_clicked.connect(self._rec_stop_and_generate)
        self._rec_indicator.show()
        self._rec_indicator.raise_()
        self._rec_indicator.activateWindow()

        # 记录指示器的屏幕坐标（用于每帧擦除）
        pos = self._rec_indicator.pos()
        size = self._rec_indicator.size()
        self._rec_indicator_screen_rect = (pos.x(), pos.y(), size.width(), size.height())

        # 显示录制区域边框（半透明绿色矩形框，鼠标穿透，不干扰操作）
        self._rec_border = RecordingRegionBorder(region_rect)
        self._rec_border.show()
        self._rec_border.raise_()

        # 注册全局快捷键 Esc（ApplicationShortcut 不依赖窗口焦点）
        self._rec_esc_shortcut = QShortcut(QKeySequence(Qt.Key_Escape), self)
        self._rec_esc_shortcut.setContext(Qt.ApplicationShortcut)
        self._rec_esc_shortcut.activated.connect(self._rec_stop_and_generate)

        interval_ms = int(1000 / RecordingOverlay.FPS)
        self._rec_capture_timer = QTimer(self)
        self._rec_capture_timer.timeout.connect(self._rec_capture_frame)
        self._rec_capture_timer.start(interval_ms)

        self._rec_hud_timer = QTimer(self)
        self._rec_hud_timer.timeout.connect(self._rec_tick)
        self._rec_hud_timer.start(200)

        self._rec_capture_frame()

    def _rec_capture_frame(self):
        if getattr(self, "_rec_phase", None) != "recording":
            return
        r = self._rec_region
        primary = QApplication.primaryScreen()
        desktop = QApplication.desktop()
        pixmap = primary.grabWindow(desktop.winId(), r.x(), r.y(), r.width(), r.height())
        if not pixmap.isNull():
            # 抓取当前鼠标指针（系统光标不会出现在截图中，需手动合成）
            cursor_pos = QCursor.pos()
            cursor_rgba = _grab_system_cursor_rgba()
            if cursor_rgba is not None:
                cw, ch, hot_x, hot_y, rgba_bytes = cursor_rgba
                self._rec_cursor_img = Image.frombytes("RGBA", (cw, ch), rgba_bytes)
                # 热点是光标左上角相对坐标，实际绘制位置 = 鼠标位置 - 热点偏移
                self._rec_cursor_pos = (cursor_pos.x() - hot_x, cursor_pos.y() - hot_y)
            else:
                self._rec_cursor_img = None
                self._rec_cursor_pos = None

            pil_img = GifEncodeThread.pixmap_to_pil(pixmap)
            if pil_img is not None:
                # 擦除指示器在帧中的重叠区域（用相邻像素延伸填充）
                indicator_rect = getattr(self, "_rec_indicator_screen_rect", None)
                if indicator_rect is not None:
                    ix, iy, iw, ih = indicator_rect
                    # 计算与录制区域的重叠
                    ox1 = max(r.x(), ix)
                    oy1 = max(r.y(), iy)
                    ox2 = min(r.x() + r.width(), ix + iw)
                    oy2 = min(r.y() + r.height(), iy + ih)
                    if ox1 < ox2 and oy1 < oy2:
                        try:
                            # 转换为图像坐标
                            rel_x = ox1 - r.x()
                            rel_y = oy1 - r.y()
                            rel_w = ox2 - ox1
                            rel_h = oy2 - oy1
                            img_rgb = pil_img.convert("RGB")
                            img_rgb = _erase_rect_from_frame(img_rgb, (rel_x, rel_y, rel_w, rel_h))
                            pil_img = img_rgb
                        except Exception:
                            pass

                # 把鼠标指针画到帧上，录屏效果与人眼一致
                if self._rec_cursor_img is not None and self._rec_cursor_pos is not None:
                    cx, cy = self._rec_cursor_pos
                    if r.x() <= cx < r.x() + r.width() and r.y() <= cy < r.y() + r.height():
                        try:
                            img = pil_img.convert("RGBA")
                            img.alpha_composite(
                                self._rec_cursor_img, (cx - r.x(), cy - r.y()))
                            pil_img = img.convert("RGB")
                        except Exception:
                            pass
                self._rec_frames.append(pil_img)

    def _rec_tick(self):
        if getattr(self, "_rec_phase", None) != "recording":
            return
        elapsed_ms = int((time.time() - self._rec_t0) * 1000)
        if hasattr(self, "_rec_indicator"):
            self._rec_indicator.update_time(elapsed_ms)
        if elapsed_ms >= RecordingOverlay.MAX_SECONDS * 1000:
            self._rec_stop_and_generate()

    def _rec_stop_and_generate(self):
        if getattr(self, "_rec_phase", None) != "recording":
            return
        self._rec_phase = "done"
        if getattr(self, "_rec_capture_timer", None):
            self._rec_capture_timer.stop()
        if getattr(self, "_rec_hud_timer", None):
            self._rec_hud_timer.stop()
        if hasattr(self, "_rec_esc_shortcut"):
            self._rec_esc_shortcut.setEnabled(False)
        if hasattr(self, "_rec_indicator"):
            self._rec_indicator.close()
            self._rec_indicator.deleteLater()
            del self._rec_indicator
        if hasattr(self, "_rec_border"):
            self._rec_border.close()
            self._rec_border.deleteLater()
            del self._rec_border
        self._rec_cursor_img = None
        self._rec_cursor_pos = None

        frames = self._rec_frames
        self._rec_frames = []

        # 恢复主窗口
        self.show()
        self.raise_()
        self.activateWindow()

        if not frames or len(frames) < 2:
            self.status_bar.showMessage("录制时间太短，未生成 GIF")
            return

        thread = GifEncodeThread(frames, max_width=1440, fps=RecordingOverlay.FPS)
        thread.gif_ready.connect(self._on_gif_ready)
        thread.failed.connect(self._on_gif_failed)
        thread.progress.connect(self._on_gif_progress)
        # 显示进度条
        self.gif_progress.setValue(0)
        self.gif_progress.show()
        self.status_bar.showMessage("正在生成 GIF…")
        self._rec_encode_thread = thread
        thread.start()

    def _on_gif_progress(self, percent):
        """GIF 编码进度回调"""
        self.gif_progress.setValue(percent)
        self.status_bar.showMessage(f"正在生成 GIF… {percent}%")

    def _on_gif_failed(self, msg):
        """GIF 编码失败回调（主线程）"""
        self.gif_progress.hide()
        QMessageBox.warning(self, "错误", f"GIF 生成失败：{msg}")

    def _on_gif_ready(self, gif_bytes):
        """GIF 生成完成：保存文件并复制到剪贴板"""
        # 隐藏进度条
        self.gif_progress.hide()

        default_dir = self._get_recording_save_dir()
        try:
            os.makedirs(default_dir, exist_ok=True)
        except OSError as e:
            QMessageBox.warning(self, "错误", f"无法创建保存目录：\n{default_dir}\n\n{e}")
            return
        default_name = os.path.join(default_dir, "recording_%s.gif" % time.strftime("%Y%m%d_%H%M%S"))
        file_path, _ = QFileDialog.getSaveFileName(
            self, "保存 GIF", default_name, "GIF Files (*.gif)")
        if file_path:
            with open(file_path, "wb") as f:
                f.write(gif_bytes)
            size_mb = len(gif_bytes) / (1024 * 1024)
            self.status_bar.showMessage(f"GIF 已保存：{file_path} ({size_mb:.1f}MB)", 5000)

            # 复制文件到剪贴板（以文件形式，Ctrl+V 可直接粘贴为文件）
            clipboard = QApplication.clipboard()
            data = QMimeData()
            from PyQt5.QtCore import QUrl
            data.setUrls([QUrl.fromLocalFile(file_path)])
            clipboard.setMimeData(data)
            # 不弹出成功提示框，只在状态栏显示
        else:
            self.status_bar.showMessage("已取消保存，GIF 未写入文件", 5000)


class ImageDisplayWidget(QWidget):
    """图像显示控件"""

    def __init__(self, parent):
        super().__init__()
        self.parent = parent
        self.image = None
        self.display_pixmap = None
        self.painted_items = []  # 存储绘制的矩形和线条

        self.setCursor(Qt.OpenHandCursor)
        self.setMinimumSize(400, 400)
        self.setFocusPolicy(Qt.WheelFocus)  # 允许接收滚轮事件

        # 鼠标与工具状态
        self.mouse_pressed = False
        self.mark_start_pos = None
        self.last_pos = None
        self.is_panning = False
        self.drag_start_pos = None
        self.initial_offset = None
        self.crop_start_pos = None
        self.rect_start_pos = None  # 矩形标记工具起点

    def refresh(self):
        """刷新显示"""
        self.update()

    def paintEvent(self, event):
        """绘制图像和标注"""
        painter = QPainter(self)

        if self.parent.current_image is None:
            painter.drawText(self.rect(), Qt.AlignCenter, "请加载图片")
            return

        # 计算基础缩放比例（使图片初始完整适应窗口）
        scale = min(
            self.width() / self.parent.current_image.width(),
            self.height() / self.parent.current_image.height(),
            1.0
        )

        effective_scale = scale * self.parent.zoom_level
        target_width = int(self.parent.current_image.width() * effective_scale)
        target_height = int(self.parent.current_image.height() * effective_scale)

        # 居中显示 + 平移偏移量
        x = (self.width() - target_width) // 2 + int(self.parent.pan_offset.x())
        y = (self.height() - target_height) // 2 + int(self.parent.pan_offset.y())

        # 绘制原图
        painter.drawPixmap(x, y, target_width, target_height,
                          self.parent.current_image)

        # 绘制标注（打码框、红线、裁剪框）
        painter.setRenderHint(QPainter.Antialiasing)

        for item in self.painted_items:
            item_type = item.get("type")
            try:
                if item_type == "blur":
                    rect = item["rect"]
                    brush = QBrush(QColor(0, 0, 0, 180))
                    pen = QPen(QColor(0, 0, 0), 2)
                    painter.setBrush(brush)
                    painter.setPen(pen)
                    painter.drawRect(rect)

                elif item_type == "pen_line":
                    img_start = item["start"]
                    img_end = item["end"]
                    w_start = QPoint(
                        int(x + img_start.x() * effective_scale),
                        int(y + img_start.y() * effective_scale)
                    )
                    w_end = QPoint(
                        int(x + img_end.x() * effective_scale),
                        int(y + img_end.y() * effective_scale)
                    )
                    color = item.get("color", QColor(255, 0, 0))
                    pen = QPen(color, item["width"])
                    pen.setCapStyle(Qt.RoundCap)
                    pen.setJoinStyle(Qt.RoundJoin)
                    painter.setPen(pen)
                    painter.drawLine(w_start, w_end)

                elif item_type == "crop":
                    # 绘制裁剪框预览（绿色边框），框外区域压暗
                    rect = item["rect"]
                    if rect.width() <= 0 or rect.height() <= 0:
                        continue
                    painter.setBrush(Qt.NoBrush)
                    pen = QPen(QColor(0, 200, 0), 2, Qt.SolidLine)
                    painter.setPen(pen)
                    painter.drawRect(rect)

                elif item_type == "rect_preview":
                    # 矩形标记工具拖动中的预览框（无填充，只有直线边框）
                    rect = item["rect"]
                    color = item.get("color", QColor(255, 0, 0))
                    painter.setBrush(Qt.NoBrush)
                    pen = QPen(color, item.get("width", 3), Qt.DashLine)
                    painter.setPen(pen)
                    painter.drawRect(rect)
            except (KeyError, TypeError):
                continue

    def wheelEvent(self, event):
        """以鼠标光标为中心进行滚轮缩放"""
        if self.parent.current_image is None:
            return

        cursor_pos = event.pos()
        old_zoom = self.parent.zoom_level

        angle_delta = event.angleDelta().y()
        if angle_delta > 0:
            new_zoom = min(old_zoom * 1.2, 10.0)
        elif angle_delta < 0:
            new_zoom = max(old_zoom / 1.2, 0.05)
        else:
            return

        if new_zoom == old_zoom:
            return

        scale = min(
            self.width() / self.parent.current_image.width(),
            self.height() / self.parent.current_image.height(),
            1.0
        )
        img_w = self.parent.current_image.width()
        img_h = self.parent.current_image.height()

        old_effective_scale = scale * old_zoom
        new_effective_scale = scale * new_zoom

        old_x = (self.width() - int(img_w * old_effective_scale)) / 2 + self.parent.pan_offset.x()
        old_y = (self.height() - int(img_h * old_effective_scale)) / 2 + self.parent.pan_offset.y()

        img_x = (cursor_pos.x() - old_x) / old_effective_scale
        img_y = (cursor_pos.y() - old_y) / old_effective_scale

        self.parent.zoom_level = new_zoom
        self.parent.update_zoom_display()

        new_base_w = int(img_w * new_effective_scale)
        new_base_h = int(img_h * new_effective_scale)
        new_center_x = (self.width() - new_base_w) / 2
        new_center_y = (self.height() - new_base_h) / 2

        new_pan_x = cursor_pos.x() - new_center_x - img_x * new_effective_scale
        new_pan_y = cursor_pos.y() - new_center_y - img_y * new_effective_scale

        self.parent.pan_offset = QPointF(new_pan_x, new_pan_y)
        self.refresh()
        event.accept()

    def enterEvent(self, event):
        """鼠标悬停进入时自动获取焦点，确保滚轮直接生效"""
        self.setFocus()
        super().enterEvent(event)

    def mousePressEvent(self, event):
        """鼠标按下事件"""
        if self.parent.current_image is None:
            return

        if (event.button() == Qt.LeftButton and self.parent.current_tool == "select") or event.button() in (Qt.MiddleButton, Qt.RightButton):
            self.is_panning = True
            self.drag_start_pos = event.pos()
            self.initial_offset = QPointF(self.parent.pan_offset)
            self.setCursor(Qt.ClosedHandCursor)
            return

        if event.button() == Qt.LeftButton:
            self.mouse_pressed = True
            self.mouse_pos = event.pos()

            if self.parent.current_tool == "blur":
                self.mark_start_pos = event.pos()

            elif self.parent.current_tool == "pen":
                # 开始画笔绘制
                start_img = self.map_screen_to_image(event.pos())
                if start_img:
                    self.painted_items.append({
                        "type": "pen_line",
                        "start": start_img,
                        "end": start_img,
                        "width": self.parent.brush_size,
                        "color": self.parent.brush_color
                    })
                    self.update()
                self.last_pos = event.pos()

            elif self.parent.current_tool == "crop":
                self.crop_start_pos = event.pos()
                self.painted_items = [item for item in self.painted_items
                                      if item["type"] != "crop"]
                self.update()

            elif self.parent.current_tool == "rect":
                # 矩形标记：记录起点，实时预览虚线框
                self.rect_start_pos = event.pos()
                self.painted_items = [item for item in self.painted_items
                                      if item["type"] != "rect_preview"]
                self.update()

    def mouseMoveEvent(self, event):
        """鼠标移动事件"""
        current_pos = event.pos()

        if self.is_panning and self.drag_start_pos is not None:
            delta = current_pos - self.drag_start_pos
            self.parent.pan_offset = self.initial_offset + QPointF(delta)
            self.refresh()
            return

        if not self.mouse_pressed:
            return

        if self.parent.current_tool == "blur" and self.mark_start_pos is not None:
            # 实时预览打码框（先清除旧预览框）
            start = min(self.mark_start_pos.x(), current_pos.x())
            top = min(self.mark_start_pos.y(), current_pos.y())
            width = abs(current_pos.x() - self.mark_start_pos.x())
            height = abs(current_pos.y() - self.mark_start_pos.y())

            temp_rect = QRectF(start, top, width, height)
            self.painted_items = [item for item in self.painted_items if item["type"] != "blur"]
            self.painted_items.append({"type": "blur", "rect": temp_rect})
            self.update()

        elif self.parent.current_tool == "pen" and self.last_pos is not None:
            # 自由画：从上一坐标连接到当前坐标
            start_img = self.map_screen_to_image(self.last_pos)
            end_img = self.map_screen_to_image(current_pos)

            if start_img and end_img:
                self.painted_items.append({
                    "type": "pen_line",
                    "start": start_img,
                    "end": end_img,
                    "width": self.parent.brush_size,
                    "color": self.parent.brush_color
                })
                self.update()

            self.last_pos = current_pos

        elif self.parent.current_tool == "crop" and self.crop_start_pos is not None:
            # 裁剪预览框
            start = self.crop_start_pos
            end = current_pos
            x = min(start.x(), end.x())
            y = min(start.y(), end.y())
            width = abs(end.x() - start.x())
            height = abs(end.y() - start.y())

            temp_rect = QRectF(x, y, width, height)
            self.painted_items = [item for item in self.painted_items if item["type"] != "crop"]
            self.painted_items.append({"type": "crop", "rect": temp_rect})
            self.update()

        elif self.parent.current_tool == "rect" and self.rect_start_pos is not None:
            # 矩形标记：实时更新预览框
            x = min(self.rect_start_pos.x(), current_pos.x())
            y = min(self.rect_start_pos.y(), current_pos.y())
            width = abs(current_pos.x() - self.rect_start_pos.x())
            height = abs(current_pos.y() - self.rect_start_pos.y())

            temp_rect = QRectF(x, y, width, height)
            self.painted_items = [item for item in self.painted_items if item["type"] != "rect_preview"]
            self.painted_items.append({
                "type": "rect_preview",
                "rect": temp_rect,
                "width": self.parent.brush_size,
                "color": self.parent.brush_color
            })
            self.update()

    def mouseReleaseEvent(self, event):
        """鼠标释放事件"""
        if self.is_panning:
            self.is_panning = False
            self.drag_start_pos = None
            self.initial_offset = None
            self.setCursor(Qt.OpenHandCursor if self.parent.current_tool == "select" else Qt.CrossCursor)
            return

        if self.parent.current_tool == "blur" and self.mark_start_pos:
            # 确认打码框
            final_rect = self.get_final_blur_rect()
            if final_rect and final_rect.width() > 5 and final_rect.height() > 5:
                self.apply_blur(final_rect)
            else:
                self.refresh()

        elif self.parent.current_tool == "pen":
            # 确认画笔绘制，将线条应用到原图上
            self.apply_pen_lines()

        elif self.parent.current_tool == "rect":
            # 矩形标记：将框线应用到原图（只画边框，不填充）
            preview = None
            for item in self.painted_items:
                if item["type"] == "rect_preview":
                    preview = item
            if preview is not None and preview["rect"].width() > 3 and preview["rect"].height() > 3:
                self.apply_rect_frame(preview)
            else:
                # 拖得太小视为误触，直接清除预览
                self.painted_items = [i for i in self.painted_items if i["type"] != "rect_preview"]
                self.refresh()

        elif self.parent.current_tool == "crop":
            # 框选完成后保留预览框，等待用户确认
            crop_rect = self.get_crop_preview_rect()
            if crop_rect is not None and crop_rect.width() > 5 and crop_rect.height() > 5:
                self.update()
                answer = QMessageBox.question(
                    self, "确认裁剪",
                    "是否保留框选范围内的部分？\n（点击“是”将舍弃框外部分，点击“否”取消裁剪）",
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.Yes
                )
                if answer == QMessageBox.Yes:
                    img_rect = self.map_screen_rect_to_image(crop_rect)
                    # 清除预览框
                    self.painted_items = [i for i in self.painted_items if i["type"] != "crop"]
                    if img_rect is not None:
                        try:
                            self.parent.apply_crop(img_rect)
                        except Exception:
                            self.parent.status_bar.showMessage("裁剪失败，请重试")
                            self.refresh()
                else:
                    # 取消裁剪，撤销框选
                    self.painted_items = [i for i in self.painted_items if i["type"] != "crop"]
                    self.refresh()
                    self.parent.status_bar.showMessage("已取消裁剪")
            else:
                self.painted_items = [i for i in self.painted_items if i["type"] != "crop"]
                self.refresh()

        self.mouse_pressed = False
        self.mark_start_pos = None
        self.last_pos = None
        self.crop_start_pos = None
        self.rect_start_pos = None

    def get_final_blur_rect(self):
        """获取最终的打码矩形"""
        if not self.painted_items:
            return None

        last_item = self.painted_items[-1]
        if last_item["type"] == "blur":
            # 移除临时预览项
            self.painted_items.pop()
            return last_item["rect"]
        return None

    def get_crop_preview_rect(self):
        """获取当前裁剪预览框矩形（不清除预览项）"""
        for item in self.painted_items:
            if item["type"] == "crop":
                return item["rect"]
        return None

    def map_screen_rect_to_image(self, screen_rect):
        """将屏幕矩形映射到图像坐标矩形"""
        if self.parent.current_image is None:
            return None

        p1 = self.map_screen_to_image_raw(screen_rect.topLeft())
        p2 = self.map_screen_to_image_raw(screen_rect.bottomRight())
        if p1 is None or p2 is None:
            return None

        return QRectF(p1, p2).normalized()

    def map_screen_to_image_raw(self, screen_pos):
        """将屏幕坐标映射到图像坐标（不做边界裁剪）"""
        if self.parent.current_image is None:
            return None

        scale = min(
            self.width() / self.parent.current_image.width(),
            self.height() / self.parent.current_image.height(),
            1.0
        )
        effective_scale = scale * self.parent.zoom_level
        if effective_scale <= 0:
            return None

        display_width = int(self.parent.current_image.width() * effective_scale)
        display_height = int(self.parent.current_image.height() * effective_scale)

        x_offset = (self.width() - display_width) // 2 + self.parent.pan_offset.x()
        y_offset = (self.height() - display_height) // 2 + self.parent.pan_offset.y()

        return QPointF((screen_pos.x() - x_offset) / effective_scale,
                       (screen_pos.y() - y_offset) / effective_scale)

    def map_screen_to_image(self, screen_pos):
        """将屏幕坐标映射到图像坐标（支持缩放、平移和居中）"""
        if self.parent.current_image is None:
            return None

        scale = min(
            self.width() / self.parent.current_image.width(),
            self.height() / self.parent.current_image.height(),
            1.0
        )
        effective_scale = scale * self.parent.zoom_level
        display_width = int(self.parent.current_image.width() * effective_scale)
        display_height = int(self.parent.current_image.height() * effective_scale)

        x_offset = (self.width() - display_width) // 2 + self.parent.pan_offset.x()
        y_offset = (self.height() - display_height) // 2 + self.parent.pan_offset.y()

        img_x = int((screen_pos.x() - x_offset) / effective_scale)
        img_y = int((screen_pos.y() - y_offset) / effective_scale)

        # 限制在图像范围内
        img_x = max(0, min(img_x, self.parent.current_image.width()))
        img_y = max(0, min(img_y, self.parent.current_image.height()))

        return QPoint(img_x, img_y)

    def apply_pen_lines(self):
        """将绘制的画笔线条应用到原图"""
        if self.parent.current_image is None:
            return

        lines_to_apply = [item for item in self.painted_items if item["type"] == "pen_line"]
        self.painted_items = [item for item in self.painted_items if item["type"] != "pen_line"]

        if not lines_to_apply:
            return

        self.parent.save_history()

        painter = QPainter(self.parent.current_image)
        painter.setRenderHint(QPainter.Antialiasing)

        for item in lines_to_apply:
            color = item.get("color", QColor(255, 0, 0))
            pen = QPen(color, item["width"])
            pen.setCapStyle(Qt.RoundCap)
            pen.setJoinStyle(Qt.RoundJoin)
            painter.setPen(pen)
            painter.drawLine(item["start"], item["end"])

        painter.end()
        self.refresh()
        self.color_name = self.parent.color_combo.currentText() if hasattr(self.parent, 'color_combo') else "画笔"
        self.parent.status_bar.showMessage(f"已完成{self.color_name}笔绘制")

    def apply_rect_frame(self, preview_item):
        """将矩形标记框线应用到原图（只画边框，不填充内部）"""
        if self.parent.current_image is None:
            return

        scale = min(
            self.width() / self.parent.current_image.width(),
            self.height() / self.parent.current_image.height(),
            1.0
        )
        effective_scale = scale * self.parent.zoom_level

        x_offset = (self.width() - int(self.parent.current_image.width() * effective_scale)) // 2 + self.parent.pan_offset.x()
        y_offset = (self.height() - int(self.parent.current_image.height() * effective_scale)) // 2 + self.parent.pan_offset.y()

        rect = preview_item["rect"]
        img_rect = QRectF(
            (rect.left() - x_offset) / effective_scale,
            (rect.top() - y_offset) / effective_scale,
            rect.width() / effective_scale,
            rect.height() / effective_scale
        )

        # 限制在图像范围内
        img_rect = img_rect.intersected(
            QRectF(0, 0, self.parent.current_image.width(),
                  self.parent.current_image.height())
        )

        if img_rect.isEmpty():
            return

        self.parent.save_history()

        color = preview_item.get("color", QColor(255, 0, 0))
        width = preview_item.get("width", 3)
        pen = QPen(color, width, Qt.SolidLine)
        pen.setJoinStyle(Qt.MiterJoin)

        painter = QPainter(self.parent.current_image)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(pen)
        painter.drawRect(img_rect.adjusted(width / 2, width / 2, -width / 2, -width / 2))
        painter.end()

        # 清除预览项
        self.painted_items = [i for i in self.painted_items if i["type"] != "rect_preview"]
        self.refresh()
        self.parent.status_bar.showMessage("已添加矩形标记框")

    def apply_blur(self, rect):
        """应用打码效果"""
        if self.parent.current_image is None:
            return

        scale = min(
            self.width() / self.parent.current_image.width(),
            self.height() / self.parent.current_image.height(),
            1.0
        )
        effective_scale = scale * self.parent.zoom_level
        display_width = int(self.parent.current_image.width() * effective_scale)
        display_height = int(self.parent.current_image.height() * effective_scale)

        x_offset = (self.width() - display_width) // 2 + self.parent.pan_offset.x()
        y_offset = (self.height() - display_height) // 2 + self.parent.pan_offset.y()

        img_rect = QRectF(
            (rect.left() - x_offset) / effective_scale,
            (rect.top() - y_offset) / effective_scale,
            rect.width() / effective_scale,
            rect.height() / effective_scale
        )

        # 限制在图像范围内
        img_rect = img_rect.intersected(
            QRectF(0, 0, self.parent.current_image.width(),
                  self.parent.current_image.height())
        )

        if img_rect.isEmpty():
            return

        self.parent.save_history()

        # 创建黑色矩形覆盖
        painter = QPainter(self.parent.current_image)
        painter.fillRect(img_rect, QColor(0, 0, 0))
        painter.end()

        self.refresh()
        self.parent.status_bar.showMessage("已应用打码")


class GifEncodeThread(QThread):
    """后台线程：将 PIL Image 帧列表编码为 GIF 字节流"""
    gif_ready = pyqtSignal(bytes)   # 自动 QueuedConnection（跨线程）
    failed = pyqtSignal(str)
    progress = pyqtSignal(int)      # 进度信号（0-100）

    def __init__(self, frames, max_width=960, fps=8, parent=None):
        super().__init__(parent)
        self.frames = frames       # 已是 PIL.Image（主线程转换好，可跨线程安全传递）
        self.max_width = max_width
        self.fps = fps

    @staticmethod
    def pixmap_to_pil(pixmap):
        """QPixmap -> PIL.Image.RGBA（必须在 GUI 主线程调用）"""
        img = pixmap.toImage().convertToFormat(QImage.Format_RGBA8888)
        w, h = img.width(), img.height()
        ptr = img.constBits()
        row_bytes = img.bytesPerLine()
        ptr.setsize(h * row_bytes)
        raw = bytes(ptr)
        if row_bytes == w * 4:
            buf = raw[:h * w * 4]
        else:
            buf = bytearray()
            for y in range(h):
                row = raw[y * row_bytes:(y + 1) * row_bytes]
                buf.extend(row[:w * 4])
        return Image.frombytes("RGBA", (w, h), bytes(buf))

    def run(self):
        try:
            total_frames = len(self.frames)
            pil_frames = []
            for idx, pil_img in enumerate(self.frames):
                if pil_img.width > self.max_width:
                    scale = self.max_width / pil_img.width
                    new_size = (self.max_width, int(pil_img.height * scale))
                    # BILINEAR 消除文字边缘锯齿，提升人眼可读性
                    pil_img = pil_img.resize(new_size, Image.BILINEAR)
                pil_frames.append(pil_img.quantize(colors=128))
                # 发送进度（处理帧的进度占 50%）
                self.progress.emit(int((idx + 1) * 50 / total_frames))

            if not pil_frames:
                raise RuntimeError("无有效帧")

            duration_ms = int(1000 / self.fps)
            buf = io.BytesIO()
            pil_frames[0].save(
                buf, format="GIF", save_all=True, append_images=pil_frames[1:],
                duration=duration_ms, loop=0, optimize=False)
            # 编码完成，发送 100%
            self.progress.emit(100)
            self.gif_ready.emit(buf.getvalue())
        except Exception as e:
            self.failed.emit(str(e))


class RecordingOverlay(QWidget):
    """全屏框选控件：显示屏幕截图作为背景，用户拖拽选择录制区域"""

    MAX_SECONDS = 60
    FPS = 8

    def __init__(self, main_window, background_pixmap, hide_main,
                 virtual_origin_x=0, virtual_origin_y=0,
                 virtual_width=0, virtual_height=0):
        super().__init__()
        self.main_window = main_window
        self.background_pixmap = background_pixmap
        self.hide_main = hide_main
        self.virtual_origin_x = virtual_origin_x
        self.virtual_origin_y = virtual_origin_y

        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        if virtual_width > 0 and virtual_height > 0:
            self.resize(virtual_width, virtual_height)

        self.start_pos = None
        self.current_pos = None
        self.selecting = False

    def paintEvent(self, event):
        painter = QPainter(self)
        # 绘制屏幕截图作为背景
        painter.drawPixmap(0, 0, self.background_pixmap)
        # 半透明暗色遮罩
        painter.fillRect(self.rect(), QColor(0, 0, 0, 100))

        # 顶部提示
        from PyQt5.QtGui import QFont
        font = QFont()
        font.setPointSize(14)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor(255, 255, 255))
        hint = "请拖拽鼠标框选要录制的区域（Esc 取消）"
        painter.drawText(self.rect().adjusted(20, 15, -20, 0), Qt.AlignHCenter | Qt.AlignTop, hint)

        if self.start_pos and self.current_pos:
            rect = QRectF(self.start_pos, self.current_pos).normalized()
            # 清除选区内的暗色遮罩
            painter.drawPixmap(rect.toRect(), self.background_pixmap, rect.toRect())
            # 绘制选区边框
            pen = QPen(QColor(0, 200, 120), 2, Qt.SolidLine)
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawRect(rect)
            # 尺寸提示
            size_text = f"{int(rect.width())} × {int(rect.height())}"
            painter.setPen(QColor(255, 255, 255))
            painter.drawText(int(rect.x() + 5), int(rect.y() - 5 if rect.y() > 30 else rect.y() + 20), size_text)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.start_pos = event.pos()
            self.current_pos = event.pos()
            self.selecting = True
            self.update()

    def mouseMoveEvent(self, event):
        if self.selecting:
            self.current_pos = event.pos()
            self.update()

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.LeftButton or not self.selecting:
            return
        self.selecting = False
        end_pos = event.pos()
        rect = QRectF(self.start_pos, end_pos).normalized()

        if rect.width() < 50 or rect.height() < 50:
            self._cleanup_and_close()
            self.main_window.status_bar.showMessage("录制区域太小，已取消")
            return

        # 转换为虚拟桌面坐标
        region_rect = rect.toRect().translated(
            self.virtual_origin_x, self.virtual_origin_y)

        self._cleanup_and_close()
        # 通知主窗口开始录制
        QTimer.singleShot(100, lambda: self.main_window._on_recording_region_selected(region_rect))

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self._cleanup_and_close()
            self.main_window.status_bar.showMessage("已取消录屏")
        super().keyPressEvent(event)

    def _cleanup_and_close(self):
        """关闭 overlay 并恢复主窗口（如果需要）"""
        self.close()
        if self.hide_main and self.main_window:
            self.main_window.show()
            self.main_window.raise_()
            self.main_window.activateWindow()

    def closeEvent(self, event):
        if self.hide_main and self.main_window and not self.main_window.isVisible():
            self.main_window.show()
            self.main_window.raise_()
            self.main_window.activateWindow()
        event.accept()


class RecordingIndicator(QWidget):
    """录制中的轻量级浮窗指示器，含停止按钮"""

    stop_clicked = pyqtSignal()

    def __init__(self, parent, region_rect):
        super().__init__()
        self.parent_win = parent
        self.region_rect = region_rect
        self.elapsed_ms = 0

        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedSize(300, 70)

        # 固定在屏幕右上角（录制时会从 GIF 中擦除，位置不影响最终效果）
        screen = QApplication.primaryScreen().geometry()
        x = screen.right() - 310
        y = 5
        self.move(max(5, x), max(5, y))

    def update_time(self, elapsed_ms):
        self.elapsed_ms = elapsed_ms
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        # 半透明深色圆角背景
        painter.setBrush(QColor(30, 30, 30, 200))
        painter.setPen(QPen(QColor(100, 100, 100), 1))
        painter.drawRoundedRect(self.rect(), 8, 8)

        elapsed_s = self.elapsed_ms // 1000
        remain = RecordingOverlay.MAX_SECONDS - elapsed_s
        color = QColor(255, 80, 80) if remain <= 5 else QColor(255, 60, 60)

        from PyQt5.QtGui import QFont
        font = QFont()
        font.setPointSize(14)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(color)
        text = f"● REC {elapsed_s}s / {RecordingOverlay.MAX_SECONDS}s"
        painter.drawText(QRect(12, 5, 190, 35), Qt.AlignVCenter | Qt.AlignLeft, text)

        # 停止按钮区域（右侧）
        btn_rect = QRect(210, 10, 80, 50)
        painter.setBrush(QColor(200, 50, 50, 220))
        painter.setPen(Qt.NoPen)
        painter.drawRoundedRect(btn_rect, 5, 5)
        painter.setPen(QColor(255, 255, 255))
        font2 = QFont()
        font2.setPointSize(11)
        font2.setBold(True)
        painter.setFont(font2)
        painter.drawText(btn_rect, Qt.AlignCenter, "■ 停止")

    def mousePressEvent(self, event):
        """点击停止按钮区域"""
        btn_rect = QRect(210, 10, 80, 50)
        if btn_rect.contains(event.pos()):
            self.stop_clicked.emit()
        super().mousePressEvent(event)


class RecordingRegionBorder(QWidget):
    """录制区域的绿色边框提示（鼠标穿透，不干扰操作）"""

    BORDER_WIDTH = 3

    def __init__(self, region_rect):
        super().__init__()
        self.region_rect = region_rect

        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint |
                            Qt.Tool | Qt.WindowTransparentForInput)
        self.setAttribute(Qt.WA_TranslucentBackground)

        # 窗口只覆盖录制区域（含边框宽度）
        bw = self.BORDER_WIDTH
        self.setGeometry(
            region_rect.x() - bw,
            region_rect.y() - bw,
            region_rect.width() + bw * 2,
            region_rect.height() + bw * 2
        )

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        pen = QPen(QColor(0, 220, 100, 200), self.BORDER_WIDTH)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        painter.drawRect(self.rect())


class ScreenshotOverlay(QWidget):
    """全屏截图遮罩与框选控件"""
    def __init__(self, main_window, background_pixmap, hide_main, virtual_origin_x=0, virtual_origin_y=0, virtual_width=0, virtual_height=0):
        super().__init__()
        self.main_window = main_window
        self.background_pixmap = background_pixmap
        self.hide_main = hide_main
        self.virtual_origin_x = virtual_origin_x
        self.virtual_origin_y = virtual_origin_y

        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        # 不自动最大化，由外部 move+resize 精确定位到虚拟桌面范围
        if virtual_width > 0 and virtual_height > 0:
            self.resize(virtual_width, virtual_height)

        self.start_pos = None
        self.current_pos = None
        self.selecting = False

    def paintEvent(self, event):
        painter = QPainter(self)
        # 绘制背景截图
        painter.drawPixmap(0, 0, self.background_pixmap)

        # 绘制半透明暗色遮罩
        painter.fillRect(self.rect(), QColor(0, 0, 0, 100))

        if self.start_pos and self.current_pos:
            rect = QRectF(self.start_pos, self.current_pos).normalized()
            # 清除选区内的暗色遮罩（保持原图清晰）
            painter.drawPixmap(rect.toRect(), self.background_pixmap, rect.toRect())

            # 绘制选区边框
            pen = QPen(QColor(0, 120, 215), 2, Qt.SolidLine)
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawRect(rect)

            # 显示尺寸提示
            size_text = f"{int(rect.width())} × {int(rect.height())}"
            painter.setPen(QColor(255, 255, 255))
            painter.drawText(int(rect.x() + 5), int(rect.y() - 5 if rect.y() > 20 else rect.y() + 20), size_text)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.start_pos = event.pos()
            self.current_pos = event.pos()
            self.selecting = True
            self.update()

    def mouseMoveEvent(self, event):
        if self.selecting:
            self.current_pos = event.pos()
            self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.selecting:
            self.selecting = False
            end_pos = event.pos()
            rect = QRectF(self.start_pos, end_pos).normalized()

            if rect.width() > 10 and rect.height() > 10:
                # 遮罩已定位到虚拟桌面原点，event.pos() 即为图像坐标，直接裁剪
                cropped = self.background_pixmap.copy(rect.toRect())
                self.close()
                if self.hide_main and self.main_window:
                    self.main_window.show()
                    self.main_window.raise_()
                    self.main_window.activateWindow()

                # 直接复制到剪贴板
                clipboard = QApplication.clipboard()
                clipboard.setPixmap(cropped)
                self.main_window.status_bar.showMessage("截图已成功复制到剪贴板")
            else:
                self.close()
                if self.hide_main and self.main_window:
                    self.main_window.show()
                    self.main_window.raise_()
                    self.main_window.activateWindow()
                self.main_window.status_bar.showMessage("已取消截图")

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.close()
            if self.hide_main and self.main_window:
                self.main_window.show()
                self.main_window.raise_()
                self.main_window.activateWindow()
        super().keyPressEvent(event)


if __name__ == "__main__":
    app = QApplication(sys.argv)

    # 设置应用信息
    app.setApplicationName("轻影截图打码专家")
    app.setOrganizationName("Personal")

    window = ImageEditorWindow()
    window.show()

    sys.exit(app.exec_())
