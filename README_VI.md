# Veo Tool: tạo video hàng loạt bằng Google Veo 3.1 (Google Flow hoặc API)

## 🧩 CÀI ĐẶT 1 LẦN + TỰ CẬP NHẬT (v1.0)

**Cài lần đầu (Windows, không cần quyền Admin, không cần tự cài Python):**
1. Tải `VeoTool_v1.0.0.zip` → chuột phải → **Extract All / Giải nén tất cả** (phải giải nén hết, đừng mở trong zip).
2. Vào thư mục vừa giải nén, bấm đúp **`CAI_DAT.bat`**. Nếu Windows hiện "Windows protected your PC" → **More info → Run anyway**.
3. Đợi 3–10 phút: tool tự cài Python 3.12 (nếu máy chưa có), cài thư viện, tạo biểu tượng **Veo Tool** ngoài Desktop và Start Menu, rồi tự mở tool.
4. Xong. **Từ lần sau chỉ bấm đúp biểu tượng "Veo Tool" ngoài Desktop.** Thư mục giải nén có thể xóa đi.

**Cập nhật / sửa lỗi:** bấm nút **⬆ CẬP NHẬT** (góc trên bên phải). Có bản mới thì bấm **CẬP NHẬT NGAY**: tool tự tải, tự đóng, thay mã, cài thêm thư viện nếu cần rồi tự mở lại (10–60 giây). Khi mở tool, nút cũng tự kiểm tra và đổi thành **⬆ CÓ BẢN MỚI** nếu có.
- Cài đặt, key Gemini/Google Cloud/Vbee, hồ sơ Chrome Flow nằm ở `%APPDATA%\VeoTool`, **không bị đụng** khi cập nhật, cài lại hay gỡ.
- Cập nhật lỗi giữa chừng thì tool **tự trả lại bản cũ** và báo khi mở lại. Nhật ký: `%APPDATA%\VeoTool\update_log.txt`.
- Không có mạng / máy chủ lỗi: bấm ⬆ CẬP NHẬT → **📦 Cập nhật từ file zip...** rồi chọn file zip bản mới.
- Tải bản mới nhất bằng tay (khi cần): https://github.com/nguyenngocvinhst-lgtm/veo-tool/tree/main/releases
- Tool cài vào `%LOCALAPPDATA%\VeoTool\app`. Gỡ: Start Menu → **Gỡ cài đặt Veo Tool**. Cài hỏng: chạy lại `CAI_DAT.bat` (sửa lại, giữ cài đặt).
- Vẫn có thể chạy kiểu cũ bằng `run_dev.bat` (nút Cập nhật cũng dùng được).

## 🌐 TẠO VIDEO QUA GOOGLE FLOW (v0.9.2: đã theo giao diện Flow mới) (dùng gói Pro/Ultra, không trả tiền theo giây)

Giống Veo3 Go: tool điều khiển trang Google Flow bằng **tài khoản Google của chính bạn**, nên chỉ trừ credit Flow trong gói tháng.

> ⚠ Tự động hóa Flow trái điều khoản của Google: tài khoản có thể bị giới hạn hoặc khóa. Flow đổi giao diện thì chế độ này có thể ngừng chạy tới khi cập nhật. Chỉ dùng cho tài khoản của bạn.

**Cần:** Windows + Google Chrome (hoặc Edge) + tài khoản Google có gói AI Pro/Ultra. **Không cần** Google Cloud.

