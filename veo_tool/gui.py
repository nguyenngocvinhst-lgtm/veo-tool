"""Giao diện chính (PySide6), bố cục giống các tool Veo3 quen thuộc."""
from __future__ import annotations

import copy
import os
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog,
    QFormLayout, QGroupBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget, QMainWindow,
    QMessageBox, QPlainTextEdit, QPushButton, QSpinBox, QSplitter, QTableWidget, QTableWidgetItem,
    QTabWidget, QVBoxLayout, QWidget, QFrame, QGridLayout, QProgressBar, QScrollArea, QStackedWidget,
    QProgressDialog,
)

from . import __version__
from .config import ASPECTS, DURATIONS, MAX_CHARACTERS, MODELS, RESOLUTIONS, Settings, estimate_cost
from .jobs import DONE, FAILED, PENDING, RUNNING, SKIPPED, Job, Runner, build_jobs
from .media import concat_videos, extract_last_frame
from .prompts import IMAGE_EXTS, load_prompt_folder, natural_key, parse_prompt_lines, sort_images
from .veo_client import make_client
from .flow_client import DEFAULT_FLOW_URL, open_flow_browser, snapshot_flow
from .prompt_studio import TEXT_MODELS, PromptStudio, StudioRequest
from .templates import all_templates
from .narration import LANG_CODES, build_narration, cues_to_srt, lines_to_cues, mix_into_video, parse_srt, voice_options
from .ai_tools import IMAGE_MODELS, LANGS, WRITING_TOOLS, generate_images, run_writing_tool
from .style import QSS, pill
from . import updater

IMG_FILTER = "Ảnh (*.png *.jpg *.jpeg *.webp)"
SOURCES = [("api", "☁ Google Cloud API (trả tiền theo giây)"),
           ("flow", "🌐 Google Flow (dùng tài khoản Pro/Ultra của bạn)")]
FLOW_WARNING = ("Chế độ Flow điều khiển trang Google Flow bằng tài khoản Google CỦA BẠN (giống người bấm tay). "
                "Việc tự động hóa này trái điều khoản của Google: tài khoản có thể bị giới hạn hoặc khóa. "
                "Khi Flow đổi giao diện, chế độ này có thể ngừng chạy cho tới khi được cập nhật. "
                "Chỉ dùng cho tài khoản của chính bạn.")
STATUS_COLORS = {DONE: "#d7f5dd", FAILED: "#fbd9d9", RUNNING: "#fff4c2", SKIPPED: "#e4ecf7", PENDING: "#ffffff"}


class Bridge(QObject):
    updated = Signal(object)
    finished = Signal()
    studio_log = Signal(str)
    studio_done = Signal(object)
    studio_err = Signal(str)
    tool_log = Signal(str)
    tool_done = Signal(str)
    tool_err = Signal(str)
    img_done = Signal(object)
    narr_log = Signal(str)
    narr_done = Signal(str, str)
    upd_found = Signal(object, bool)   # (ReleaseInfo | None, silent)
    upd_err = Signal(str, bool)
    upd_progress = Signal(int, int)
    upd_downloaded = Signal(str)
    upd_dl_err = Signal(str)


def prompt_box(placeholder: str) -> QPlainTextEdit:
    e = QPlainTextEdit()
    e.setPlaceholderText(placeholder)
    return e


