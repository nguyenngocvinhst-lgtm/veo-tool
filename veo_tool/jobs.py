"""Hàng đợi tạo video: chạy song song, tự thử lại, tự lưu file, nối cảnh bằng ảnh cuối."""
from __future__ import annotations

import copy
import os
import random
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from .config import MAX_REFERENCE_IMAGES, Settings
from .media import crop_to_aspect, extract_last_frame
from .prompts import match_characters
from .veo_client import BlockedError, NonRetryableError, VideoRequest, is_policy_error, is_retryable

PENDING, RUNNING, DONE, FAILED, SKIPPED = "Chờ", "Đang tạo", "Xong", "Lỗi", "Bỏ qua"


@dataclass
class Job:
    index: int                      # số cảnh, bắt đầu từ 1
    mode: str                       # text | image | startend | character
    prompt: str
    image: str | None = None
    last_frame: str | None = None
    references: list[str] = field(default_factory=list)
    chain: bool = False             # dùng ảnh cuối cảnh trước làm ảnh đầu
    status: str = PENDING
    message: str = ""
    output: str = ""
    attempts: int = 0
    force: bool = False             # True = tạo lại, ghi đè file cũ


def build_jobs(mode: str, prompts: list[str], s: Settings, images: list[str] | None = None,
               end_images: list[str] | None = None, chain: bool = False, start_index: int = 1) -> list[Job]:
    images = images or []
    end_images = end_images or []
    if mode == "image" and len(images) != len(prompts):
        raise ValueError(f"Số ảnh ({len(images)}) phải bằng số prompt ({len(prompts)})")
    if mode == "startend" and not (len(images) == len(end_images) == len(prompts)):
        raise ValueError(f"Số ảnh đầu ({len(images)}), ảnh cuối ({len(end_images)}) và prompt ({len(prompts)}) phải bằng nhau")
    jobs = []
    for i, p in enumerate(prompts):
        j = Job(index=start_index + i, mode=mode, prompt=p, chain=chain and i > 0)
        if mode in ("image", "startend"):
            j.image = images[i]
        if mode == "startend":
            j.last_frame = end_images[i]
        if mode == "character":
            chars, dropped = match_characters(p, s.characters, MAX_REFERENCE_IMAGES)
            j.references = [c["image"] for c in chars]
            if dropped:
                j.message = f"Chỉ dùng {MAX_REFERENCE_IMAGES} nhân vật đầu, bỏ: {', '.join(dropped)}"
            elif not chars:
                j.message = "Prompt không nhắc tên nhân vật nào"
        jobs.append(j)
    return jobs