1. Cài theo mục **CÀI ĐẶT 1 LẦN** ở trên rồi mở **Veo Tool** từ Desktop.
2. Ở khung **Tùy chọn tạo video** → **Nguồn tạo video** chọn **🌐 Google Flow**.
3. Bấm **🌐 MỞ FLOW / ĐĂNG NHẬP**. Một cửa sổ Chrome riêng mở ra (hồ sơ riêng, không đụng Chrome bạn đang dùng):
   - Đăng nhập tài khoản Google có gói Pro/Ultra (chỉ lần đầu, lần sau tự nhớ).
   - Mở hoặc tạo 1 **project** trong Flow. Khung trò chuyện **"Bạn muốn tạo gì?"** ở bên phải phải đang mở.
   - **Muốn clip 8 giây:** trong cài đặt của khung trò chuyện Flow, mục **"Chế độ mặc định cho video"** chọn **Veo 3.1 - Lite** (mặc định Flow để Omni 1.2 Flash chỉ ra clip 4 giây). Chọn luôn khung hình 16:9 hoặc 9:16 và số video mỗi lần là x1.
   - Bấm ⚙ **Cài đặt tác nhân** (bánh răng trên khung trò chuyện) nếu muốn chọn model video, tỷ lệ 16:9 / 9:16.
   - Nên **tắt tiện ích AITOPIA** (và các tiện ích AI khác) trong cửa sổ Chrome này cho nhẹ, tool đã tự bỏ qua nhưng tắt vẫn an toàn hơn.
4. Quay lại tool: tab **Text to Video** dán prompt (mỗi dòng 1 prompt) hoặc tab **Image to Video** chọn ảnh + prompt → **🚀 BẮT ĐẦU TẠO VIDEO**.
5. Để yên cửa sổ Chrome (thu nhỏ được, **đừng đóng**). Video tải về thư mục lưu: `Scene_001.mp4`, `Scene_002.mp4`…

**Lần chạy đầu:** để **1 video cùng lúc**, chạy thử 2–3 prompt. Mở từng file kiểm tra video đúng prompt. Ổn rồi mới tăng lên 2–3.

**Bị lỗi?** Bấm **🔍 Ghi lại trang Flow**, gửi 2 file `man_hinh.png` và `thong_tin.json` trong thư mục vừa mở, kèm ảnh chụp cột Ghi chú.

Ghi chú:
- Video tải về là bản Flow đang hiển thị (thường 720p). Muốn 1080p thì nâng cấp trên Flow.
- Start-End và Nhân vật chưa chạy qua Flow: chọn lại nguồn Google Cloud API cho 2 tab này.
- **Prompt AI và Viết AI (v0.9.2): MIỄN PHÍ, không cần Google Cloud.** Lấy key ở https://aistudio.google.com/apikey (đăng nhập Gmail → Create API key → copy chuỗi AIza…) → ⚙ Cài đặt → ô **Gemini API key (MIỄN PHÍ)** → dán → OK. Tool tự dùng model Flash miễn phí.
- Tạo ảnh (v0.9.3): dùng được Google Cloud HOẶC Gemini API key, nhưng Google không cho tạo ảnh miễn phí qua API, nên key phải bật thanh toán. Thuyết minh Google vẫn cần Google Cloud (Thuyết minh Vbee thì không).

---


Tool desktop cho Windows, bố cục giống Veo3 Go, nhưng gọi **Veo 3.1 trên Google Cloud (Vertex AI)** bằng tài khoản Google Cloud của bạn. Bạn trả tiền theo giây video, không cần tài khoản Flow/Ultra.

## Tính năng
### ✨ Tạo Prompt AI (mới)
- 47 danh mục ngách: hoạt hình 2D/3D, stickman, ASMR nấu ăn, POV, timelapse, phim/drama, khoa học, thiếu nhi, động vật, bán hàng, kỳ ảo… Thêm mẫu riêng qua `%APPDATA%\VeoTool\templates_custom.json`.
- Nhập ý tưởng + số cảnh → Gemini viết dàn ý, khóa phong cách và mô tả nhân vật để các cảnh đồng nhất, kèm lời thuyết minh.
- Tự lưu `PROMPTS\Scene_XXX.txt`, `Narration.srt`, `project.json` vào thư mục lưu video.
- **Một nút** "➡ CHUYỂN SANG TẠO VIDEO" hoặc "🚀 CHUYỂN & TẠO VIDEO NGAY".
- Dùng Gemini API key miễn phí (aistudio.google.com/apikey) thì viết prompt không tốn tiền (có giới hạn lượt/ngày). Dùng Google Cloud thì vài cent cho 90 cảnh.