class ImageList(QWidget):
    """Danh sách ảnh tự sắp theo tên file; bấm đúp để thay ảnh."""

    def __init__(self, title: str):
        super().__init__()
        self.paths: list[str] = []
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        btn = QPushButton(title)
        btn.clicked.connect(self.pick)
        clr = QPushButton("Xóa")
        clr.clicked.connect(self.clear)
        row.addWidget(btn)
        row.addWidget(clr)
        lay.addLayout(row)
        self.list = QListWidget()
        self.list.itemDoubleClicked.connect(self.replace)
        lay.addWidget(self.list)

    def pick(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Chọn ảnh", "", IMG_FILTER)
        if files:
            self.paths = sort_images(files)
            self.refresh()

    def replace(self, item):
        row = self.list.row(item)
        f, _ = QFileDialog.getOpenFileName(self, "Chọn ảnh thay thế", "", IMG_FILTER)
        if f:
            self.paths[row] = f
            self.refresh()

    def clear(self):
        self.paths = []
        self.refresh()

    def refresh(self):
        self.list.clear()
        for i, p in enumerate(self.paths, 1):
            self.list.addItem(f"{i:03d}. {Path(p).name}")


class SettingsDialog(QDialog):
    def __init__(self, s: Settings, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Cài đặt Google Cloud, Google Flow & nâng cao")
        self.s = s
        outer = QVBoxLayout(self)
        sa = QScrollArea(); sa.setWidgetResizable(True); sa.setFrameShape(QFrame.NoFrame)
        inner = QWidget(); sa.setWidget(inner); outer.addWidget(sa)
        f = QFormLayout(inner)
        self.resize(680, 720)
        self.project = QLineEdit(s.project_id)
        self.location = QLineEdit(s.location)
        self.cred = QLineEdit(s.credentials_file)
        b = QPushButton("Chọn file JSON…")
        b.clicked.connect(self._pick_cred)
        cr = QHBoxLayout()
        cr.addWidget(self.cred)
        cr.addWidget(b)
        self.retry = QSpinBox(); self.retry.setRange(1, 20); self.retry.setValue(s.max_retries)
        self.skip = QCheckBox("Bỏ qua cảnh đã có file video (chạy tiếp khi bị ngắt)"); self.skip.setChecked(s.skip_existing)
        self.audio = QCheckBox("Tạo âm thanh"); self.audio.setChecked(s.generate_audio)
        self.neg = QLineEdit(s.negative_prompt); self.neg.setPlaceholderText("vd: text, watermark, logo")
        self.prefix = QLineEdit(s.file_prefix)
        # --- Gemini key miễn phí cho Tạo Prompt / Viết AI ---
        gk = QGroupBox("✨ Gemini API key (MIỄN PHÍ) – dùng cho Tạo Prompt AI và Viết AI")
        gkf = QFormLayout(gk)
        self.gem_key = QLineEdit(s.gemini_api_key); self.gem_key.setPlaceholderText("Dán key bắt đầu bằng AIza…")
        self.gem_key.setEchoMode(QLineEdit.Password)
        gshow = QCheckBox("Hiện"); gshow.toggled.connect(
            lambda on: self.gem_key.setEchoMode(QLineEdit.Normal if on else QLineEdit.Password))
        gr = QHBoxLayout(); gr.addWidget(self.gem_key); gr.addWidget(gshow)
        gkf.addRow("API key:", gr)
        gdoc = QLabel('Lấy key: mở <a href="https://aistudio.google.com/apikey">aistudio.google.com/apikey</a> → '
                      'đăng nhập Gmail → <b>Create API key</b> → copy. Không cần thẻ, không tốn tiền '
                      '(tool tự dùng model Flash miễn phí). Có key này thì KHÔNG cần Project ID để tạo prompt.')
        gdoc.setWordWrap(True); gdoc.setOpenExternalLinks(True)
        gkf.addRow(gdoc)
        f.addRow(gk)
        f.addRow(QLabel("<b>Google Cloud</b> (chỉ cần khi tạo video bằng API, trả tiền theo giây):"))
        f.addRow("Project ID:", self.project)
        f.addRow("Vùng (location):", self.location)
        f.addRow("File key service account:", cr)
        f.addRow(QLabel("<i>Để trống file key nếu đã chạy 'gcloud auth application-default login'.</i>"))
        f.addRow("Số lần thử lại khi lỗi:", self.retry)
        f.addRow("", self.skip)
        f.addRow("", self.audio)
        f.addRow("Negative prompt:", self.neg)
        f.addRow("Tiền tố tên file:", self.prefix)
        # --- Vbee ---
        gb = QGroupBox("🎙️ Giọng đọc Vbee (tiếng Việt)")
        gf = QFormLayout(gb)
        self.vb_app = QLineEdit(s.vbee_app_id); self.vb_app.setPlaceholderText("App ID (dạng mã uuid)")
        self.vb_token = QLineEdit(s.vbee_token); self.vb_token.setPlaceholderText("Token / Access token (chuỗi dài eyJ…)")
        self.vb_token.setEchoMode(QLineEdit.Password)
        show = QCheckBox("Hiện"); show.toggled.connect(
            lambda on: self.vb_token.setEchoMode(QLineEdit.Normal if on else QLineEdit.Password))
        tr = QHBoxLayout(); tr.addWidget(self.vb_token); tr.addWidget(show)
        self.vb_hook = QLineEdit(s.vbee_webhook)
        self.vb_hook.setPlaceholderText("Không bắt buộc. Chỉ điền nếu tool báo giọng cần Webhook URL")
        gf.addRow("App ID:", self.vb_app)
        gf.addRow("Token:", tr)
        gf.addRow("Webhook URL:", self.vb_hook)
        doc = QLabel('Token: <a href="https://studio.vbee.vn/apps">studio.vbee.vn/apps</a> → bấm tên ứng dụng → copy Token (eyJ…)')
        doc.setOpenExternalLinks(True)
        gf.addRow(doc)
        doc = QLabel("Token KHÁC App ID. Không thấy Token thì tạo ứng dụng mới, Token hiện ngay sau khi bấm Tạo.")
        doc.setWordWrap(True)
        doc.setOpenExternalLinks(True)
        gf.addRow(doc)
        f.addRow(gb)
        # --- Google Flow ---
        gfw = QGroupBox("🌐 Google Flow (tài khoản Pro/Ultra của bạn)")
        ff = QFormLayout(gfw)
        self.fl_url = QLineEdit(s.flow_url or DEFAULT_FLOW_URL)
        self.fl_par = QSpinBox(); self.fl_par.setRange(1, 4); self.fl_par.setValue(max(1, min(4, s.flow_parallel)))
        self.fl_par.setSuffix(" video cùng lúc")
        self.fl_browser = QLineEdit(s.flow_browser_path)
        self.fl_browser.setPlaceholderText("Để trống = tự tìm Chrome / Edge")
        bb2 = QPushButton("Chọn…"); bb2.clicked.connect(self._pick_browser)
        br = QHBoxLayout(); br.addWidget(self.fl_browser); br.addWidget(bb2)
        self.fl_port = QSpinBox(); self.fl_port.setRange(1024, 65000); self.fl_port.setValue(int(s.flow_port or 9333))
        ff.addRow("Địa chỉ Flow:", self.fl_url)
        ff.addRow("Gửi cùng lúc:", self.fl_par)
        ff.addRow("Trình duyệt:", br)
        ff.addRow("Cổng điều khiển:", self.fl_port)
        self.fl_prefix = QLineEdit(s.flow_prompt_prefix)
        self.fl_prefix.setPlaceholderText("Để trống = chỉ gửi đúng prompt")
        self.fl_prefix.setToolTip("Flow mới nhận lệnh qua khung trò chuyện 'Bạn muốn tạo gì?'. Câu này được thêm trước "
                                  "mỗi prompt để Flow tạo VIDEO, không tạo ảnh, không hỏi lại.")
        ff.addRow("Câu dặn trước prompt:", self.fl_prefix)
        warn = QLabel("⚠ " + FLOW_WARNING); warn.setWordWrap(True)
        warn.setStyleSheet("color: #9a3412;")
        ff.addRow(warn)
        f.addRow(gfw)
        bc = QPushButton("🔌 KIỂM TRA KẾT NỐI (miễn phí)"); pill(bc, "cyan"); bc.clicked.connect(self.check)
        self.check_out = QLabel("Bấm để thử key: Veo, Gemini, tạo ảnh, giọng đọc Google và Vbee. Không tạo video, không tốn tiền.")
        self.check_out.setWordWrap(True); self.check_out.setTextInteractionFlags(Qt.TextSelectableByMouse)
        f.addRow(bc)
        f.addRow(self.check_out)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        f.addRow(bb)

    def check(self):
        from .checks import run_checks
        self.apply()
        mw = self.parent()
        tm = mw.st_model.currentText().strip() if hasattr(mw, "st_model") else "gemini-3.5-flash-lite"
        im = mw.im_model.currentData() if hasattr(mw, "im_model") else "gemini-3.1-flash-lite-image"
        self.check_out.setText("Đang kiểm tra… (10–30 giây)")
        QApplication.setOverrideCursor(Qt.WaitCursor)
        QApplication.processEvents()
        lines = []
        try:
            for ok, name, detail in run_checks(self.s, tm, im, log=lambda m: None):
                lines.append(("✅ " if ok else "❌ ") + f"<b>{name}</b>: {detail}")
        except Exception as e:
            lines.append(f"❌ {e}")
        finally:
            QApplication.restoreOverrideCursor()
        self.check_out.setText("<br>".join(lines))
        self.s.save()  # lưu danh sách giọng Vbee vừa tải
        if hasattr(mw, "_fill_voices"):
            mw._fill_voices()

    def _pick_browser(self):
        p, _ = QFileDialog.getOpenFileName(self, "Chọn chrome.exe hoặc msedge.exe", "", "Chương trình (*.exe);;Tất cả (*)")
        if p:
            self.fl_browser.setText(p)

    def _pick_cred(self):
        p, _ = QFileDialog.getOpenFileName(self, "Chọn file key", "", "JSON (*.json)")
        if p:
            self.cred.setText(p)

    def apply(self):
        s = self.s
        s.project_id = self.project.text().strip()
        s.gemini_api_key = self.gem_key.text().strip()
        s.location = self.location.text().strip() or "us-central1"
        s.credentials_file = self.cred.text().strip()
        s.max_retries = self.retry.value()
        s.skip_existing = self.skip.isChecked()
        s.generate_audio = self.audio.isChecked()
        s.negative_prompt = self.neg.text().strip()
        s.file_prefix = self.prefix.text().strip() or "Scene_"
        s.vbee_app_id = self.vb_app.text().strip()
        tok = self.vb_token.text().strip()
        s.vbee_token = tok[7:].strip() if tok.lower().startswith("bearer ") else tok
        s.vbee_webhook = self.vb_hook.text().strip()
        s.flow_url = self.fl_url.text().strip() or DEFAULT_FLOW_URL
        s.flow_parallel = self.fl_par.value()
        s.flow_browser_path = self.fl_browser.text().strip()
        s.flow_port = self.fl_port.value()
        s.flow_prompt_prefix = self.fl_prefix.text()


class JoinSignals(QObject):
    log = Signal(str)
    done = Signal(str, str)


class JoinDialog(QDialog):
    """Chọn video, sắp thứ tự, rồi nối thành một file."""

    def __init__(self, files: list[str], folder: str, parent=None):
        super().__init__(parent)
        self.sig = JoinSignals()
        self.result_path = ""
        self.sig.log.connect(self._join_log)
        self.sig.done.connect(self._join_done)
        self.folder = folder
        self.setWindowTitle("🎬 Nối video")
        self.resize(640, 520)
        v = QVBoxLayout(self)
        v.addWidget(QLabel("Tick chọn video cần nối, kéo thả hoặc dùng nút ▲▼ để sắp thứ tự (trên xuống = đầu đến cuối)."))
        row = QHBoxLayout()
        for text, fn in [("+ Thêm video…", self.add_files), ("+ Cả thư mục…", self.add_folder),
                         ("Chọn hết", lambda: self.check_all(True)), ("Bỏ chọn hết", lambda: self.check_all(False))]:
            b = QPushButton(text); b.clicked.connect(fn); row.addWidget(b)
        v.addLayout(row)
        mid = QHBoxLayout()
        self.list = QListWidget()
        self.list.setDragDropMode(QAbstractItemView.InternalMove)
        self.list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        mid.addWidget(self.list)
        side = QVBoxLayout()
        for text, fn in [("▲ Lên", lambda: self.move(-1)), ("▼ Xuống", lambda: self.move(1)),
                         ("Xóa khỏi danh sách", self.remove), ("Sắp theo tên", self.sort_name)]:
            b = QPushButton(text); b.clicked.connect(fn); side.addWidget(b)
        side.addStretch()
        mid.addLayout(side)
        v.addLayout(mid)
        self.info = QLabel()
        v.addWidget(self.info)
        self.btn = QPushButton("🎬 NỐI CÁC VIDEO ĐÃ CHỌN THÀNH 1 FILE")
        pill(self.btn, "green")
        self.btn.clicked.connect(self.do_join)
        v.addWidget(self.btn)
        self.list.itemChanged.connect(self.update_info)
        self.add_paths(files)
        if not files and folder and Path(folder).is_dir():
            self.add_paths(self._folder_videos(folder))

    @staticmethod
    def _folder_videos(d):
        return sort_images([str(p) for p in Path(d).glob("*.mp4") if not p.name.startswith("NOI_")])

    def add_paths(self, paths):
        from PySide6.QtWidgets import QListWidgetItem
        have = set(self.paths(False))
        for p in paths:
            if p in have:
                continue
            it = QListWidgetItem(Path(p).name)
            it.setData(Qt.UserRole, p)
            it.setToolTip(p)
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked)
            self.list.addItem(it)
        self.update_info()

    def paths(self, only_checked=True) -> list[str]:
        out = []
        for i in range(self.list.count()):
            it = self.list.item(i)
            if not only_checked or it.checkState() == Qt.Checked:
                out.append(it.data(Qt.UserRole))
        return out

    def add_files(self):
        fs, _ = QFileDialog.getOpenFileNames(self, "Chọn video", self.folder, "Video (*.mp4 *.mov *.webm)")
        self.add_paths(sort_images(fs))

    def add_folder(self):
        d = QFileDialog.getExistingDirectory(self, "Thư mục video", self.folder)
        if d:
            self.add_paths(self._folder_videos(d))

    def check_all(self, on):
        for i in range(self.list.count()):
            self.list.item(i).setCheckState(Qt.Checked if on else Qt.Unchecked)

    def move(self, step):
        rows = sorted({self.list.row(i) for i in self.list.selectedItems()}, reverse=step > 0)
        for r in rows:
            nr = r + step
            if 0 <= nr < self.list.count():
                it = self.list.takeItem(r)
                self.list.insertItem(nr, it)
                it.setSelected(True)

    def remove(self):
        for it in self.list.selectedItems():
            self.list.takeItem(self.list.row(it))
        self.update_info()

    def sort_name(self):
        items = [self.list.takeItem(0) for _ in range(self.list.count())]
        for it in sorted(items, key=lambda x: natural_key(x.text())):
            self.list.addItem(it)

    def update_info(self, *_):
        self.info.setText(f"Đã chọn {len(self.paths())}/{self.list.count()} video")

    def do_join(self):
        files = self.paths()
        if len(files) < 2:
            QMessageBox.warning(self, "Chưa đủ video", "Cần chọn ít nhất 2 video để nối")
            return
        out, _ = QFileDialog.getSaveFileName(self, "Lưu video đã nối",
                                             str(Path(files[0]).parent / "NOI_video_full.mp4"), "MP4 (*.mp4)")
        if not out:
            return
        self.btn.setEnabled(False)
        self.btn.setText(f"Đang nối {len(files)} video…")
        import threading

        def work():  # chạy nền để cửa sổ không bị "Not Responding" khi nối nhiều clip
            try:
                concat_videos(files, out, log=self.sig.log.emit)
                self.sig.done.emit(out, "")
            except Exception as e:
                self.sig.done.emit(out, str(e))
        threading.Thread(target=work, daemon=True).start()

    def _join_log(self, m):
        self.btn.setText(m)

    def _join_done(self, out, err):
        self.btn.setEnabled(True)
        self.btn.setText("🎬 NỐI CÁC VIDEO ĐÃ CHỌN THÀNH 1 FILE")
        if err:
            QMessageBox.critical(self, "Lỗi nối video", err)
            return
        self.result_path = out
        self.accept()

    def reject(self):
        if not self.btn.isEnabled():  # đang nối: không cho đóng giữa chừng
            return
        super().reject()


class OutputFolderDialog(QDialog):
    """Hỏi nơi lưu video trước mỗi lượt chạy (chọn thư mục bất kỳ, hoặc tạo thư mục mới)."""

    def __init__(self, folder: str, count: int, ask_again: bool, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Chọn nơi lưu video")
        self.setMinimumWidth(620)
        v = QVBoxLayout(self)
        lb = QLabel(f"<b>Lưu {count} video của lượt này vào thư mục:</b>")
        v.addWidget(lb)
        self.edit = QLineEdit(folder)
        v.addWidget(self.edit)
        row = QHBoxLayout()
        b1 = QPushButton("📁 Chọn thư mục khác..."); b1.clicked.connect(self.pick)
        b2 = QPushButton("➕ Tạo thư mục mới..."); b2.clicked.connect(self.new_folder)
        b3 = QPushButton("📂 Mở thư mục"); b3.clicked.connect(self.open_dir)
        for b in (b1, b2, b3):
            row.addWidget(b)
        row.addStretch()
        v.addLayout(row)
        self.cb = QCheckBox("Hỏi lại mỗi lần bấm BẮT ĐẦU (bỏ tick: luôn lưu vào thư mục ở ô 'Thư mục lưu video')")
        self.cb.setChecked(ask_again)
        v.addWidget(self.cb)
        bb = QDialogButtonBox()
        ok = bb.addButton("🚀 BẮT ĐẦU", QDialogButtonBox.AcceptRole); pill(ok, "violet")
        bb.addButton("Hủy", QDialogButtonBox.RejectRole)
        bb.accepted.connect(self._ok); bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def pick(self):
        d = QFileDialog.getExistingDirectory(self, "Chọn thư mục lưu video", self.edit.text())
        if d:
            self.edit.setText(d)

    def new_folder(self):
        from PySide6.QtWidgets import QInputDialog
        import time as _t
        name, ok = QInputDialog.getText(self, "Tạo thư mục mới", "Tên thư mục mới (tạo bên trong thư mục đang chọn):",
                                        text=_t.strftime("Video_%Y-%m-%d_%H%M"))
        name = (name or "").strip().strip("\\/")
        if ok and name:
            bad = '<>:"|?*'
            name = "".join("_" if c in bad else c for c in name)
            self.edit.setText(str(Path(self.edit.text().strip() or Path.home()) / name))

    def open_dir(self):
        d = Path(self.edit.text().strip())
        if d.exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(d)))

    def _ok(self):
        d = self.edit.text().strip()
        if not d:
            QMessageBox.warning(self, "Thiếu thư mục", "Hãy chọn thư mục lưu video")
            return
        try:
            Path(d).mkdir(parents=True, exist_ok=True)
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, "Không tạo được thư mục", f"{d}\n{e}")
            return
        self.accept()


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.s = Settings.load()
        self.jobs: list[Job] = []
        self.bridge = Bridge()
        self.bridge.updated.connect(self.on_job_update)
        self.bridge.finished.connect(self.on_finished)
        self.bridge.studio_log.connect(lambda m: (self.st_log.setText(m), self.statusBar().showMessage(m)))
        self.bridge.studio_done.connect(self.on_studio_done)
        self.bridge.studio_err.connect(self.on_studio_err)
        self.bridge.tool_log.connect(lambda m: self.statusBar().showMessage(m))
        self.bridge.tool_done.connect(self.on_tool_done)
        self.bridge.tool_err.connect(self.on_tool_err)
        self.bridge.img_done.connect(self.on_img_done)
        self.bridge.narr_log.connect(lambda m: (self.nr_btn.setText(m), self.statusBar().showMessage(m)))
        self.bridge.narr_done.connect(self.on_narr_done)
        self.narr_stop = False
        self.img_stop = False
        self.studio_stop = False
        self.runner = Runner(make_client, self.s,
                             self.bridge.updated.emit, self.bridge.finished.emit)
        fake = " [CHẾ ĐỘ GIẢ LẬP]" if os.environ.get("VEO_FAKE") == "1" else ""
        self.setWindowTitle(f"Veo Tool v{__version__} - Google Veo 3.1 (API hoặc Google Flow){fake}")
        self.resize(1360, 760)

        split = QSplitter()
        split.setContentsMargins(8, 8, 8, 0)
        left_scroll = QScrollArea(); left_scroll.setWidgetResizable(True)
        left_scroll.setWidget(self._build_left())  # màn hình thấp (768px) vẫn cuộn được
        left_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        split.addWidget(left_scroll)
        split.addWidget(self._build_right())
        split.setSizes([640, 620])
        self.setCentralWidget(split)
        self.statusBar().showMessage("Sẵn sàng")
        self.sp_threads.valueChanged.connect(self.update_cost)
        self.update_cost()
        self.bridge.upd_found.connect(self.on_update_found)
        self.bridge.upd_err.connect(self.on_update_err)
        self.bridge.upd_progress.connect(self.on_update_progress)
        self.bridge.upd_downloaded.connect(self.on_update_downloaded)
        self.bridge.upd_dl_err.connect(self.on_update_dl_err)
        self.upd_dialog = None
        self.upd_cancel = False
        self.upd_busy = False
        QTimer.singleShot(800, self.show_last_update_result)
        if self.s.auto_check_update and os.environ.get("VEO_FAKE") != "1":
            QTimer.singleShot(4000, lambda: self.check_update(silent=True))

    # ---------- bên trái ----------
    def _build_left(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        self.tabs = QTabWidget()
        self.tabs.setUsesScrollButtons(True)  # màn hình nhỏ (1366px) vẫn vừa
        self.tabs.tabBar().setExpanding(False)
        ph = "Dán danh sách prompt vào đây\nMỗi dòng là một prompt\nNên dùng prompt tiếng Anh"

        self.tabs.addTab(self._build_studio(), "✨ Prompt AI")

        t = QWidget(); tl = QVBoxLayout(t)
        self.text_tab = t
        self.txt_prompts = prompt_box(ph)
        b = QPushButton("Nạp thư mục prompt (.txt, mỗi file một cảnh)…")
        b.clicked.connect(self.load_prompt_folder)
        self.chain_cb = QCheckBox("Nối cảnh: lấy ảnh cuối của cảnh trước làm ảnh đầu cảnh sau (chạy tuần tự)")
        tl.addWidget(b); tl.addWidget(self.txt_prompts); tl.addWidget(self.chain_cb)
        self.tabs.addTab(t, "📝 Text to Video")

        t = QWidget(); tl = QVBoxLayout(t)
        self.img_list = ImageList("Chọn TẤT CẢ ảnh (tự sắp theo tên)…")
        self.img_prompts = prompt_box("Mỗi dòng một prompt, gán lần lượt cho ảnh từ trên xuống")
        tl.addWidget(self.img_list); tl.addWidget(self.img_prompts)
        self.tabs.addTab(t, "🖼️ Image to Video")

        t = QWidget(); tl = QVBoxLayout(t)
        row = QHBoxLayout()
        self.se_start = ImageList("Ảnh bắt đầu…")
        self.se_end = ImageList("Ảnh kết thúc…")
        row.addWidget(self.se_start); row.addWidget(self.se_end)
        self.se_prompts = prompt_box("Mỗi dòng một prompt cho từng cặp ảnh đầu-cuối")
        tl.addLayout(row); tl.addWidget(self.se_prompts)
        self.tabs.addTab(t, "🎞️ Start-End")

        t = QWidget(); tl = QVBoxLayout(t)
        lb = QLabel(f"Tối đa {MAX_CHARACTERS} nhân vật. Mỗi video dùng tối đa 3 nhân vật được nhắc tên trong prompt. "
                    "Nên dùng ảnh nền trắng hoặc PNG không nền.")
        lb.setWordWrap(True)
        tl.addWidget(lb)
        self.char_table = QTableWidget(0, 2)
        self.char_table.setHorizontalHeaderLabels(["Tên nhân vật", "Ảnh"])
        self.char_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.char_table.cellDoubleClicked.connect(self._char_pick_image)
        row = QHBoxLayout()
        ba = QPushButton("+ Thêm nhân vật"); ba.clicked.connect(self.add_character)
        bd = QPushButton("Xóa nhân vật"); bd.clicked.connect(self.del_character)
        row.addWidget(ba); row.addWidget(bd)
        self.char_prompts = prompt_box("Mỗi dòng một prompt, nhắc TÊN nhân vật kèm hành động, bối cảnh")
        tl.addLayout(row); tl.addWidget(self.char_table); tl.addWidget(self.char_prompts)
        self.tabs.addTab(t, "🧩 Nhân vật")
        self.tabs.addTab(self._build_writer(), "✍️ Viết AI")
        self.tabs.addTab(self._build_imager(), "🎨 Tạo ảnh")
        self.tabs.addTab(self._build_narrator(), "🎙️ Thuyết minh")
        for c in self.s.characters:
            self.add_character(c.get("name", ""), c.get("image", ""))
        v.addWidget(self.tabs)

        for e in (self.txt_prompts, self.img_prompts, self.se_prompts, self.char_prompts):
            e.textChanged.connect(self.update_cost)
        self.tabs.currentChanged.connect(self.update_cost)

        row = QHBoxLayout()
        self.btn_start = QPushButton("🚀 BẮT ĐẦU TẠO VIDEO")
        pill(self.btn_start, "primary")
        self.btn_start.clicked.connect(self.start)
        self.btn_stop = QPushButton("■ Dừng"); pill(self.btn_stop, "stop")
        self.btn_stop.clicked.connect(self.stop)
        self.btn_stop.setEnabled(False)
        self.btn_join = QPushButton("🎬 NỐI VIDEO")
        pill(self.btn_join, "green")
        self.btn_join.clicked.connect(self.join_videos)
        row.addWidget(self.btn_start, 2); row.addWidget(self.btn_join, 1); row.addWidget(self.btn_stop, 1)
        v.addLayout(row)

        g = QGroupBox("Tùy chọn tạo video")
        f = QFormLayout(g)
        self.cb_source = QComboBox()
        for k, label in SOURCES:
            self.cb_source.addItem(label, k)
        self.cb_source.setCurrentIndex(max(0, self.cb_source.findData(self.s.video_source)))
        self.btn_flow_open = QPushButton("🌐 MỞ FLOW / ĐĂNG NHẬP"); pill(self.btn_flow_open, "green")
        self.btn_flow_open.clicked.connect(self.open_flow)
        self.btn_flow_snap = QPushButton("🔍 Ghi lại trang Flow")
        self.btn_flow_snap.setToolTip("Chụp màn hình + thông tin trang Flow vào thư mục lưu video, gửi để sửa khi Flow đổi giao diện")
        self.btn_flow_snap.clicked.connect(self.snap_flow)
        f.addRow("Nguồn tạo video:", self.cb_source)
        self.flow_row = QWidget(); rs = QHBoxLayout(self.flow_row); rs.setContentsMargins(0, 0, 0, 0)
        rs.addWidget(self.btn_flow_open, 2); rs.addWidget(self.btn_flow_snap, 1)
        f.addRow(self.flow_row)
        self.flow_hint = QLabel("Model, tỷ lệ, số video mỗi prompt (để 1) chọn NGAY TRÊN TRANG FLOW. "
                                "Tool dán prompt, bấm Tạo, tải video về.")
        self.flow_hint.setWordWrap(True); self.flow_hint.setObjectName("muted")
        f.addRow(self.flow_hint)
        self.cb_model = QComboBox()
        for k, m in MODELS.items():
            self.cb_model.addItem(m["label"], k)
        self.cb_model.setCurrentIndex(max(0, self.cb_model.findData(self.s.model)))
        self.cb_res = QComboBox(); self.cb_res.addItems(RESOLUTIONS); self.cb_res.setCurrentText(self.s.resolution)
        self.cb_dur = QComboBox(); self.cb_dur.addItems([f"{d} giây" for d in DURATIONS])
        self.cb_dur.setCurrentText(f"{self.s.duration} giây")
        self.cb_aspect = QComboBox(); self.cb_aspect.addItems(list(ASPECTS))
        self.cb_aspect.setCurrentIndex(list(ASPECTS.values()).index(self.s.aspect) if self.s.aspect in ASPECTS.values() else 0)
        self.sp_start = QSpinBox(); self.sp_start.setRange(1, 9999); self.sp_start.setPrefix("Cảnh bắt đầu số ")
        self.sp_threads = QSpinBox(); self.sp_threads.setRange(1, 10); self.sp_threads.setValue(self.s.concurrency)
        self.sp_threads.setSuffix(" luồng cùng lúc")
        r1 = QHBoxLayout()
        for x in (self.cb_res, self.cb_dur, self.cb_aspect):
            r1.addWidget(x)
        for x in (self.cb_model, self.cb_res, self.cb_dur):
            x.currentIndexChanged.connect(self.update_cost)
        self.out_edit = QLineEdit(self.s.output_dir)
        bo = QPushButton("📁"); bo.clicked.connect(self.pick_output)
        self.cb_ask_out = QCheckBox("Hỏi mỗi lần"); self.cb_ask_out.setChecked(self.s.ask_output_dir)
        self.cb_ask_out.setToolTip("Tick: mỗi lần bấm BẮT ĐẦU sẽ hỏi lưu video vào thư mục nào")
        self.cb_ask_out.toggled.connect(lambda v: (setattr(self.s, "ask_output_dir", v), self.s.save()))
        r2 = QHBoxLayout(); r2.addWidget(self.out_edit); r2.addWidget(bo); r2.addWidget(self.cb_ask_out)
        bs = QPushButton("⚙ CÀI ĐẶT"); pill(bs, "cyan"); bs.clicked.connect(self.open_settings)
        self.cost_lbl = QLabel()
        f.addRow("Model:", self.cb_model)
        f.addRow("Chất lượng:", r1)
        r3 = QHBoxLayout(); r3.addWidget(self.sp_start); r3.addWidget(self.sp_threads)
        f.addRow("Đánh số / luồng:", r3)
        f.addRow("Thư mục lưu video:", r2)
        f.addRow(bs, self.cost_lbl)
        v.addWidget(g)
        self.cb_source.currentIndexChanged.connect(self._source_changed)
        self._source_changed()
        return w

    # ---------- Google Flow ----------
    def is_flow(self) -> bool:
        return hasattr(self, "cb_source") and self.cb_source.currentData() == "flow"

    def _source_changed(self, *_):
        flow = self.is_flow()
        for wdg in (self.cb_model, self.cb_res, self.cb_dur):
            wdg.setEnabled(not flow)
        self.flow_row.setVisible(flow)
        self.flow_hint.setVisible(flow)
        self.sp_threads.blockSignals(True)
        if flow:
            self.sp_threads.setRange(1, 4)
            self.sp_threads.setValue(max(1, min(4, self.s.flow_parallel)))
        else:
            self.sp_threads.setRange(1, 10)
            self.sp_threads.setValue(self.s.concurrency)
        self.sp_threads.blockSignals(False)
        self.update_cost()

    def open_flow(self):
        self.collect_settings()
        try:
            msg = open_flow_browser(self.s)
        except Exception as e:
            QMessageBox.warning(self, "Không mở được Flow", str(e))
            return
        self.statusBar().showMessage(msg)
        QMessageBox.information(
            self, "Đăng nhập Google Flow",
            msg + "\n\nTrong cửa sổ Chrome vừa mở:\n"
            "1. Đăng nhập tài khoản Google có gói AI Pro/Ultra (chỉ cần làm lần đầu).\n"
            "2. Mở hoặc tạo 1 project Flow.\n"
            "3. Chọn model (vd Veo 3.1 Fast), tỷ lệ khung hình, số video mỗi prompt = 1.\n"
            "   Image to Video: chuyển ô nhập sang chế độ 'Frames to Video'.\n"
            "4. Quay lại tool, dán prompt và bấm BẮT ĐẦU TẠO VIDEO.\n\n"
            "Đừng đóng cửa sổ Chrome đó khi tool đang chạy (có thể thu nhỏ).")

    def snap_flow(self):
        self.collect_settings()
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            d = snapshot_flow(self.s, self.s.output_dir)
        except Exception as e:
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, "Không ghi lại được", f"{e}\n\nHãy bấm 🌐 MỞ FLOW trước.")
            return
        QApplication.restoreOverrideCursor()
        QMessageBox.information(self, "Đã ghi lại trang Flow",
                                f"Đã lưu vào:\n{d}\n\nGửi 2 file man_hinh.png và thong_tin.json trong thư mục này để sửa.")
        QDesktopServices.openUrl(QUrl.fromLocalFile(d))

    # ---------- bên phải ----------
    def _build_right(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        self.btn_update = QPushButton("⬆ CẬP NHẬT"); pill(self.btn_update, "green")
        self.btn_update.setToolTip(f"Đang dùng v{__version__}. Bấm để kiểm tra và tự cài bản mới (giữ nguyên cài đặt).")
        self.btn_update.clicked.connect(lambda: self.check_update(silent=False))
        self.btn_update.setStyleSheet("padding: 6px 8px; font-size: 12px; font-weight: 700;")
        row.addWidget(self.btn_update)
        row.addStretch()
        for text, kind, fn in [("🎬 Nối video", "blue", self.join_videos),
                               ("↻ Tạo lại video", "lime", self.redo_selected),
                               ("⟳ Tạo lại video lỗi", "violet", self.redo_failed),
                               ("✂ Cắt ảnh cuối", "teal", self.cut_last_frames),
                               ("📁 Thư mục", "sky", self.open_output),
                               ("✕ Xóa kết quả", "red", self.clear_results)]:
            b = QPushButton(text)
            b.setStyleSheet("padding: 6px 6px; font-size: 12px;")
            pill(b, kind)
            b.clicked.connect(fn)
            row.addWidget(b)
        v.addLayout(row)

        card = QFrame(); card.setObjectName("card")
        cl = QVBoxLayout(card)
        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_guide())
        tw = QWidget(); tl = QVBoxLayout(tw); tl.setContentsMargins(0, 0, 0, 0)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Cảnh", "Trạng thái", "Prompt", "Ghi chú / File"])
        h = self.table.horizontalHeader()
        h.setSectionResizeMode(2, QHeaderView.Stretch)
        h.setSectionResizeMode(3, QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.cellDoubleClicked.connect(self.open_video)
        tl.addWidget(self.table)
        hint = QLabel("Bấm đúp một dòng để mở video · Chọn nhiều dòng (Ctrl/Shift) để tạo lại hoặc cắt ảnh cuối")
        hint.setObjectName("muted")
        tl.addWidget(hint)
        self.stack.addWidget(tw)
        cl.addWidget(self.stack)
        v.addWidget(card, 1)

        info = QGroupBox("Thông tin")
        gl = QGridLayout(info)
        self.info = {}
        for i, (k, label) in enumerate([("project", "Project:"), ("model", "Model:"), ("threads", "Số luồng:"),
                                         ("cost", "Chi phí lượt này:")]):
            r, c = divmod(i, 2)
            lk = QLabel(label); lk.setObjectName("infoKey")
            lv = QLabel("-"); lv.setObjectName("infoVal")
            gl.addWidget(lk, r, c * 2); gl.addWidget(lv, r, c * 2 + 1)
            self.info[k] = lv
        lk = QLabel("Tiến độ:"); lk.setObjectName("infoKey")
        self.progress = QProgressBar(); self.progress.setFormat("Chưa có video nào được tạo"); self.progress.setValue(0)
        self.progress.setMinimumHeight(22)
        gl.addWidget(lk, 2, 0); gl.addWidget(self.progress, 2, 1, 1, 3)
        gl.setColumnStretch(1, 1); gl.setColumnStretch(3, 1)
        v.addWidget(info)
        return w

    def _build_guide(self) -> QWidget:
        sa = QScrollArea(); sa.setWidgetResizable(True)
        inner = QWidget(); v = QVBoxLayout(inner)
        t = QLabel("📘  Hướng dẫn sử dụng"); t.setObjectName("guideTitle")
        v.addWidget(t)
        sections = [
            ("0) ✨ Tạo Prompt AI (chọn danh mục → 1 nút sang tạo video)", [
                "Bước 1: Chọn danh mục ngách (hoạt hình, ASMR, POV, timelapse, drama…), nhập ý tưởng và số cảnh.",
                "Bước 2: Bấm TẠO PROMPT. AI viết dàn ý, khóa phong cách + nhân vật cho đồng nhất, kèm thuyết minh .srt.",
                "Bước 3: Bấm '➡ CHUYỂN SANG TẠO VIDEO' hoặc '🚀 CHUYỂN & TẠO VIDEO NGAY'."]),
            ("🌐 Dùng Google Flow (tài khoản Pro/Ultra, không trả tiền theo giây)", [
                "Bước 1: 'Nguồn tạo video' chọn 🌐 Google Flow → bấm 🌐 MỞ FLOW / ĐĂNG NHẬP.",
                "Bước 2: Trong Chrome vừa mở: đăng nhập (lần đầu), mở 1 project, chọn model, tỷ lệ, số video mỗi prompt = 1.",
                "Bước 3: Dán prompt (Text to Video) hoặc chọn ảnh + prompt (Image to Video, trên Flow chọn 'Frames to Video') → BẮT ĐẦU.",
                "Bắt đầu với 1 video cùng lúc. Chạy ổn rồi mới tăng lên 2–3. Flow đổi giao diện mà bị lỗi: bấm 🔍 Ghi lại trang Flow và gửi."]),
            ("1) Tạo video từ chữ hàng loạt (Text to Video)", [
                "Bước 1: Dán prompt, mỗi dòng một prompt, hoặc bấm 'Nạp thư mục prompt' để nạp Scene_001.txt, Scene_002.txt…",
                "Bước 2: Chọn model, 1080p, 8 giây, tỷ lệ khung hình, số luồng (mặc định 5) rồi bấm BẮT ĐẦU.",
                "Tick 'Nối cảnh' để lấy ảnh cuối cảnh trước làm ảnh đầu cảnh sau (chạy lần lượt)."]),
            ("2) Tạo video từ ảnh hàng loạt (Image to Video)", [
                "Bước 1: Chọn TẤT CẢ ảnh (tự sắp xếp theo TÊN FILE ẢNH).",
                "Bước 2: Dán HÀNG LOẠT prompt, mỗi dòng gán cho một ảnh từ trên xuống.",
                "LƯU Ý: Bấm đúp vào ảnh trong danh sách để chọn ảnh thay thế."]),
            ("3) Tạo video từ ảnh đầu–cuối (Start-End)", [
                "Bước 1: Chọn ảnh bắt đầu (tool tự cắt chuẩn tỷ lệ).",
                "Bước 2: Chọn ảnh kết thúc (số lượng phải bằng số ảnh bắt đầu).",
                "Bước 3: Nhập prompt cho từng cặp ảnh, mỗi dòng một prompt."]),
            ("4) Đồng bộ nhân vật", [
                "Bước 1: Thêm ảnh nhân vật, tối đa 10 nhân vật, đặt tên (nên > 4 ký tự).",
                "Bước 2: Mỗi dòng một prompt, nhắc TÊN nhân vật kèm hành động, bối cảnh.",
                "LƯU Ý: Mỗi video dùng tối đa 3 nhân vật. Nên dùng ảnh nền trắng hoặc PNG không nền."]),
            ("5) Nối video & xử lý kết quả", [
                "🎬 Nối video: tick chọn video, sắp thứ tự rồi xuất thành 1 file.",
                "↻ Tạo lại video: chọn dòng rồi bấm để tạo lại · ⟳ Tạo lại video lỗi: chạy lại mọi cảnh lỗi.",
                "✂ Cắt ảnh cuối: lưu khung hình cuối của video để dùng làm ảnh đầu cho cảnh sau."]),
            ("7) 🎙️ Thuyết minh giọng AI", [
                "Nối video xong, tool hỏi có thêm thuyết minh không → bấm Có.",
                "Chọn file Narration.srt (Prompt AI tự tạo) hoặc dán lời, chọn giọng (nam/nữ), bấm Nghe thử.",
                "Giọng Vbee: dán App ID + Token vào ⚙ Cài đặt, chọn Nguồn giọng = Vbee, bấm 🔄 Tải giọng Vbee.",
                "Bấm TẠO THUYẾT MINH: đọc từng câu đúng mốc thời gian, giữ tiếng gốc nhỏ lại, gắn phụ đề → *_thuyetminh.mp4."]),
            ("6) ✍️ Viết AI & 🎨 Tạo ảnh", [
                "Viết: SEO YouTube (tiêu đề, mô tả, tag, chương), kịch bản, ý tưởng theo ngách, bài SEO website, bài mạng xã hội, affiliate.",
                "Kết quả chuyển 1 nút sang Tạo Prompt AI, Text to Video hoặc Tạo ảnh.",
                "Tạo ảnh hàng loạt bằng Nano Banana (thumbnail, ảnh nhân vật, ảnh bán hàng) rồi 1 nút sang Image to Video."]),
        ]
        for title, steps in sections:
            c = QFrame(); c.setObjectName("guideCard")
            cl = QVBoxLayout(c)
            lt = QLabel(title); lt.setObjectName("secTitle"); cl.addWidget(lt)
            for st in steps:
                l = QLabel("• " + st); l.setObjectName("step"); l.setWordWrap(True); cl.addWidget(l)
            v.addWidget(c)
        v.addStretch()
        sa.setWidget(inner)
        return sa

    def refresh_info(self):
        if not hasattr(self, "info"):
            return
        self.info["project"].setText(self.s.project_id or ("(giả lập)" if os.environ.get("VEO_FAKE") == "1" else "chưa cài đặt"))
        self.info["model"].setText(self.cb_model.currentText())
        if self.is_flow():
            self.info["project"].setText("Google Flow (tài khoản của bạn)")
            self.info["model"].setText("chọn trên trang Flow")
        self.info["threads"].setText(f"{self.sp_threads.value()} video cùng lúc")
        n = len(self.current_prompts())
        dur = int(self.cb_dur.currentText().split()[0])
        self.info["cost"].setText(f"credit Flow ({n} prompt)" if self.is_flow() else
                                  f"≈ ${estimate_cost(self.cb_model.currentData(), self.cb_res.currentText(), dur, n, self.s.generate_audio):.2f} ({n} prompt)")
        total = len(self.jobs)
        done = sum(j.status in (DONE, SKIPPED) for j in self.jobs)
        failed = sum(j.status == FAILED for j in self.jobs)
        self.progress.setMaximum(max(total, 1))
        self.progress.setValue(done)
        self.progress.setFormat(f"{done}/{total} xong · {failed} lỗi" if total else "Chưa có video nào được tạo")


    # ---------- Xưởng Prompt AI ----------
    def _build_studio(self) -> QWidget:
        t = QWidget(); v = QVBoxLayout(t)
        self.templates = all_templates()
        f = QFormLayout()
        self.st_tpl = QComboBox()
        for tp in self.templates:
            self.st_tpl.addItem(f"{tp['group']}  ›  {tp['name']}")
        self.st_tpl.setMaxVisibleItems(25)
        self.st_tpl.currentIndexChanged.connect(self._tpl_changed)
        self.st_style = QPlainTextEdit(); self.st_style.setMaximumHeight(60)
        self.st_style.setPlaceholderText("Mô tả phong cách hình ảnh (tự điền theo danh mục, sửa được)")
        self.st_idea = QPlainTextEdit(); self.st_idea.setMaximumHeight(80)
        self.st_idea.setPlaceholderText("Ý tưởng / chủ đề video. VD: Vì sao một số quốc gia không có biển vẫn giàu?")
        rt = QHBoxLayout(); rt.addWidget(self.st_tpl, 1)
        self.st_sample = QPushButton("📄 Mẫu prompt"); pill(self.st_sample, "sky")
        self.st_sample.setToolTip("Dán prompt mẫu THẬT của danh mục này: AI sẽ viết đúng cấu trúc của mẫu")
        self.st_sample.clicked.connect(self.open_sample_file)
        rt.addWidget(self.st_sample)
        f.addRow("Danh mục:", rt)
        f.addRow("Phong cách:", self.st_style)
        f.addRow("Ý tưởng:", self.st_idea)
        r = QHBoxLayout()
        self.st_n = QSpinBox(); self.st_n.setRange(1, 300); self.st_n.setValue(10); self.st_n.setSuffix(" cảnh")
        self.st_plang = QComboBox(); self.st_plang.addItems(["Prompt tiếng Anh", "Prompt tiếng Việt"])
        self.st_narr = QCheckBox("Thuyết minh"); self.st_narr.setChecked(True)
        self.st_nlang = QComboBox(); self.st_nlang.addItems(["Tiếng Việt", "English"])
        self.st_dialog = QCheckBox("Có lời thoại")
        from .viral import choices as viral_choices
        self.st_viral = QComboBox(); self.st_viral.addItems(viral_choices()); self.st_viral.setMaxVisibleItems(22)
        self.st_viral.setToolTip("20 công thức video viral (nguồn: skill viral-video-script của Nghề Content). "
                                 "Bật thì AI viết 3-5 câu mở đầu 3 giây, cảnh cuối có câu kéo bình luận, "
                                 "lưu KichBan_viral.txt")
        for x in (self.st_n, self.st_plang, self.st_dialog):
            r.addWidget(x)
        f.addRow("Cấu hình:", r)
        rn = QHBoxLayout(); rn.addWidget(self.st_narr); rn.addWidget(self.st_nlang); rn.addWidget(self.st_viral, 1)
        f.addRow("", rn)
        r2 = QHBoxLayout()
        self.st_extra = QLineEdit(); self.st_extra.setPlaceholderText("Yêu cầu thêm (không bắt buộc)")
        self.st_model = QComboBox(); self.st_model.setEditable(True); self.st_model.addItems(TEXT_MODELS)
        self.st_model.setToolTip("Model Gemini viết prompt (có thể gõ tên model khác)")
        r2.addWidget(self.st_extra, 3); r2.addWidget(self.st_model, 2)
        f.addRow("Thêm:", r2)
        v.addLayout(f)
        r3 = QHBoxLayout()
        self.st_btn = QPushButton("✨ TẠO PROMPT"); pill(self.st_btn, "primary"); self.st_btn.clicked.connect(self.run_studio)
        self.st_stop = QPushButton("■ Dừng"); pill(self.st_stop, "stop"); self.st_stop.setEnabled(False)
        self.st_stop.clicked.connect(lambda: setattr(self, "studio_stop", True))
        r3.addWidget(self.st_btn, 2); r3.addWidget(self.st_stop, 1)
        v.addLayout(r3)
        self.st_log = QLabel("Chọn danh mục, nhập ý tưởng rồi bấm TẠO PROMPT. Kết quả mỗi dòng là một cảnh, sửa được.")
        self.st_log.setObjectName("muted"); self.st_log.setWordWrap(True)
        v.addWidget(self.st_log)
        self.st_output = prompt_box("Prompt AI tạo ra sẽ hiện ở đây (mỗi dòng một cảnh)")
        self.st_output.textChanged.connect(self.update_cost)
        v.addWidget(self.st_output, 1)
        r4 = QHBoxLayout()
        b1 = QPushButton("➡ CHUYỂN SANG TẠO VIDEO"); pill(b1, "green"); b1.clicked.connect(self.send_to_video)
        b2 = QPushButton("🚀 CHUYỂN && TẠO VIDEO NGAY"); pill(b2, "cyan"); b2.clicked.connect(self.send_and_start)
        r4.addWidget(b1); r4.addWidget(b2)
        v.addLayout(r4)
        self._tpl_changed(0)
        return t

    def _tpl_changed(self, i):
        self.st_style.setPlainText(self.templates[i]["guide"])
        from .samples import load_samples
        n = len(load_samples(self.templates[i]["name"]))
        if hasattr(self, "st_sample"):
            self.st_sample.setText(f"📄 Mẫu prompt ({n})" if n else "📄 Mẫu prompt (chưa có)")

    def open_sample_file(self):
        from .samples import ensure_user_file
        tp = self.templates[self.st_tpl.currentIndex()]
        f = ensure_user_file(tp["name"])
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(f)))
        QMessageBox.information(self, "Mẫu prompt", f"Đã mở file mẫu của danh mục «{tp['name']}»:\n{f}\n\n"
                                "Dán 1-3 prompt mẫu thật (mỗi prompt cách nhau 1 dòng trống), lưu file, "
                                "rồi bấm TẠO PROMPT. AI sẽ viết theo đúng cấu trúc của mẫu.")
        self._tpl_changed(self.st_tpl.currentIndex())

    def run_studio(self):
        self.collect_settings()
        idea = self.st_idea.toPlainText().strip()
        if not idea:
            QMessageBox.warning(self, "Thiếu ý tưởng", "Hãy nhập ý tưởng / chủ đề video")
            return
        if not self._text_ready():
            return
        tp = self.templates[self.st_tpl.currentIndex()]
        req = StudioRequest(idea=idea, template_name=tp["name"], style_guide=self.st_style.toPlainText().strip(),
                            scenes=self.st_n.value(), seconds=self.s.duration, aspect=self.s.aspect,
                            prompt_lang="English" if self.st_plang.currentIndex() == 0 else "Vietnamese",
                            narration_lang=self.st_nlang.currentText(), narration=self.st_narr.isChecked(),
                            dialogue=self.st_dialog.isChecked(), extra=self.st_extra.text().strip(),
                            viral=self.st_viral.currentText())
        model = self.st_model.currentText().strip()
        self.studio_stop = False
        self.st_btn.setEnabled(False); self.st_stop.setEnabled(True)
        import threading

        def work():
            try:
                res = PromptStudio(self.s, model).run(req, log=self.bridge.studio_log.emit,
                                                      should_stop=lambda: self.studio_stop)
                self.bridge.studio_done.emit(res)
            except Exception as e:
                self.bridge.studio_err.emit(str(e)[:1500])
        threading.Thread(target=work, daemon=True).start()

    def on_studio_done(self, res):
        self.st_btn.setEnabled(True); self.st_stop.setEnabled(False)
        self.st_output.setPlainText("\n".join(res.prompts))
        import re, time
        slug = re.sub(r"[^\w]+", "_", res.title or "kich_ban").strip("_")[:40] or "kich_ban"
        folder = Path(self.s.output_dir) / f"KichBan_{slug}_{time.strftime('%Y%m%d_%H%M')}"
        try:
            res.save(folder, self.s.duration)
            if (folder / "Narration.srt").exists():
                self.nr_srt.setText(str(folder / "Narration.srt"))
            msg = f"Đã tạo {len(res.prompts)} prompt · đã lưu PROMPTS + thuyết minh .srt vào {folder}"
            if res.viral:
                msg += " · Công thức viral + câu mở đầu: xem KichBan_viral.txt"
            if res.characters:
                msg += (" · Nhân vật cố định (chèn nguyên văn vào mọi cảnh, xem NhanVat.txt): "
                        + ", ".join(c["name"] for c in res.characters))
        except Exception as e:
            msg = f"Đã tạo {len(res.prompts)} prompt (không lưu được file: {e})"
        self.st_log.setText(msg); self.statusBar().showMessage(msg)

    def on_studio_err(self, err):
        self.st_btn.setEnabled(True); self.st_stop.setEnabled(False)
        self.st_log.setText("Lỗi: " + err.split("\n")[0])
        self._gemini_error("Lỗi tạo prompt", err)

    def _gemini_error(self, title, err):
        """Báo lỗi Gemini; nếu cần dán key thì có nút mở trang lấy key + mở Cài đặt."""
        if "aistudio.google.com" not in err:
            QMessageBox.critical(self, title, err)
            return
        box = QMessageBox(QMessageBox.Warning, title, err, parent=self)
        b_web = box.addButton("🌐 Mở trang lấy key", QMessageBox.ActionRole)
        b_set = box.addButton("⚙ Mở Cài đặt để dán key", QMessageBox.AcceptRole)
        box.addButton("Đóng", QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is b_web:
            QDesktopServices.openUrl(QUrl("https://aistudio.google.com/apikey"))
            self.open_settings()
        elif box.clickedButton() is b_set:
            self.open_settings()

    def send_to_video(self):
        ps = parse_prompt_lines(self.st_output.toPlainText())
        if not ps:
            QMessageBox.information(self, "Chưa có prompt", "Hãy tạo prompt trước")
            return False
        self.txt_prompts.setPlainText("\n".join(ps))
        self.tabs.setCurrentWidget(self.text_tab)
        self.statusBar().showMessage(f"Đã chuyển {len(ps)} prompt sang Text to Video")
        return True

    def send_and_start(self):
        if self.send_to_video():
            self.start()

    # ---------- Công cụ viết AI ----------
    def _build_writer(self) -> QWidget:
        t = QWidget(); v = QVBoxLayout(t)
        r = QHBoxLayout()
        self.wr_tool = QComboBox(); self.wr_tool.addItems(list(WRITING_TOOLS))
        self.wr_lang = QComboBox(); self.wr_lang.addItems(LANGS)
        self.wr_model = QComboBox(); self.wr_model.setEditable(True); self.wr_model.addItems(TEXT_MODELS)
        r.addWidget(self.wr_tool, 3); r.addWidget(self.wr_lang, 1); r.addWidget(self.wr_model, 2)
        v.addLayout(r)
        self.wr_input = QPlainTextEdit(); self.wr_input.setMaximumHeight(120)
        v.addWidget(self.wr_input)
        self.wr_tool.currentTextChanged.connect(lambda k: self.wr_input.setPlaceholderText(WRITING_TOOLS[k][0]))
        self.wr_input.setPlaceholderText(WRITING_TOOLS[self.wr_tool.currentText()][0])
        self.wr_btn = QPushButton("✍️ VIẾT NỘI DUNG"); pill(self.wr_btn, "primary"); self.wr_btn.clicked.connect(self.run_writer)
        v.addWidget(self.wr_btn)
        self.wr_output = prompt_box("Kết quả sẽ hiện ở đây (sửa được)")
        v.addWidget(self.wr_output, 1)
        g2 = QGridLayout()
        for i, (text, kind, fn) in enumerate([
                ("➡ Dùng làm prompt video", "green", self.writer_to_video),
                ("➡ Làm ý tưởng cho Prompt AI", "violet", self.writer_to_studio),
                ("➡ Sang Tạo ảnh", "blue", self.writer_to_images),
                ("📋 Sao chép", "sky", lambda: QApplication.clipboard().setText(self.wr_output.toPlainText())),
                ("💾 Lưu file", "teal", self.save_writer)]):
            b = QPushButton(text); pill(b, kind); b.clicked.connect(fn); g2.addWidget(b, i // 3, i % 3)
        v.addLayout(g2)
        return t

    def run_writer(self):
        self.collect_settings()
        text = self.wr_input.toPlainText().strip()
        if not text:
            QMessageBox.warning(self, "Thiếu nội dung", "Hãy nhập nội dung đầu vào")
            return
        if not self._text_ready():
            return
        tool, lang, model = self.wr_tool.currentText(), self.wr_lang.currentText(), self.wr_model.currentText().strip()
        self.wr_btn.setEnabled(False)
        import threading

        def work():
            try:
                self.bridge.tool_done.emit(run_writing_tool(self.s, model, tool, text, lang, log=self.bridge.tool_log.emit))
            except Exception as e:
                self.bridge.tool_err.emit(str(e)[:1500])
        threading.Thread(target=work, daemon=True).start()

    def on_tool_done(self, text):
        self.wr_btn.setEnabled(True)
        self.wr_output.setPlainText(text)
        self.statusBar().showMessage("Đã viết xong")

    def on_tool_err(self, err):
        self.wr_btn.setEnabled(True)
        self._gemini_error("Lỗi", err)

    def save_writer(self):
        import time
        default = str(Path(self.s.output_dir) / f"{self.wr_tool.currentText().split(':')[0].strip()}_{time.strftime('%Y%m%d_%H%M')}.md")
        p, _ = QFileDialog.getSaveFileName(self, "Lưu nội dung", default, "Markdown (*.md);;Text (*.txt)")
        if p:
            Path(p).parent.mkdir(parents=True, exist_ok=True)
            Path(p).write_text(self.wr_output.toPlainText(), encoding="utf-8")
            self.statusBar().showMessage(f"Đã lưu {p}")

    def writer_to_studio(self):
        self.st_idea.setPlainText(self.wr_output.toPlainText().strip()[:4000])
        self.tabs.setCurrentIndex(0)

    def writer_to_video(self):
        ps = parse_prompt_lines(self.wr_output.toPlainText())
        if ps:
            self.txt_prompts.setPlainText("\n".join(ps))
            self.tabs.setCurrentWidget(self.text_tab)

    def writer_to_images(self):
        ps = parse_prompt_lines(self.wr_output.toPlainText())
        if ps:
            self.im_prompts.setPlainText("\n".join(ps))
            self.tabs.setCurrentWidget(self.image_tool_tab)

    def _text_ready(self) -> bool:
        """Tạo Prompt / Viết AI: đủ khi có key Gemini miễn phí HOẶC Google Cloud."""
        from .gemini_text import no_key_message, text_ready
        if os.environ.get("VEO_FAKE") == "1" or text_ready(self.s):
            return True
        QMessageBox.information(self, "Cần key Gemini (miễn phí)", no_key_message())
        self.open_settings()
        return False

    def _cloud_ready(self) -> bool:
        if not self.s.project_id and not self.s.credentials_file and os.environ.get("VEO_FAKE") != "1":
            QMessageBox.information(self, "Thiếu cài đặt", "Hãy nhập Project ID Google Cloud trong ⚙ Cài đặt.")
            self.open_settings()
            return False
        return True

    # ---------- Tạo ảnh AI ----------
    def _build_imager(self) -> QWidget:
        t = QWidget(); v = QVBoxLayout(t)
        self.image_tool_tab = t
        r = QHBoxLayout()
        self.im_model = QComboBox()
        for k, m in IMAGE_MODELS.items():
            self.im_model.addItem(m["label"], k)
        self.im_aspect = QComboBox(); self.im_aspect.addItems(["16:9", "9:16", "1:1", "4:3", "3:4"])
        self.im_thumb = QCheckBox("Kiểu thumbnail YouTube")
        r.addWidget(self.im_model, 3); r.addWidget(self.im_aspect, 1); r.addWidget(self.im_thumb, 2)
        v.addLayout(r)
        self.im_prompts = prompt_box("Mỗi dòng một prompt ảnh (nên dùng tiếng Anh). Ảnh lưu thành Anh_001.png, Anh_002.png…\n"
                                     "Dùng để: ảnh nhân vật, ảnh đầu cho Image to Video, thumbnail, ảnh bán hàng")
        self.im_prompts.textChanged.connect(self._img_cost)
        self.im_model.currentIndexChanged.connect(self._img_cost)
        v.addWidget(self.im_prompts, 1)
        r2 = QHBoxLayout()
        self.im_btn = QPushButton("🎨 TẠO ẢNH"); pill(self.im_btn, "primary"); self.im_btn.clicked.connect(self.run_images)
        self.im_stop_btn = QPushButton("■ Dừng"); pill(self.im_stop_btn, "stop"); self.im_stop_btn.setEnabled(False)
        self.im_stop_btn.clicked.connect(lambda: setattr(self, "img_stop", True))
        self.im_cost = QLabel(); self.im_cost.setObjectName("muted")
        r2.addWidget(self.im_btn, 2); r2.addWidget(self.im_stop_btn, 1); r2.addWidget(self.im_cost, 2)
        v.addLayout(r2)
        self.im_list = QListWidget(); self.im_list.setMaximumHeight(130)
        self.im_list.itemDoubleClicked.connect(lambda it: QDesktopServices.openUrl(QUrl.fromLocalFile(it.data(Qt.UserRole) or "")))
        v.addWidget(self.im_list)
        r3 = QHBoxLayout()
        b1 = QPushButton("➡ CHUYỂN SANG IMAGE TO VIDEO"); pill(b1, "green"); b1.clicked.connect(self.images_to_video)
        b2 = QPushButton("➡ Làm ảnh nhân vật"); pill(b2, "violet"); b2.clicked.connect(self.images_to_characters)
        r3.addWidget(b1, 2); r3.addWidget(b2, 1)
        v.addLayout(r3)
        self.generated_images: list[str] = []
        self._img_cost()
        return t

    def _img_cost(self, *_):
        n = len(parse_prompt_lines(self.im_prompts.toPlainText()))
        price = IMAGE_MODELS.get(self.im_model.currentData(), {}).get("price", 0)
        self.im_cost.setText(f"{n} ảnh · ≈ ${n * price:.2f}")

    def run_images(self):
        self.collect_settings()
        ps = parse_prompt_lines(self.im_prompts.toPlainText())
        if not ps:
            QMessageBox.warning(self, "Thiếu prompt", "Chưa có prompt ảnh nào")
            return
        from .gemini_text import api_key
        if not api_key(self.s) and not self._cloud_ready():
            return
        if self.im_thumb.isChecked():
            ps = [p + ", eye-catching YouTube thumbnail, bold composition, high contrast, vivid colors, expressive "
                  "subject, clean background, no text" for p in ps]
        import time, threading
        folder = Path(self.s.output_dir) / f"Anh_{time.strftime('%Y%m%d_%H%M%S')}"
        model, aspect = self.im_model.currentData(), self.im_aspect.currentText()
        self.img_stop = False
        self.im_btn.setEnabled(False); self.im_stop_btn.setEnabled(True)
        self.im_list.clear()

        def work():
            try:
                res = generate_images(self.s, model, ps, aspect, folder, log=self.bridge.tool_log.emit,
                                      should_stop=lambda: self.img_stop)
                self.bridge.img_done.emit(res)
            except Exception as e:
                self.bridge.img_done.emit([("", str(e)[:300])] * len(ps))
        threading.Thread(target=work, daemon=True).start()

    def on_img_done(self, res):
        from PySide6.QtWidgets import QListWidgetItem
        self.im_btn.setEnabled(True); self.im_stop_btn.setEnabled(False)
        self.generated_images = [p for p, _ in res if p]
        for i, (p, err) in enumerate(res, 1):
            it = QListWidgetItem(f"{i:03d}. " + (f"✅ {Path(p).name}" if p else f"❌ {err}"))
            it.setData(Qt.UserRole, p)
            self.im_list.addItem(it)
        ok = len(self.generated_images)
        self.statusBar().showMessage(f"Tạo ảnh xong: {ok}/{len(res)} thành công"
                                     + (f" · lưu tại {Path(self.generated_images[0]).parent}" if ok else ""))

    def images_to_video(self):
        if not self.generated_images:
            QMessageBox.information(self, "Chưa có ảnh", "Hãy tạo ảnh trước")
            return
        self.img_list.paths = list(self.generated_images)
        self.img_list.refresh()
        if not self.img_prompts.toPlainText().strip():
            self.img_prompts.setPlainText("\n".join("Gentle cinematic camera push-in, subtle natural motion, ambient sound"
                                                    for _ in self.generated_images))
        self.tabs.setCurrentIndex(2)
        self.statusBar().showMessage(f"Đã chuyển {len(self.generated_images)} ảnh sang Image to Video. Sửa prompt chuyển động rồi bấm BẮT ĐẦU.")

    def images_to_characters(self):
        for p in self.generated_images[:max(0, MAX_CHARACTERS - self.char_table.rowCount())]:
            self.add_character("", p)
        self.tabs.setCurrentIndex(4)
        self.statusBar().showMessage("Đã thêm ảnh vào bảng nhân vật. Hãy đặt tên cho từng nhân vật.")

    # ---------- Thuyết minh ----------
    def _build_narrator(self) -> QWidget:
        from PySide6.QtWidgets import QDoubleSpinBox, QSlider
        t = QWidget(); v = QVBoxLayout(t)
        self.narr_tab = t
        f = QFormLayout()
        self.nr_video = QLineEdit(); self.nr_video.setPlaceholderText("Video đã nối (NOI_video_full.mp4)")
        bv = QPushButton("📁"); bv.clicked.connect(lambda: self._pick_into(self.nr_video, "Video (*.mp4 *.mov)"))
        r = QHBoxLayout(); r.addWidget(self.nr_video); r.addWidget(bv)
        f.addRow("Video:", r)
        self.nr_srt = QLineEdit(); self.nr_srt.setPlaceholderText("File .srt (Prompt AI tự tạo Narration.srt). Để trống nếu dán chữ bên dưới")
        bs = QPushButton("📁"); bs.clicked.connect(lambda: self._pick_into(self.nr_srt, "Phụ đề (*.srt)"))
        r = QHBoxLayout(); r.addWidget(self.nr_srt); r.addWidget(bs)
        f.addRow("Lời thuyết minh:", r)
        v.addLayout(f)
        self.nr_text = prompt_box("Hoặc dán lời thuyết minh: mỗi dòng là lời của 1 cảnh (đọc theo độ dài cảnh đã chọn: "
                                  "4/6/8 giây)")
        self.nr_text.setMaximumHeight(110)
        v.addWidget(self.nr_text)
        f2 = QFormLayout()
        self.nr_provider = QComboBox()
        self.nr_provider.addItem("Vbee (giọng Việt)", "vbee")
        self.nr_provider.addItem("Google Chirp 3 HD", "google")
        self.nr_provider.setCurrentIndex(max(0, self.nr_provider.findData(self.s.tts_provider)))
        self.nr_lang = QComboBox(); self.nr_lang.addItems(list(LANG_CODES))
        self.nr_voice = QComboBox()
        self.nr_vb_refresh = QPushButton("🔄 Tải giọng Vbee"); pill(self.nr_vb_refresh, "sky")
        self.nr_vb_refresh.clicked.connect(self.refresh_vbee_voices)
        self.nr_rate = QDoubleSpinBox(); self.nr_rate.setRange(0.7, 1.4); self.nr_rate.setSingleStep(0.05)
        self.nr_rate.setValue(1.0); self.nr_rate.setPrefix("Tốc độ ×")
        self.nr_lang.currentTextChanged.connect(lambda *_: self._fill_voices())
        self.nr_provider.currentIndexChanged.connect(lambda *_: self._fill_voices())
        btest = QPushButton("▶ Nghe thử"); pill(btest, "sky"); btest.clicked.connect(self.preview_voice)
        r = QHBoxLayout(); r.addWidget(self.nr_provider, 2); r.addWidget(self.nr_lang, 1)
        f2.addRow("Nguồn giọng:", r)
        r = QHBoxLayout(); r.addWidget(self.nr_voice, 3); r.addWidget(self.nr_vb_refresh, 1)
        f2.addRow("Giọng đọc:", r)
        r = QHBoxLayout(); r.addWidget(self.nr_rate, 1); r.addWidget(btest, 1); r.addStretch(1)
        f2.addRow("", r)
        self._fill_voices()
        self.nr_vol = QSlider(Qt.Horizontal); self.nr_vol.setRange(0, 100); self.nr_vol.setValue(25)
        self.nr_vol_lbl = QLabel("25%")
        self.nr_vol.valueChanged.connect(lambda x: self.nr_vol_lbl.setText(f"{x}%"))
        self.nr_sub = QCheckBox("Gắn phụ đề (bật/tắt trong trình phát)"); self.nr_sub.setChecked(True)
        r = QHBoxLayout(); r.addWidget(self.nr_vol, 2); r.addWidget(self.nr_vol_lbl); r.addWidget(self.nr_sub, 2)
        f2.addRow("Tiếng gốc video:", r)
        v.addLayout(f2)
        r = QHBoxLayout()
        self.nr_btn = QPushButton("🎙️ TẠO THUYẾT MINH && GHÉP VÀO VIDEO"); pill(self.nr_btn, "primary")
        self.nr_btn.clicked.connect(self.run_narration)
        self.nr_stop = QPushButton("■ Dừng"); pill(self.nr_stop, "stop"); self.nr_stop.setEnabled(False)
        self.nr_stop.clicked.connect(lambda: setattr(self, "narr_stop", True))
        r.addWidget(self.nr_btn, 3); r.addWidget(self.nr_stop, 1)
        v.addLayout(r)
        note = QLabel("Vbee: nhập App ID + Token trong ⚙ Cài đặt, bấm 🔄 để tải giọng của tài khoản; trừ ký tự theo "
                      "gói Vbee của bạn. Google Chirp 3 HD: miễn phí 1 triệu ký tự/tháng, sau đó ≈ $30/1 triệu ký tự, "
                      "cần bật 'Cloud Text-to-Speech API'.")
        note.setObjectName("muted"); note.setWordWrap(True)
        v.addWidget(note)
        v.addStretch()
        return t

    def _pick_into(self, edit: QLineEdit, filt: str):
        p, _ = QFileDialog.getOpenFileName(self, "Chọn file", edit.text() or self.out_edit.text(), filt)
        if p:
            edit.setText(p)

    def _provider(self) -> str:
        return self.nr_provider.currentData() if hasattr(self, "nr_provider") else "google"

    def _fill_voices(self, *_):
        if not hasattr(self, "nr_voice"):
            return
        from .vbee import DEFAULT_VOICES, SPEED_RANGE, voice_label
        prev = self._voice_code()
        vb = self._provider() == "vbee"
        self.nr_voice.blockSignals(True)
        self.nr_voice.clear()
        self.nr_lang.setVisible(not vb)
        self.nr_vb_refresh.setVisible(vb)
        self.nr_voice.setEditable(vb)  # Vbee: dán được mã giọng (voice code) bất kỳ
        if vb:
            voices = self.s.vbee_voices or DEFAULT_VOICES
            for v in sorted(voices, key=lambda v: (str(v.get("gender", "")), str(v.get("name", "")))):
                self.nr_voice.addItem(voice_label(v), v["code"])
            self.nr_rate.setRange(*SPEED_RANGE)
        else:
            for label, name in voice_options(LANG_CODES[self.nr_lang.currentText()]):
                self.nr_voice.addItem(label, name)
            self.nr_rate.setRange(0.7, 1.4)
        i = self.nr_voice.findData(prev) if prev else -1
        if i >= 0:
            self.nr_voice.setCurrentIndex(i)
        self.nr_voice.blockSignals(False)
        if self.s.tts_provider != self._provider():
            self.s.tts_provider = self._provider()
            self.s.save()

    def _voice_code(self) -> str:
        if not hasattr(self, "nr_voice") or self.nr_voice.count() == 0 and not self.nr_voice.isEditable():
            return ""
        i = self.nr_voice.currentIndex()
        if self.nr_voice.isEditable() and self.nr_voice.currentText() != self.nr_voice.itemText(i):
            return self.nr_voice.currentText().strip()  # người dùng tự dán mã giọng
        return self.nr_voice.currentData() or self.nr_voice.currentText().strip()

    def refresh_vbee_voices(self):
        if not self._tts_ready():
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            from .vbee import VbeeTTS
            voices = VbeeTTS(self.s.vbee_app_id, self.s.vbee_token, self.s.vbee_webhook).list_voices("vi-VN")
        except Exception as e:
            QApplication.restoreOverrideCursor()
            QMessageBox.critical(self, "Lỗi Vbee", str(e)[:500])
            return
        QApplication.restoreOverrideCursor()
        if voices:
            self.s.vbee_voices = voices
            self.s.save()
            self._fill_voices()
        self.statusBar().showMessage(f"Đã tải {len(voices)} giọng Vbee tiếng Việt")

    def _tts_ready(self) -> bool:
        if self._provider() != "vbee":
            return self._cloud_ready()
        if os.environ.get("VEO_FAKE") == "1" or (self.s.vbee_app_id and self.s.vbee_token):
            return True
        QMessageBox.information(self, "Thiếu cài đặt Vbee", "Hãy nhập App ID và Token Vbee trong ⚙ Cài đặt.")
        self.open_settings()
        return bool(self.s.vbee_app_id and self.s.vbee_token)

    def _narr_cues(self):
        srt = self.nr_srt.text().strip()
        if srt:
            if not Path(srt).exists():
                raise FileNotFoundError(f"Không thấy file {srt}")
            return parse_srt(Path(srt).read_text(encoding="utf-8-sig", errors="replace"))
        return lines_to_cues(parse_prompt_lines(self.nr_text.toPlainText()), self.s.duration)

    def preview_voice(self):
        self.collect_settings()
        if not self._tts_ready():
            return
        try:
            cues = self._narr_cues()
        except Exception:
            cues = []
        vb = self._provider() == "vbee"
        text = cues[0][2] if cues else ("Xin chào, đây là giọng đọc thử." if vb or self.nr_lang.currentIndex() == 0
                                        else "Hello, this is a voice preview.")
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            from .narration import make_tts
            data = make_tts(self.s, self._provider()).synthesize(text, self._voice_code(), self.nr_rate.value())
            QApplication.restoreOverrideCursor()
            p = Path(self.s.output_dir) / "_work" / "nghe_thu.wav"
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(p)))
        except Exception as e:
            QApplication.restoreOverrideCursor()
            QMessageBox.critical(self, "Lỗi nghe thử", str(e)[:500])

    def run_narration(self):
        self.collect_settings()
        video = self.nr_video.text().strip()
        if not video or not Path(video).exists():
            QMessageBox.warning(self, "Thiếu video", "Hãy chọn video (thường là video đã nối)")
            return
        try:
            cues = self._narr_cues()
        except Exception as e:
            QMessageBox.warning(self, "Lỗi lời thuyết minh", str(e))
            return
        if not cues:
            QMessageBox.warning(self, "Thiếu lời", "Chưa có lời thuyết minh (chọn file .srt hoặc dán chữ)")
            return
        if not self._tts_ready():
            return
        out = str(Path(video).with_name(Path(video).stem + "_thuyetminh.mp4"))
        voice, rate, provider = self._voice_code(), self.nr_rate.value(), self._provider()
        if not voice:
            QMessageBox.warning(self, "Thiếu giọng", "Hãy chọn giọng đọc")
            return
        vol, sub = self.nr_vol.value() / 100, self.nr_sub.isChecked()
        s = copy.deepcopy(self.s)
        self.narr_stop = False
        self.nr_btn.setEnabled(False); self.nr_stop.setEnabled(True)
        import threading

        def work():
            try:
                wav = str(Path(s.output_dir) / "_work" / "thuyet_minh.wav")
                Path(wav).parent.mkdir(parents=True, exist_ok=True)
                build_narration(s, cues, voice, rate, wav, log=self.bridge.narr_log.emit,
                                should_stop=lambda: self.narr_stop, provider=provider)
                self.bridge.narr_log.emit("Đang ghép vào video…")
                mix_into_video(video, wav, out, vol, cues_to_srt(cues) if sub else None)
                self.bridge.narr_done.emit(out, "")
            except Exception as e:
                self.bridge.narr_done.emit("", str(e)[:500])
        threading.Thread(target=work, daemon=True).start()

    def on_narr_done(self, out, err):
        self.nr_btn.setEnabled(True); self.nr_stop.setEnabled(False)
        self.nr_btn.setText("🎙️ TẠO THUYẾT MINH && GHÉP VÀO VIDEO")
        if err:
            QMessageBox.critical(self, "Lỗi thuyết minh", err)
            self.statusBar().showMessage("Lỗi thuyết minh")
            return
        self.statusBar().showMessage(f"Đã tạo video có thuyết minh: {out}")
        QMessageBox.information(self, "Xong", f"Đã tạo video có thuyết minh:\n{out}")
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(out).parent)))

    # ---------- nhân vật ----------
    def add_character(self, name="", image=""):
        if self.char_table.rowCount() >= MAX_CHARACTERS:
            QMessageBox.warning(self, "Giới hạn", f"Tối đa {MAX_CHARACTERS} nhân vật")
            return
        if not isinstance(name, str):
            name = ""
        r = self.char_table.rowCount()
        self.char_table.insertRow(r)
        self.char_table.setItem(r, 0, QTableWidgetItem(name))
        it = QTableWidgetItem(image or "(bấm đúp để chọn ảnh)")
        it.setFlags(it.flags() & ~Qt.ItemIsEditable)
        self.char_table.setItem(r, 1, it)

    def del_character(self):
        r = self.char_table.currentRow()
        if r >= 0:
            self.char_table.removeRow(r)

    def _char_pick_image(self, r, c):
        if c != 1:
            return
        p, _ = QFileDialog.getOpenFileName(self, "Ảnh nhân vật", "", IMG_FILTER)
        if p:
            self.char_table.item(r, 1).setText(p)

    def characters(self) -> list[dict]:
        out = []
        for r in range(self.char_table.rowCount()):
            name = (self.char_table.item(r, 0).text() if self.char_table.item(r, 0) else "").strip()
            img = self.char_table.item(r, 1).text()
            if name and Path(img).suffix.lower() in IMAGE_EXTS:
                out.append({"name": name, "image": img})
        return out

    # ---------- tùy chọn ----------
    def collect_settings(self):
        s = self.s
        s.model = self.cb_model.currentData()
        s.resolution = self.cb_res.currentText()
        s.duration = int(self.cb_dur.currentText().split()[0])
        s.aspect = ASPECTS[self.cb_aspect.currentText()]
        s.output_dir = self.out_edit.text().strip()
        s.video_source = self.cb_source.currentData() if hasattr(self, "cb_source") else s.video_source
        if self.is_flow():
            s.flow_parallel = self.sp_threads.value()
        else:
            s.concurrency = self.sp_threads.value()
        s.characters = self.characters()
        s.save()

    def current_prompts(self) -> list[str]:
        boxes = [self.st_output, self.txt_prompts, self.img_prompts, self.se_prompts, self.char_prompts]
        if self.tabs.currentIndex() >= len(boxes):
            return []
        e = boxes[self.tabs.currentIndex()]
        return parse_prompt_lines(e.toPlainText())

    def update_cost(self, *_):
        n = len(self.current_prompts())
        model = self.cb_model.currentData() if hasattr(self, "cb_model") else self.s.model
        res = self.cb_res.currentText() if hasattr(self, "cb_res") else self.s.resolution
        dur = int(self.cb_dur.currentText().split()[0]) if hasattr(self, "cb_dur") else self.s.duration
        if hasattr(self, "cost_lbl"):
            if self.is_flow():
                self.cost_lbl.setText(f"{n} prompt · dùng credit Flow trong gói của bạn")
            else:
                self.cost_lbl.setText(f"{n} prompt · ước tính ≈ ${estimate_cost(model, res, dur, n, self.s.generate_audio):.2f}")
        if hasattr(self, "progress"):
            self.refresh_info()

    def pick_output(self):
        d = QFileDialog.getExistingDirectory(self, "Thư mục lưu video", self.out_edit.text())
        if d:
            self.out_edit.setText(d)
            self.s.output_dir = d
            self.s.save()  # nhớ ngay cho lần mở tool sau

    def open_settings(self):
        dlg = SettingsDialog(self.s, self)
        if dlg.exec():
            dlg.apply()
            self.s.save()
            self.update_cost()

    def load_prompt_folder(self):
        d = QFileDialog.getExistingDirectory(self, "Thư mục chứa Scene_001.txt, Scene_002.txt…")
        if d:
            ps = load_prompt_folder(d)
            self.txt_prompts.setPlainText("\n".join(ps))
            self.statusBar().showMessage(f"Đã nạp {len(ps)} prompt từ {d}")

    # ---------- chạy ----------
    def start(self):
        if self.runner.running:
            return
        self.collect_settings()
        flow = self.s.video_source == "flow"
        if not flow and not self.s.project_id and not self.s.credentials_file and os.environ.get("VEO_FAKE") != "1":
            QMessageBox.information(self, "Thiếu cài đặt", "Hãy nhập Project ID Google Cloud trong ⚙ Cài đặt.")
            self.open_settings()
            return
        if flow and self.tabs.currentIndex() in (3, 4):
            QMessageBox.information(self, "Chưa hỗ trợ trên Flow",
                                    "Chế độ Flow hiện làm được Text to Video và Image to Video. "
                                    "Start-End và Nhân vật hãy chọn nguồn Google Cloud API.")
            return
        if flow and not self.s.flow_warned:
            if QMessageBox.warning(self, "Lưu ý khi dùng Google Flow", FLOW_WARNING + "\n\nTiếp tục?",
                                   QMessageBox.Yes | QMessageBox.No) != QMessageBox.Yes:
                return
            self.s.flow_warned = True
            self.s.save()
        if self.tabs.currentIndex() >= 5:  # tab công cụ (viết, ảnh, thuyết minh)
            QMessageBox.information(self, "Chọn tab video", "Hãy chuyển sang một tab tạo video (Text/Image to Video…) "
                                    "hoặc dùng nút chuyển trong công cụ này.")
            return
        prompts = self.current_prompts()
        if not prompts:
            QMessageBox.warning(self, "Thiếu prompt", "Chưa có prompt nào")
            return
        if self.tabs.currentIndex() == 0:  # đang ở Xưởng Prompt: chuyển sang Text to Video rồi chạy
            self.send_to_video()
            prompts = self.current_prompts()
        mode = ["text", "text", "image", "startend", "character"][self.tabs.currentIndex()]
        if not self._ask_output_dir(len(prompts)):
            return
        try:
            jobs = build_jobs(mode, prompts, self.s,
                              images=self.img_list.paths if mode == "image" else self.se_start.paths,
                              end_images=self.se_end.paths, chain=mode == "text" and self.chain_cb.isChecked(),
                              start_index=self.sp_start.value())
        except ValueError as e:
            QMessageBox.warning(self, "Không khớp", str(e))
            return
        if not self._ask_existing(jobs):
            return
        secs = 8 if mode == "character" else self.s.duration
        cost = estimate_cost(self.s.model, self.s.resolution, secs, len(jobs), self.s.generate_audio)
        if not flow and os.environ.get("VEO_FAKE") != "1" and QMessageBox.question(
                self, "Xác nhận", f"Tạo {len(jobs)} video, chi phí ước tính ≈ ${cost:.2f}. Tiếp tục?") != QMessageBox.Yes:
            return
        self.jobs = jobs
        self.stack.setCurrentIndex(1)
        self.table.setRowCount(0)
        for j in jobs:
            self._add_row(j)
        self._run(jobs)

    def _ask_output_dir(self, count: int) -> bool:
        """Trước mỗi lượt: cho chọn nơi lưu video (nhớ cho lần sau)."""
        if not self.s.ask_output_dir or os.environ.get("VEO_FAKE") == "1":
            return True
        dlg = OutputFolderDialog(self.out_edit.text().strip() or self.s.output_dir, count, True, self)
        if not dlg.exec():
            return False
        d = dlg.edit.text().strip()
        self.out_edit.setText(d)
        self.s.output_dir = d
        self.s.ask_output_dir = dlg.cb.isChecked()
        self.cb_ask_out.setChecked(self.s.ask_output_dir)
        self.s.save()
        return True

    def _ask_existing(self, jobs) -> bool:
        """Thư mục đã có video trùng tên (Scene_001.mp4…): hỏi bỏ qua hay tạo mới, tránh 'Bỏ qua' cả loạt mà không biết."""
        if not self.s.skip_existing:
            return True
        tmp = Runner(make_client, self.s, lambda j: None, lambda: None)
        have = [j for j in jobs if tmp.output_path(j).exists() and tmp.output_path(j).stat().st_size > 0]
        if not have:
            return True
        names = ", ".join(tmp.output_path(j).name for j in have[:3]) + ("…" if len(have) > 3 else "")
        box = QMessageBox(self)
        box.setWindowTitle("Thư mục đã có video")
        box.setIcon(QMessageBox.Question)
        box.setText(f"{len(have)}/{len(jobs)} cảnh đã có video trong thư mục lưu ({names}).\n\n"
                    "• BỎ QUA: chỉ tạo các cảnh chưa có (chạy tiếp lần trước).\n"
                    "• TẠO MỚI: tạo lại tất cả, GHI ĐÈ file cũ.\n\n"
                    "Muốn giữ file cũ mà vẫn tạo mới: bấm Hủy, đổi 'Thư mục lưu video' hoặc 'Cảnh bắt đầu số'.")
        b_skip = box.addButton("BỎ QUA cảnh đã có", QMessageBox.AcceptRole)
        b_new = box.addButton("TẠO MỚI (ghi đè)", QMessageBox.DestructiveRole)
        box.addButton("Hủy", QMessageBox.RejectRole)
        box.setDefaultButton(b_skip)
        box.exec()
        if box.clickedButton() is b_skip:
            return True
        if box.clickedButton() is b_new:
            for j in jobs:
                j.force = True
            return True
        return False

    def _run(self, jobs):
        self.btn_start.setEnabled(False)
        self.btn_stop.setEnabled(True)
        self.btn_stop.setText("■ Dừng")
        self.statusBar().showMessage(f"Đang tạo {len(jobs)} video…")
        self.runner.start(jobs, self.s)
        self.sp_threads.setEnabled(False)  # số luồng chỉ áp dụng khi bấm BẮT ĐẦU
        self.sp_threads.setToolTip("Đổi số luồng sau khi chạy xong (hoặc Dừng rồi BẮT ĐẦU lại)")

    def stop(self):
        if not self.runner.running:
            return
        flow = self.is_flow()
        sent = sum(1 for j in self.jobs if j.status == RUNNING)
        where = "Flow (trừ credit Flow)" if flow else "Google (vẫn tính tiền)"
        box = QMessageBox(self)
        box.setWindowTitle("Dừng tạo video")
        box.setIcon(QMessageBox.Question)
        box.setText(f"Có {sent} video đã gửi lên {where} và đang tạo.\n\n"
                    "• DỪNG NGAY: tool thôi chờ, dừng liền. Video đã gửi vẫn được tạo xong "
                    + ("trên trang Flow, bạn xem/tải trực tiếp trong cửa sổ Flow." if flow else "nhưng tool không tải về.")
                    + "\n• CHỜ XONG RỒI DỪNG: không gửi thêm, tải nốt các video đang tạo rồi dừng.")
        b_now = box.addButton("⏹ DỪNG NGAY", QMessageBox.DestructiveRole)
        b_wait = None if self.runner.stopping else box.addButton("⏳ Chờ xong rồi dừng", QMessageBox.AcceptRole)
        box.addButton("Tiếp tục chạy", QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is b_now:
            self.runner.stop(); self.runner.stop()  # lần 2 = bỏ chờ ngay
            self.btn_stop.setEnabled(False)
            self.statusBar().showMessage("Đang dừng ngay…" + (" Cửa sổ Flow dùng bình thường được." if flow else ""))
        elif b_wait is not None and box.clickedButton() is b_wait:
            self.runner.stop()
            self.btn_stop.setText("⏹ Dừng ngay")
            self.statusBar().showMessage("Không gửi thêm. Đang chờ tải các video đã gửi… (bấm ⏹ Dừng ngay để thôi chờ)")

    def on_finished(self):
        self.sp_threads.setEnabled(True)
        self.btn_start.setEnabled(True)
        self.btn_stop.setEnabled(False)
        self.btn_stop.setText("■ Dừng")
        self.refresh_info()
        done = sum(j.status in (DONE, SKIPPED) for j in self.jobs)
        failed = sum(j.status == FAILED for j in self.jobs)
        self.statusBar().showMessage(f"Xong: {done} thành công, {failed} lỗi")

    # ---------- bảng kết quả ----------
    def _add_row(self, j: Job):
        r = self.table.rowCount()
        self.table.insertRow(r)
        self._fill_row(r, j)

    def _fill_row(self, r: int, j: Job):
        note = j.message if not j.output or j.message == Path(j.output).name else f"{j.message} · {Path(j.output).name}"
        vals = [f"{j.index:03d}", j.status, j.prompt, note]
        for c, val in enumerate(vals):
            it = QTableWidgetItem(val)
            it.setBackground(QColor(STATUS_COLORS.get(j.status, "#ffffff")))
            it.setToolTip(val)
            self.table.setItem(r, c, it)

    def on_job_update(self, j: Job):
        r = next((i for i, x in enumerate(self.jobs) if x is j), -1)
        if r >= 0:
            self._fill_row(r, j)
            self.refresh_info()

    def selected_jobs(self) -> list[Job]:
        rows = sorted({i.row() for i in self.table.selectedIndexes()})
        return [self.jobs[r] for r in rows if r < len(self.jobs)]

    def _rerun(self, jobs):
        if self.runner.running:
            QMessageBox.information(self, "Đang chạy", "Hãy đợi lượt hiện tại xong hoặc bấm Dừng")
            return
        if not jobs:
            QMessageBox.information(self, "Chưa chọn", "Không có video nào để tạo lại")
            return
        self.collect_settings()
        for j in jobs:
            j.status, j.message, j.output, j.force = PENDING, "", "", True
            self.on_job_update(j)
        self._run(jobs)

    def redo_selected(self):
        self._rerun(self.selected_jobs())

    def redo_failed(self):
        self._rerun([j for j in self.jobs if j.status == FAILED])

    def join_videos(self):
        files = [j.output for j in self.selected_jobs() if j.output and Path(j.output).exists()]
        if not files:
            files = [j.output for j in sorted(self.jobs, key=lambda x: x.index) if j.output and Path(j.output).exists()]
        dlg = JoinDialog(files, self.out_edit.text(), self)
        dlg.exec()
        if dlg.result_path:
            self.nr_video.setText(dlg.result_path)
            if QMessageBox.question(self, "Đã nối xong", f"Đã nối video:\n{dlg.result_path}\n\n"
                                    "Thêm thuyết minh giọng AI vào video này?") == QMessageBox.Yes:
                self.tabs.setCurrentWidget(self.narr_tab)
            else:
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(dlg.result_path).parent)))

    def cut_last_frames(self):
        jobs = [j for j in (self.selected_jobs() or self.jobs) if j.output and Path(j.output).exists()]
        if not jobs:
            QMessageBox.information(self, "Không có video", "Chưa có video nào xong để cắt ảnh cuối")
            return
        outdir = Path(self.s.output_dir) / "anh_cuoi"
        for j in jobs:
            extract_last_frame(j.output, str(outdir / f"{Path(j.output).stem}_cuoi.png"))
        self.statusBar().showMessage(f"Đã lưu {len(jobs)} ảnh cuối vào {outdir}")
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(outdir)))

    def open_video(self, r, _c):
        if r < len(self.jobs) and self.jobs[r].output:
            QDesktopServices.openUrl(QUrl.fromLocalFile(self.jobs[r].output))

    # ---------- Cập nhật ----------
    def show_last_update_result(self):
        r = updater.pop_last_result()
        if not r:
            return
        if r.get("ok"):
            QMessageBox.information(self, "Cập nhật xong",
                                    f"{r.get('message')}\n\nCài đặt, key và thư mục của bạn được giữ nguyên.")
        else:
            QMessageBox.warning(self, "Cập nhật chưa thành công",
                                f"{r.get('message')}\n\nNhật ký: {updater.config_dir() / updater.LOG_FILE}")

    def check_update(self, silent: bool = False):
        if self.upd_busy:
            return
        ok, why = updater.can_self_update()
        if not ok:
            if not silent:
                QMessageBox.information(self, "Không tự cập nhật được", why)
            return
        self.upd_busy = True
        if not silent:
            self.btn_update.setText("⏳ Đang kiểm tra...")
            self.statusBar().showMessage("Đang kiểm tra bản cập nhật...")
        import threading

        def work():
            try:
                info = updater.check_latest(self.s.update_url)
                self.bridge.upd_found.emit(info if updater.is_newer(info.version) else None, silent)
            except Exception as e:  # noqa: BLE001
                self.bridge.upd_err.emit(str(e), silent)
        threading.Thread(target=work, daemon=True).start()

    def _reset_update_btn(self, new_version: str = ""):
        self.upd_busy = False
        if new_version:
            self.btn_update.setText(f"⬆ CÓ BẢN MỚI v{new_version}")
        else:
            self.btn_update.setText("⬆ CẬP NHẬT")

    def on_update_err(self, err: str, silent: bool):
        self._reset_update_btn()
        if silent:
            return
        self.statusBar().showMessage("Kiểm tra cập nhật lỗi")
        box = QMessageBox(QMessageBox.Warning, "Không kiểm tra được bản mới", err, parent=self)
        b_zip = box.addButton("📦 Cập nhật từ file zip...", QMessageBox.ActionRole)
        box.addButton("Đóng", QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is b_zip:
            self.update_from_zip()

    def on_update_found(self, info, silent: bool):
        if info is None:
            self._reset_update_btn()
            if not silent:
                self.statusBar().showMessage(f"Đang dùng bản mới nhất (v{__version__})")
                box = QMessageBox(QMessageBox.Information, "Đã là bản mới nhất",
                                  f"Bạn đang dùng bản mới nhất: v{__version__}.", parent=self)
                b_zip = box.addButton("📦 Cập nhật từ file zip...", QMessageBox.ActionRole)
                box.addButton("OK", QMessageBox.AcceptRole)
                box.exec()
                if box.clickedButton() is b_zip:
                    self.update_from_zip()
            return
        self._reset_update_btn(info.version)
        if silent and info.version == self.s.skip_update_version:
            return
        notes = (info.notes or "").strip()
        if len(notes) > 1500:
            notes = notes[:1500] + "\n..."
        box = QMessageBox(self)
        box.setWindowTitle("Có bản cập nhật mới")
        box.setIcon(QMessageBox.Information)
        box.setText(f"Có bản mới v{info.version} (bạn đang dùng v{__version__}).\n\n"
                    "Bấm CẬP NHẬT NGAY: tool tự tải, tự đóng rồi mở lại bản mới (khoảng 1 phút). "
                    "Cài đặt, key và video của bạn giữ nguyên.")
        if notes:
            box.setDetailedText(notes)
        b_now = box.addButton("⬆ CẬP NHẬT NGAY", QMessageBox.AcceptRole)
        b_skip = box.addButton("Bỏ qua bản này", QMessageBox.DestructiveRole) if silent else None
        box.addButton("Để sau", QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is b_now:
            self.start_update_download(info)
        elif b_skip is not None and box.clickedButton() is b_skip:
            self.s.skip_update_version = info.version
            self.s.save()

    def _busy_for_update(self) -> bool:
        if self.runner.running:
            QMessageBox.information(self, "Đang tạo video",
                                    "Đang có video đang tạo. Hãy đợi xong (hoặc Dừng) rồi bấm Cập nhật.")
            return True
        return False

    def start_update_download(self, info):
        if self._busy_for_update():
            return
        self.upd_busy = True
        self.upd_cancel = False
        dlg = QProgressDialog(f"Đang tải bản v{info.version}...", "Hủy", 0, 100, self)
        dlg.setWindowTitle("Cập nhật Veo Tool")
        dlg.setWindowModality(Qt.WindowModal)
        dlg.setMinimumDuration(0)
        dlg.setValue(0)
        dlg.canceled.connect(lambda: setattr(self, "upd_cancel", True))
        self.upd_dialog = dlg
        import threading

        def work():
            try:
                p = updater.download(info, lambda g, t: self.bridge.upd_progress.emit(g, t),
                                     lambda: self.upd_cancel)
                self.bridge.upd_downloaded.emit(str(p))
            except Exception as e:  # noqa: BLE001
                self.bridge.upd_dl_err.emit(str(e))
        threading.Thread(target=work, daemon=True).start()

    def on_update_progress(self, got: int, total: int):
        if self.upd_dialog is None:
            return
        if total > 0:
            self.upd_dialog.setValue(min(99, int(got * 100 / total)))
        self.upd_dialog.setLabelText(f"Đang tải... {got / 1024:.0f} KB" + (f" / {total / 1024:.0f} KB" if total else ""))

    def on_update_dl_err(self, err: str):
        if self.upd_dialog:
            self.upd_dialog.close(); self.upd_dialog = None
        self._reset_update_btn()
        if not self.upd_cancel:
            QMessageBox.warning(self, "Tải bản cập nhật lỗi", err)

    def on_update_downloaded(self, path: str):
        if self.upd_dialog:
            self.upd_dialog.setValue(100); self.upd_dialog.close(); self.upd_dialog = None
        self.apply_update_zip(path)

    def update_from_zip(self):
        if self._busy_for_update():
            return
        f, _ = QFileDialog.getOpenFileName(self, "Chọn file zip bản mới (VeoTool_vX.zip)", "", "Zip (*.zip)")
        if not f:
            return
        try:
            ver = updater.zip_version(Path(f))
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, "File không hợp lệ", str(e))
            return
        if QMessageBox.question(self, "Cập nhật từ file zip",
                                f"Cài bản v{ver} từ file này (đang dùng v{__version__})?\n"
                                "Tool sẽ tự đóng rồi mở lại. Cài đặt của bạn giữ nguyên.") != QMessageBox.Yes:
            return
        import tempfile, shutil
        tmp = Path(tempfile.mkdtemp(prefix="veotool_update_")) / Path(f).name
        shutil.copy2(f, tmp)
        self.apply_update_zip(str(tmp))

    def apply_update_zip(self, path: str):
        if self._busy_for_update():
            self._reset_update_btn()
            return
        try:
            self.collect_settings()
        except Exception:  # noqa: BLE001
            pass
        try:
            updater.launch_helper(Path(path))
        except Exception as e:  # noqa: BLE001
            self._reset_update_btn()
            QMessageBox.critical(self, "Không chạy được trình cập nhật", str(e))
            return
        QMessageBox.information(self, "Đang cập nhật",
                                "Đã tải xong. Tool sẽ đóng lại và tự mở bản mới sau khoảng 10–60 giây "
                                "(có thể vài phút nếu bản mới cần tải thêm thư viện).\n"
                                "ĐỪNG mở lại tool trong lúc này. Theo dõi tiến trình: "
                                f"{updater.config_dir() / updater.LOG_FILE}")
        self._closing_for_update = True
        QApplication.instance().quit()

    def open_output(self):
        Path(self.out_edit.text()).mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(self.out_edit.text()))

    def clear_results(self):
        if self.runner.running:
            return
        self.jobs = []
        self.table.setRowCount(0)
        self.stack.setCurrentIndex(0)
        self.refresh_info()

    def closeEvent(self, e):
        if self.runner.running and QMessageBox.question(
                self, "Đang tạo video", "Đang có video đang tạo. Thoát bây giờ sẽ MẤT các video đã gửi "
                "(Google vẫn tính phí). Vẫn thoát?") != QMessageBox.Yes:
            e.ignore()
            return
        self.collect_settings()
        self.runner.stop(); self.runner.stop()
        super().closeEvent(e)


def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(QSS)
    ico = Path(__file__).with_name("icon.ico")
    if ico.exists():
        from PySide6.QtGui import QIcon
        app.setWindowIcon(QIcon(str(ico)))
    w = MainWindow()
    w.show()
    code = app.exec()
    # thoát hẳn ngay, không chờ các luồng tạo video còn kẹt (tránh treo tiến trình vài phút, chặn bản cập nhật)
    sys.stdout.flush() if sys.stdout else None
    os._exit(code)