class Runner:
    """Chạy danh sách job. Gọi on_update(job) mỗi khi trạng thái thay đổi (từ luồng nền).

    Dừng (stop): không gửi thêm video mới, nhưng các video ĐÃ GỬI vẫn được chờ và tải về,
    vì Google đã tính phí cho chúng. Dừng lần 2 (force) thì bỏ luôn các video đang chờ.
    """

    def __init__(self, client_factory: Callable[[Settings], object], s: Settings,
                 on_update: Callable[[Job], None], on_finish: Callable[[], None]):
        self.client_factory = client_factory
        self.s = s
        self.on_update = on_update
        self.on_finish = on_finish
        self._stop = threading.Event()
        self._force = threading.Event()
        self._submit_lock = threading.Lock()
        self._last_submit = 0.0
        self.thread: threading.Thread | None = None

    def stop(self):
        if self._stop.is_set():
            self._force.set()
            c = getattr(self, "_client", None)
            if c is not None and hasattr(c, "cancel_pending"):
                try:
                    c.cancel_pending()  # bỏ các lượt gửi còn xếp hàng (chưa gửi lên Flow)
                except Exception:  # noqa: BLE001
                    pass
        self._stop.set()

    @property
    def flow(self) -> bool:
        return getattr(self.s, "video_source", "api") == "flow"

    @property
    def stopping(self) -> bool:
        return self._stop.is_set()

    @property
    def running(self) -> bool:
        return bool(self.thread and self.thread.is_alive())

    def start(self, jobs: list[Job], settings: Settings | None = None):
        if self.running:
            raise RuntimeError("Đang chạy")
        # chụp lại cài đặt: đổi tùy chọn trên giao diện khi đang chạy không ảnh hưởng lượt này
        self.s = copy.deepcopy(settings or self.s)
        self._stop.clear()
        self._force.clear()
        self.thread = threading.Thread(target=self._run_all, args=(jobs,), daemon=True)
        self.thread.start()

    def output_path(self, job: Job) -> Path:
        return Path(self.s.output_dir) / f"{safe_name(self.s.file_prefix)}{job.index:03d}.mp4"

    def _update(self, job, status=None, message=None):
        if status:
            job.status = status
        if message is not None:
            job.message = message
        try:
            self.on_update(job)
        except Exception:
            pass

    def _run_all(self, jobs: list[Job]):
        try:
            try:
                client = self.client_factory(self.s)
            except Exception as e:
                for j in jobs:
                    where = "Google Flow" if self.flow else "Google Cloud"
                    self._update(j, FAILED, f"Không kết nối được {where}: {e}")
                return
            self._client = client
            Path(self.s.output_dir).mkdir(parents=True, exist_ok=True)
            if hasattr(client, "prepare_batch"):  # Flow: biết trước mọi prompt để nhận đúng video của từng cảnh
                client.prepare_batch([j.prompt for j in jobs])
            chained = any(j.chain for j in jobs)
            by_index = {j.index: j for j in jobs}
            if chained:  # tuần tự để có ảnh cuối của cảnh trước
                for j in jobs:
                    self._safe_run_one(client, j, by_index)
            else:
                workers = max(1, min(4, self.s.flow_parallel)) if self.flow else max(1, self.s.concurrency)
                ex = ThreadPoolExecutor(max_workers=workers)
                futs = [ex.submit(self._safe_run_one, client, j, by_index) for j in jobs]
                for f in futs:
                    while not f.done() and not self._force.is_set():
                        try:
                            f.result(timeout=0.5)
                        except Exception:  # noqa: BLE001
                            pass
                    if self._force.is_set():
                        break  # Dừng ngay: không chờ các luồng đang kẹt
                ex.shutdown(wait=not self._force.is_set(), cancel_futures=True)
        finally:
            for j in jobs:
                if j.status == RUNNING:
                    self._update(j, PENDING, "Đã dừng")
            self.on_finish()

    def _safe_run_one(self, client, job, by_index):
        try:
            self._run_one(client, job, by_index)
        except Exception as e:  # không để 1 cảnh lỗi làm treo cả hàng đợi
            self._update(job, FAILED, f"Lỗi không mong muốn: {e}")

    def _sleep(self, seconds: float, ev: threading.Event) -> bool:
        """Ngủ, trả về True nếu bị ngắt."""
        return ev.wait(seconds)

    def _throttle(self):
        """Giãn cách các lần gửi ~2 giây để không dồn 5 yêu cầu cùng lúc (tránh lỗi 429)."""
        with self._submit_lock:
            gap = 3.0 if self.flow else 2.0  # Flow: giãn cách 3 giây giữa các lần gửi
            wait = self._last_submit + gap - time.time()
            if wait > 0:
                time.sleep(wait)
            self._last_submit = time.time()

    def _prepare(self, job: Job, by_index: dict[int, Job]) -> VideoRequest:
        work = Path(self.s.output_dir) / "_work"
        req = VideoRequest(prompt=job.prompt, references=list(job.references))
        image = job.image
        if job.chain:
            prev = by_index.get(job.index - 1)
            prev_video = Path(prev.output) if prev and prev.output else self.output_path(
                Job(index=job.index - 1, mode="", prompt=""))
            if not prev_video.exists():
                raise RuntimeError(f"Cảnh {job.index - 1:03d} chưa có video để lấy ảnh cuối")
            image = extract_last_frame(str(prev_video), str(work / f"last_{job.index - 1:03d}.png"))
        if image:
            req.image = crop_to_aspect(image, self.s.aspect, work, tag=f"{job.index:03d}_start")
        if job.last_frame:
            req.last_frame = crop_to_aspect(job.last_frame, self.s.aspect, work, tag=f"{job.index:03d}_end")
        for p in req.references:
            if not Path(p).exists():
                raise RuntimeError(f"Không tìm thấy ảnh nhân vật: {p}")
        return req

    def _run_one(self, client, job: Job, by_index: dict[int, Job]):
        if self._stop.is_set():
            self._update(job, PENDING, "Chưa chạy (đã dừng)")
            return
        out = self.output_path(job)
        if self.s.skip_existing and not job.force and out.exists() and out.stat().st_size > 0:
            job.output = str(out)
            self._update(job, SKIPPED, "Đã có file, bỏ qua")
            return
        try:
            req = self._prepare(job, by_index)
        except Exception as e:
            self._update(job, FAILED, f"Lỗi chuẩn bị ảnh: {e}")
            return

        retries = max(1, self.s.max_retries)
        attempt = 0
        while attempt < retries:
            attempt += 1
            if self._stop.is_set():
                self._update(job, PENDING, "Chưa chạy (đã dừng)")
                return
            job.attempts += 1
            self._update(job, RUNNING, f"Gửi lần {attempt}/{retries}")
            # 1) gửi yêu cầu (đây là bước bị tính phí)
            try:
                self._throttle()
                if self._stop.is_set():  # có thể đã bấm Dừng trong lúc chờ lượt gửi
                    self._update(job, PENDING, "Chưa chạy (đã dừng)")
                    return
                op = client.submit(req)
            except Exception as e:
                if not self._handle_error(job, e, attempt, retries):
                    return
                continue
            # 2) chờ kết quả: lỗi mạng khi hỏi trạng thái thì HỎI LẠI, không gửi lại (tránh mất tiền 2 lần)
            self._update(job, RUNNING, "Đã gửi lên Flow, đang chờ video…" if self.flow
                         else "Đã gửi, đang chờ Google tạo video…")
            poll_errors = 0
            started = time.time()
            while not client.done(op):
                poll = min(self.s.poll_seconds, 4) if self.flow else self.s.poll_seconds  # Flow: kiểm tra thường hơn, tải video sớm hơn
                if self._sleep(poll, self._force):
                    self._abandon(client, op)
                    self._update(job, FAILED, "Đã dừng ngay (video vẫn được tạo xong trên trang Flow, tải trong cửa sổ Flow)"
                                 if self.flow else "Đã hủy chờ (video trên Google vẫn bị tính phí)")
                    return
                try:
                    op = client.poll(op)
                    poll_errors = 0
                except Exception as e:
                    poll_errors += 1
                    if poll_errors > 30:
                        self._abandon(client, op)
                        self._update(job, FAILED, f"Mất kết nối quá lâu khi chờ video: {e}")
                        return
                    self._update(job, RUNNING, (f"Flow phản hồi chậm ({poll_errors}), vẫn đang chờ video…" if self.flow
                                                else f"Lỗi mạng khi chờ ({poll_errors}), hỏi lại…"))
                if time.time() - started > 20 * 60:
                    self._abandon(client, op)
                    self._update(job, FAILED, "Quá 20 phút chưa xong, bấm Tạo lại video")
                    return
            # 3) lấy video
            try:
                data = client.result(op)
            except BlockedError as e:
                self._update(job, FAILED, f"{e}. Hãy sửa prompt rồi tạo lại.")
                return
            except Exception as e:
                if not self._handle_error(job, e, attempt, retries):
                    return
                continue
            tmp = out.with_suffix(".part")
            tmp.write_bytes(data)
            os.replace(tmp, out)  # ghi xong mới đổi tên: không để lại file hỏng
            job.output = str(out)
            job.force = False
            self._update(job, DONE, out.name)
            return

    @staticmethod
    def _abandon(client, op):
        fn = getattr(client, "abandon", None)
        if fn:
            try:
                fn(op)
            except Exception:
                pass

    def _handle_error(self, job: Job, e: Exception, attempt: int, retries: int) -> bool:
        """Trả về True nếu nên thử lại."""
        msg = str(e)[:300]
        if type(e).__name__ == "TimeoutError" and "Locator" in msg:  # lỗi chờ của trình duyệt (Flow): tạm thời, thử lại
            msg = "Trang Flow phản hồi chậm (hết thời gian chờ bấm/nhập), sẽ thử lại"
            e = RuntimeError(msg)
        if isinstance(e, NonRetryableError):
            self._update(job, FAILED, msg)
            return False
        if isinstance(e, BlockedError) or is_policy_error(msg):
            self._update(job, FAILED, f"Bị chặn bởi bộ lọc an toàn: {msg}. Hãy sửa prompt rồi tạo lại.")
            return False
        if not is_retryable(msg):
            tip = ""
            if "400" in msg or "INVALID_ARGUMENT" in msg:
                tip = (" | Gợi ý: thử 8 giây (1080p và ảnh nhân vật thường yêu cầu 8 giây), kiểm tra ảnh đầu vào, "
                       "hoặc đổi model.")
            elif "invalid_grant" in msg:
                tip = " | Gợi ý: key JSON không hợp lệ hoặc giờ máy tính lệch. Vào ⚙ Cài đặt → Kiểm tra kết nối."
            elif "403" in msg or "PERMISSION" in msg.upper():
                tip = " | Gợi ý: vào ⚙ Cài đặt → Kiểm tra kết nối."
            self._update(job, FAILED, f"Lỗi (không thử lại): {msg}{tip}")
            return False
        if attempt >= retries:
            self._update(job, FAILED, msg)
            return False
        quota = "429" in msg or "RESOURCE_EXHAUSTED" in msg.upper()
        wait = (30 if quota else 10) * (2 ** (attempt - 1)) + random.uniform(0, 5)
        self._update(job, RUNNING, f"Lỗi: {msg} | thử lại sau {int(wait)}s")
        if self._sleep(wait, self._stop):
            self._update(job, PENDING, "Chưa chạy (đã dừng)")
            return False
        return True


def safe_name(s: str) -> str:
    return re.sub(r'[<>:"/\\|?*]', "_", s or "").strip() or "Scene_"