### ✍️ Viết AI & 🎨 Tạo ảnh (mới)
- 8 công cụ viết: SEO YouTube, kịch bản, ý tưởng theo ngách, bài SEO website, bài mạng xã hội, affiliate, prompt ảnh bán hàng, dịch prompt.
- Tạo ảnh hàng loạt bằng Nano Banana (thumbnail, ảnh nhân vật, ảnh bán hàng) → 1 nút sang Image to Video.

### 🎬 Tạo video
| Veo3 Go | Tool này |
|---|---|
| Text to Video (mỗi dòng 1 prompt) | ✅ + nạp cả thư mục `Scene_001.txt…` |
| Image to Video (ảnh sắp theo tên file) | ✅ tự cắt đúng tỷ lệ, bấm đúp để thay ảnh |
| Start-End (ảnh đầu + ảnh cuối) | ✅ |
| Đồng bộ nhân vật (tối đa 10 nhân vật) | ✅ tự gắn ảnh khi prompt nhắc tên (Veo cho tối đa 3 nhân vật/video) |
| 5 luồng cùng lúc | ✅ chỉnh 1–10 luồng |
| 1080p / 8 giây / 16:9 / thư mục lưu | ✅ + 720p, 4/6/8 giây, 9:16, chọn model |
| Nối video | ✅ nút 🎬 NỐI VIDEO: tick chọn video, sắp thứ tự (▲▼ hoặc kéo thả), thêm video/thư mục bất kỳ, xuất 1 file |
| Tạo lại video / Tạo lại video lỗi | ✅ tự thử lại khi lỗi mạng hoặc quá hạn mức |
| Cắt ảnh cuối | ✅ + tùy chọn tự nối cảnh: ảnh cuối cảnh trước làm ảnh đầu cảnh sau |
| | Ước tính chi phí trước khi chạy; bỏ qua cảnh đã có file để chạy tiếp |

## CHẠY THẬT TỪNG BƯỚC (Windows)

### Bước 1. Cài Python (1 lần)
Tải Python 3.12 tại https://www.python.org/downloads/ . Khi cài, **tick "Add python.exe to PATH"**.

### Bước 2. Chuẩn bị Google Cloud (1 lần, ~10 phút)
1. Vào https://console.cloud.google.com , chọn project đã bật thanh toán, ghi lại **Project ID**.
2. **APIs & Services → Enable APIs**, bật 2 API:
   - **Vertex AI API** (video Veo, Gemini viết prompt, tạo ảnh)
   - **Cloud Text-to-Speech API** (giọng thuyết minh)
3. **IAM & Admin → Service Accounts → Create service account**, cấp vai trò **Vertex AI User** (thêm **Service Usage Consumer** nếu bị báo thiếu quyền).
4. Mở service account vừa tạo → tab **Keys → Add key → Create new key → JSON**. Lưu file `.json` vào chỗ an toàn. **Không gửi file này cho ai.**
5. (Nên làm) **Billing → Budgets & alerts**: đặt ngân sách, vd $20, để Google gửi email khi sắp tiêu quá.

### Bước 3. Mở tool
1. Giải nén zip ra 1 thư mục (vd `D:\VeoTool`).
2. Bấm đúp **`run_dev.bat`**. Lần đầu cài thư viện mất 1–3 phút.
   (Muốn xem thử không tốn tiền: bấm `run_demo.bat`, tiêu đề cửa sổ có chữ [CHẾ ĐỘ GIẢ LẬP].)

### Bước 4. Cài đặt + kiểm tra (miễn phí)
1. Bấm **⚙ CÀI ĐẶT GOOGLE CLOUD** → nhập Project ID → chọn file key JSON → vùng để `us-central1`.
2. Bấm **🔌 KIỂM TRA KẾT NỐI**. Cần thấy ✅ ở Đăng nhập, Veo, Gemini, Tạo ảnh, Giọng đọc. Dòng ❌ nào có ghi cách sửa ngay bên cạnh.

### Bước 4b. Giọng đọc Vbee (tùy chọn, giọng Việt tự nhiên)
1. Đăng nhập trang API của Vbee (https://vbee.vn), tạo **App** → copy **App ID** và **Token** (Access token, chuỗi dài bắt đầu bằng `eyJ…`).
2. Trong tool: **⚙ Cài đặt → mục 🎙️ Giọng đọc Vbee** → dán App ID và Token → bấm **🔌 KIỂM TRA KẾT NỐI**. Thấy ✅ *Giọng Vbee: OK, N giọng tiếng Việt* là xong (bước này không trừ ký tự).
3. Tab **🎙️ Thuyết minh** → **Nguồn giọng: Vbee** → bấm **🔄 Tải giọng Vbee** → chọn giọng → **▶ Nghe thử** → **TẠO THUYẾT MINH**.
- Câu ≤ 300 ký tự đọc nhanh (Realtime API); câu dài tự cắt ở dấu câu. Giọng không hỗ trợ đọc nhanh thì tool tự chuyển sang Batch API và chờ kết quả.
- Nếu tool báo cần **Webhook URL**: điền 1 địa chỉ https bất kỳ của bạn vào ô Webhook URL (tool vẫn tự lấy kết quả, không cần web đó xử lý gì).
- Có thể gõ/dán thẳng mã giọng (voice code, vd `hn_female_ngochuyen_full_48k-fhg`) vào ô Giọng đọc.

### Bước 5. Chạy thử nhỏ trước (≈ $1.6)
1. Tab **Text to Video**: dán 2 prompt, chọn **Veo 3.1 Fast, 720p, 8 giây**, 2 luồng → **BẮT ĐẦU**.
2. Mỗi video mất khoảng 1–3 phút. Xong bấm đúp dòng để xem.
3. Ổn rồi mới chạy cả gói 90 cảnh (1080p Fast ≈ $86). Muốn chạy tiếp sau khi tắt máy: giữ tick "Bỏ qua cảnh đã có file".

### Bước 6. Tạo file .exe (tùy chọn)
Bấm đúp `build_exe.bat` → file chạy ở `dist\VeoTool\VeoTool.exe`.

### Gặp lỗi?
Chụp màn hình cột **Ghi chú** của dòng lỗi (hoặc kết quả Kiểm tra kết nối) gửi lại để sửa.

## Chi phí tham khảo (cần đối chiếu bảng giá Google Cloud)
| Model | 720p | 1080p | 90 cảnh × 8 giây (1080p) |
|---|---|---|---|
| Veo 3.1 Fast | $0.10/giây | $0.12/giây | ≈ $86 |
| Veo 3.1 | $0.40/giây | $0.40/giây | ≈ $288 |
| Veo 3.1 Lite (preview) | $0.05/giây | $0.08/giây | ≈ $58 |

Tắt âm thanh (⚙ Cài đặt) rẻ hơn khoảng 20–50%. Viết prompt (Gemini) vài cent; ảnh Nano Banana ≈ $0.034–0.134/ảnh; giọng đọc miễn phí 1 triệu ký tự/tháng.

## Lưu ý
- Bấm Dừng thì video đang tạo dở trên Google vẫn bị tính phí.
- Nếu hiện lỗi `429 / RESOURCE_EXHAUSTED`, tức là vượt hạn mức của project, tool tự đợi rồi thử lại. Muốn chạy nhiều luồng hơn thì xin tăng quota Veo trong Google Cloud (IAM & Admin → Quotas).
- Video bị bộ lọc an toàn chặn sẽ không thử lại; sửa prompt rồi bấm "Tạo lại video".
- Cài đặt được lưu ở `%APPDATA%\VeoTool\settings.json`.
