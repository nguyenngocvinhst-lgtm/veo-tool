# Thay đổi

## v1.0.15 (sửa lỗi chạy thật trên Flow mới, gồm v1.0.14, 12/2026)
- **Không còn nhận nhầm video của cảnh khác khi chạy nhiều luồng.** Trước đây trình xem video của Flow đôi khi chưa đóng, tool bấm "Tải xuống" lại tải video cũ cho cảnh sau. Nay tool chỉ nhận một video khi bảng prompt trong trình xem của chính video đó ghi đúng prompt của cảnh (không đọc cả trang, không đoán theo vị trí hay thứ tự), đóng hẳn trình xem trước khi mở video khác, và không bao giờ giao cùng 1 file cho 2 cảnh.
- **Không còn "đã gửi" mà prompt vẫn nằm trong ô nhập.** Sau khi bấm Gửi, tool kiểm tra prompt đã rời ô nhập; Flow bỏ qua cú bấm thì tool bấm lại (chỉ khi chắc chắn chưa gửi, không trừ credit 2 lần).
- **Video bị Flow gom vào "Bộ sưu tập chưa có tên"**: cảnh chờ quá 5 phút thì tool tự mở bộ sưu tập để tìm và tải.

## v1.0.14 (không còn chữ "B03" hiện trên video, 12/2026)
- **Sửa lỗi Veo vẽ mã bối cảnh "B01", "B03"… thành chữ trên video.** Mã bối cảnh chỉ còn dùng bên trong tool (và trong NhanVat.txt), chữ gửi cho Veo chỉ có mô tả bối cảnh. Gemini được dặn không viết mã vào prompt, và nếu vẫn viết thì tool tự xóa.
- Nhãn "Fixed location B01" trong prompt đổi thành "Setting layout" (không còn mã, không còn chữ "Fixed location").
- Prompt tạo bằng bản cũ vẫn còn mã B01…, hãy bấm TẠO PROMPT lại.

## v1.0.13 (nhận và tải video trên Flow mới flow.google.com, 12/2026)
- **Sửa lỗi "đã tạo xong trên Flow mà tool không tải về".** Flow mới hiện video dưới dạng ảnh xem trước (không còn thẻ video), nên bản cũ không thấy. Nay tool nhận các ô video này, **mở từng ô để đọc prompt gốc** Flow ghi bên phải rồi mới ghép đúng cảnh (không đoán theo thứ tự, tránh nhầm cảnh khi chạy nhiều luồng).
- Tải video bằng link gốc; nếu Flow không cho tải thẳng thì tool **bấm nút "Tải xuống" → "720p – Kích thước gốc"** của Flow giống như bạn tự tải.
- Địa chỉ Flow cũ (labs.google) tự đổi sang **flow.google.com**. Ở trang chủ Flow, tool tự mở tab "Dự án" rồi bấm "Dự án mới"; không còn gõ nhầm prompt vào ô trên trang chủ.
- Lưu ý: mẫu mặc định của Flow hiện là **Omni 1.2 Flash (clip 4 giây, 12 tín dụng)**. Muốn clip 8 giây như Veo, vào cài đặt khung trò chuyện Flow, mục "Chế độ mặc định cho video" chọn **Veo 3.1 - Lite** (đã kiểm chứng trên máy thật: 2/2 cảnh, clip 8 giây 720p có tiếng, đúng cảnh).

## v1.0.12 (sửa lỗi từ lần chạy thật trên máy Windows, 12/2026)
- **Giọng Vbee:** gói tài khoản không có đọc nhanh (Vbee báo "This feature is not supported in user package") → tool tự chuyển sang đọc Batch và nhớ cho tài khoản này, không báo lỗi nữa.
- Lệnh dòng (`python -m veo_tool.cli`) in được tiếng Việt trên cửa sổ dòng lệnh Windows.
- Chế độ Flow: đợi trang tải xong danh sách video cũ rồi mới gửi, tránh nhận nhầm video cũ cùng prompt trên máy chậm.
- Bộ kiểm thử Flow chạy được trên Windows (không còn dùng lệnh pkill của Linux). Tổng 63+ bài.
- Gồm mọi thay đổi Prompt AI của v1.0.11.

## v1.0.11 (sửa Prompt AI theo lần chạy thật, 12/2026)
- **Lời thuyết minh không còn bị chép vào prompt video.** Trước đây Gemini hay chép nguyên câu thuyết minh tiếng Việt vào phần ÂM THANH, nên Veo có thể đọc hoặc hiện chữ. Nay phần ÂM THANH chỉ gồm tiếng nền, nhạc, hiệu ứng; bật thuyết minh thì ghi rõ "no voice-over". Nếu Gemini vẫn chép, tool tự xóa câu đó khỏi prompt.
- **Có hồ sơ cho MỌI nhân vật lặp lại** (tối đa 6), kể cả con vật, chim, nhân vật thần tiên, ông tiên, linh vật. Trước đây chỉ 2 nhân vật chính có hồ sơ nên con hạc, ông tiên mỗi cảnh một kiểu.
- **Bối cảnh cố định không ghi cứng giờ, thời tiết, ánh sáng** (trước đây ghi "nắng chiều" nên mâu thuẫn với cảnh ban đêm). Ánh sáng do từng cảnh tự mô tả.
- Prompt mở đầu thẳng bằng nội dung cảnh (bỏ chữ "Scene:"), không còn dấu chấm đôi "..".

## v1.0.9 (Prompt AI không lặp đoạn phong cách, 12/2026)
- Khi danh mục có prompt mẫu (ví dụ "Hoạt hình 2D tài liệu"), AI không còn chép câu phong cách ở đầu mẫu vào từng cảnh nữa, vì tool đã tự chèn phong cách, nhân vật và bối cảnh. Prompt gọn hơn, không bị lặp 2 lần.

## v1.0.8 (nút Dừng rõ ràng + chống trừ credit 2 lần, 12/2026)
- **Nút ■ Dừng** giờ hỏi rõ 3 lựa chọn: **⏹ DỪNG NGAY** (dừng liền; video đã gửi vẫn được tạo xong trên trang Flow, bạn tải trong cửa sổ Flow), **⏳ Chờ xong rồi dừng** (không gửi thêm, tải nốt video đang tạo), **Tiếp tục chạy**.
- Dừng ngay không còn phải chờ trình duyệt Flow; các lượt gửi đang xếp hàng bị bỏ (không gửi thêm lên Flow).
- **Không bao giờ gửi lại prompt khi video đã xong mà tải về lỗi:** tool tải lại 3 lần, vẫn lỗi thì báo bạn tải tay trong Flow (trước đây có thể tạo lại → trừ credit 2 lần).
- **Flow báo "quá nhiều yêu cầu" sau khi đã bấm Tạo:** không tự gửi lại nữa (Flow có thể đã nhận lệnh), báo rõ để bạn kiểm tra.
- Bước gửi bị treo quá 15 phút thì báo lỗi thay vì treo mãi.
- **Bộ cài cần Python 3.11+** (thư viện mới yêu cầu): máy chỉ có Python 3.10 sẽ được tự cài Python 3.12, môi trường cũ tự tạo lại. Bản đang chạy Python cũ thì nút Cập nhật hướng dẫn chạy lại CAI_DAT.bat.
- Nhận đúng video theo mạng cả khi prompt có lời thoại trong ngoặc kép; lỗi cũ trên trang không bị tính cho cảnh mới sau khi tool tự quay lại project.
- Thông báo cập nhật nói rõ có thể mất vài phút khi phải tải thêm thư viện, kèm đường dẫn nhật ký.
- Thêm 4 bài kiểm thử (tổng 61 bài đều qua).

## v1.0.7 (công thức video viral trong Prompt AI, 12/2026)
- Tab Prompt AI có thêm ô **Công thức viral** (mặc định tắt). Có 20 công thức lấy đúng từ skill "viral-video-script" của Nghề Content mà bạn gửi (Câu hỏi đối lập lớn, Lợi ích phút chót, Lén lút, Đắt hay rẻ, Khổng lồ, Đi chợ…), hoặc chọn **AI tự chọn công thức hợp nhất**.
- Khi bật: cảnh 1 là hình mạnh nhất cho 3 giây đầu; giữ tò mò tới cuối (để dở việc, cho người xem đoán); mỗi cảnh có âm thanh đặc trưng; cảnh cuối có câu kéo bình luận (cho chọn A hay B, hoặc kết mở); lời thuyết minh viết như nói chuyện.
- Lưu thêm **KichBan_viral.txt**: công thức đã chọn và lý do, 3–5 câu mở đầu kèm dòng "vì sao giữ chân người xem", câu kéo bình luận.
- Không áp dụng các phần chỉ dành cho quay điện thoại (chữ trên màn hình, CapCut, cảnh 1–3 giây) vì Veo tạo mỗi cảnh một đoạn liền.

## v1.0.6 (sửa lỗi theo bản phản biện độc lập + nhân vật đồng nhất, 12/2026)
**Nhân vật đồng nhất giữa các cảnh (quan trọng nhất):**
- **Nhân vật giữ nguyên giữa các cảnh:** trước đây AI chỉ được *dặn* tả lại nhân vật nên hay quên hoặc tả khác đi. Nay Prompt AI viết một **hồ sơ nhân vật chi tiết** (tuổi, dáng, khuôn mặt, tóc, màu da, MỘT bộ trang phục cố định với màu cụ thể, phụ kiện) và **tool tự chèn nguyên văn** hồ sơ đó vào mọi cảnh có nhân vật xuất hiện. Cảnh không có nhân vật thì không chèn. AI chỉ được gọi đúng tên (ví dụ "Mẹ", "Bé Bi"), không được tự đổi ngoại hình.
- **Bối cảnh cố định B01, B02…** (giống gói 90 cảnh mẫu của bạn): mỗi bối cảnh có mô tả cố định và được chèn vào các cảnh dùng nó, nên nhà cửa, phòng bếp… không đổi qua từng video.
- File **NhanVat.txt** được lưu cùng thư mục kịch bản để bạn xem lại hồ sơ nhân vật và bối cảnh.
- **Viết prompt theo mẫu thật của từng danh mục:** nút **📄 Mẫu prompt** cạnh ô Danh mục mở file mẫu của danh mục đó. Dán 1–3 prompt mẫu thật (mỗi prompt cách nhau 1 dòng trống), AI sẽ viết đúng cấu trúc, độ dài, cách tả góc máy và âm thanh của mẫu. Danh mục "Hoạt hình 2D tài liệu" có sẵn 3 mẫu lấy từ gói 90 cảnh bạn gửi. Danh mục chưa có mẫu thì viết theo cấu trúc của gói đó (BỐI CẢNH, HÀNH ĐỘNG, GÓC MÁY, CHUYỂN ĐỘNG VÀ HIỆU ỨNG, ÂM THANH, YÊU CẦU CUỐI).
- Khi Gemini trả thiếu ý cảnh, tool hỏi thêm cho đủ thay vì lấp bằng câu chung chung; nếu vẫn thiếu thì báo rõ.
- Chỉ dẫn danh mục hoặc mẫu của bạn được ưu tiên hơn luật chung; 2 danh mục phim Việt dặn rõ nhân vật là người Việt.
- Lưu ý: prompt cũ tạo bằng bản trước không có hồ sơ nhân vật, hãy bấm TẠO PROMPT lại. Thêm 9 bài kiểm thử về nhân vật và mẫu prompt.
**Sửa lỗi Flow nghiêm trọng:**
- **Nhiều luồng không còn gán nhầm video vào cảnh khác.** Prompt Xưởng Prompt có chung đoạn phong cách dài ở đầu, bản cũ nhận diện cảnh bằng 40 ký tự đầu nên bị lẫn. Nay mỗi cảnh được nhận diện bằng đoạn chữ CHỈ cảnh đó có.
- **Không bao giờ gửi trùng prompt (mất credit 2 lần):** đã bắt đầu gửi lên Flow thì tool chờ tới xong, không báo lỗi giữa chừng để gửi lại; yêu cầu chưa kịp gửi thì hủy hẳn khỏi hàng đợi.
- Không nhận video "mồ côi" (của cảnh đã bỏ / tự tạo tay) cho cảnh khác; lỗi cũ có sẵn trên trang không bị tính cho cảnh mới.
- Chỉ bấm "Phê duyệt" nằm trong câu hỏi trừ credit/tín dụng.
**Ổn định:** khóa phiên bản thư viện đã kiểm thử; cập nhật lỗi khi cài thư viện thì trả thư viện về như cũ; trình cập nhật không mở cửa sổ tool thứ 2; đóng tool thoát ngay (không treo vài phút); giải phóng RAM video của cảnh bị bỏ; câu dặn đầu prompt sửa được trong flow_selectors.json.
Thêm 15 bài kiểm thử, có bài prompt chung đoạn đầu dài như Xưởng Prompt.

## v1.0.5 (chọn nơi lưu video trước mỗi lượt, 12/2026)
- Bấm **🚀 BẮT ĐẦU** là hiện hộp **Chọn nơi lưu video**: giữ thư mục cũ, **📁 Chọn thư mục khác…** (ổ D, E, USB… tùy ý) hoặc **➕ Tạo thư mục mới…** (tự đặt tên theo ngày giờ, sửa được). Thư mục được nhớ cho lần sau.
- Không muốn bị hỏi: bỏ tick **"Hỏi mỗi lần"** cạnh ô Thư mục lưu video (tick lại bất cứ lúc nào).
- Chọn thư mục bằng nút 📁 giờ được lưu ngay, mở lại tool vẫn còn.

## v1.0.4 (chạy nhiều luồng Flow ổn định hơn, 12/2026)
- **Sửa "Locator.click: Timeout 30000ms" khi chạy 3–4 luồng:** khi Flow đang trả lời cảnh trước, ô nhập tạm bận. Tool nay chờ ô nhập rảnh (tối đa 90 giây, tự bấm Esc nếu có hộp thoại) rồi mới gửi; nếu vẫn không được thì **tự thử lại**, không đánh Lỗi ngay.

## v1.0.3 (Flow tự kết nối lại, 12/2026)
- **Sửa báo lỗi nhầm "Flow báo: Trang web này được bảo vệ…":** đó là dòng chữ reCAPTCHA / Chính sách quyền riêng tư của Google, không phải lỗi video. Tool bỏ qua các dòng chữ pháp lý này.
- **Tự kết nối lại project:** nếu cửa sổ Flow bị chuyển sang trang khác (trang nâng cấp gói, trang chủ…), tool tự quay lại đúng project đang làm rồi tạo tiếp.
- **Sửa lỗi "Locator.click: Timeout 30000ms":** khi có hộp thoại che ô nhập, tool bấm Esc để đóng rồi thử lại; báo lỗi bằng tiếng Việt và tự thử lại thay vì dừng.

## v1.0.2 (Flow tự phê duyệt + nhanh hơn, 12/2026)
- **Sửa lỗi Flow hủy video "confirmation timed out":** Flow mới hỏi *"Bạn có muốn tôi bắt đầu tạo… 12 tín dụng không?"*. Tool nay **tự bấm "Luôn phê duyệt trong dự án"** (các cảnh sau Flow không hỏi lại), hoặc "Phê duyệt". Không bao giờ bấm "Từ chối". Nếu Flow vẫn hủy vì hết giờ xác nhận, tool nhận ra và tự gửi lại.
- **Nhanh hơn, chất lượng giữ nguyên:** giãn cách giữa các lần gửi 6 → 3 giây; kiểm tra video xong mỗi 4 giây (trước 10 giây) nên tải về sớm hơn; nhiều cảnh chờ cùng lúc dùng chung 1 lần đọc trang Flow.
- Ô số luồng bị khóa trong lúc đang chạy (đổi giữa chừng không có tác dụng, trước đây dễ hiểu nhầm).
- Dòng "Lỗi mạng khi chờ" ở chế độ Flow đổi thành "Flow phản hồi chậm… vẫn đang chờ video" (không phải lỗi, tool tự hỏi lại).
- Thêm 2 bài kiểm thử Flow có câu hỏi phê duyệt (tổng 43 bài đều qua).

## v1.0.1
- Kiểm tra kết nối: lỗi "requires billing" giờ báo đúng là **project chưa bật thanh toán** (trước đây báo nhầm là thiếu quyền).

## v1.0.0 (cài đặt 1 lần + nút Cập nhật, 12/2026)
- **`CAI_DAT.bat`**: bấm đúp 1 lần là cài xong. Tự cài Python 3.12 nếu máy chưa có (không cần Admin), cài thư viện, tạo biểu tượng **Veo Tool** ngoài Desktop + Start Menu (có mục Gỡ cài đặt). Tool nằm ở `%LOCALAPPDATA%\VeoTool\app`.
- Nút **⬆ CẬP NHẬT** (góc trên bên phải): kiểm tra bản mới trên GitHub, tải về, kiểm tra file, tự đóng tool, thay mã, cài thêm thư viện nếu bản mới cần, rồi tự mở lại. Lỗi thì tự trả lại bản cũ.
- Mở tool là tự kiểm tra bản mới (nền, không làm phiền); có bản mới thì nút đổi thành **⬆ CÓ BẢN MỚI**. Có thể chọn "Bỏ qua bản này".
- **📦 Cập nhật từ file zip** khi không có mạng.
- Cài đặt, key, hồ sơ Chrome Flow (`%APPDATA%\VeoTool`) giữ nguyên qua mọi lần cập nhật.
- Biểu tượng riêng cho tool. Thêm 7 bài kiểm thử cập nhật (tổng 41 bài đều qua). Tính năng tạo video, Flow, Prompt AI, Vbee… không đổi.

## v0.9.3 (kiểm tra toàn bộ lần cuối, 12/2026)
- **Sửa báo lỗi nhầm:** khi key Gemini miễn phí chỉ HẾT LƯỢT tạm thời (lỗi 429), Google kèm câu "check your plan and billing details" nên bản cũ tưởng là "cần bật thanh toán" và khuyên tạo key mới. Nay báo đúng là hết lượt, và **tự chuyển sang model Flash miễn phí khác** (mỗi model có lượt riêng) trước khi chờ thử lại.
- Thêm gemini-3.6-flash vào danh sách model miễn phí dự phòng.
- **Tab Tạo ảnh dùng được Gemini API key** (trước đây bắt buộc Project ID Google Cloud). Lưu ý: tạo ảnh qua API không có gói miễn phí, key cần bật thanh toán; nếu chưa bật, tool báo rõ bằng tiếng Việt và không thử lại vô ích.
- Thêm 3 bài kiểm thử (tổng 34 bài đều qua). Các phần khác (video API, Google Flow, Vbee, Thuyết minh, Nối video) đã chạy thử lại, không thay đổi.

## v0.9.2 (sửa lỗi 403 "cần bật thanh toán" khi bấm TẠO PROMPT, 12/2026)
- **Nguyên nhân:** Tạo Prompt / Viết AI trước đây gọi Gemini qua Google Cloud (Vertex AI). Vertex luôn đòi bật thanh toán, nên project chưa gắn thẻ sẽ báo `403 PERMISSION_DENIED ... requires billing`.
- **Mới:** ô **Gemini API key (MIỄN PHÍ)** trong ⚙ Cài đặt. Lấy key ở https://aistudio.google.com/apikey (không cần thẻ). Có key thì Tạo Prompt / Viết AI dùng key này, **không cần Project ID** nữa.
- Model mặc định đổi sang **gemini-3.1-flash-lite** (có gói miễn phí). Dùng key miễn phí mà chọn model Pro/ảnh thì tool tự đổi sang Flash-Lite.
- Gặp lỗi 403 "cần thanh toán" hoặc model không có lượt miễn phí → **tự thử lần lượt các model Flash miễn phí** (3.1 Flash-Lite → 3.5 Flash → 3 Flash preview → 3.5 Flash-Lite).
- Thông báo lỗi Gemini bằng **tiếng Việt dễ hiểu** (thiếu thanh toán, key sai, hết lượt miễn phí, chặn theo khu vực…), có nút **Mở trang lấy key** và **Mở Cài đặt để dán key**.
- Nút KIỂM TRA KẾT NỐI thử luôn key Gemini miễn phí (chỉ có key, không có Google Cloud cũng kiểm tra được).
- Không thay đổi phần tạo video (API / Google Flow).

## v0.9.1 (sửa chế độ Flow theo giao diện Flow mới, 12/2026)
- Flow mới (flow.google.com) nhập lệnh qua **khung trò chuyện bên phải "Bạn muốn tạo gì?"**. Tool nay tìm đúng ô này và nút **Bắt đầu tạo** (mũi tên →).
- **Bỏ qua ô/nút do tiện ích trình duyệt chèn vào** (AITOPIA và các trợ lý AI tương tự), không gõ nhầm vào đó nữa.
- Mỗi prompt được thêm câu dặn *"Create exactly 1 video (not an image)…"* để Flow tạo VIDEO, không tạo ảnh, không hỏi lại. Sửa hoặc xóa câu này trong ⚙ Cài đặt → Google Flow.
- Image to Video: bấm nút **+** cạnh ô nhập → **Tải lên** để gắn ảnh.
- Mỗi video tìm được đều **tải thử và kiểm tra đúng là file video** rồi mới nhận (không nhận nhầm ảnh/thumbnail).
- Biết video/thông báo lỗi là của cảnh nào nhờ prompt ở bong bóng chat ngay trước nó; thông báo lỗi cũ không bị gán nhầm cho cảnh sau.
- **Thư mục đã có video trùng tên**: tool hỏi *Bỏ qua cảnh đã có* hay *Tạo mới (ghi đè)*, không còn lặng lẽ "Bỏ qua" cả loạt.
- 🔍 Ghi lại trang Flow ghi thêm chữ cuối trang và các link đã thử, để sửa nhanh hơn.
- Địa chỉ Flow mặc định đổi sang https://flow.google.com/ (địa chỉ cũ vẫn tự chuyển).

## v0.9 (tạo video qua Google Flow bằng tài khoản Pro/Ultra của bạn)
- **Nguồn tạo video** mới: **🌐 Google Flow**. Tool điều khiển trang Flow trong Chrome (hồ sơ riêng, bạn tự đăng nhập 1 lần), dán từng prompt, bấm Tạo, chờ xong rồi tải video về thư mục lưu, đặt tên Scene_001.mp4… như cũ. Không trả tiền theo giây, chỉ trừ credit Flow trong gói.
- Làm được **Text to Video** và **Image to Video** (Flow ở chế độ Frames to Video). Start-End và Nhân vật vẫn dùng Google Cloud API.
- Nút **🌐 MỞ FLOW / ĐĂNG NHẬP** và **🔍 Ghi lại trang Flow** (chụp màn hình + thông tin trang để sửa nhanh khi Flow đổi giao diện).
- Gửi 1–4 video cùng lúc lên Flow (mặc định 1), giãn cách 6 giây giữa các lần gửi. Tự thử lại khi lỗi, nhận diện video bị chặn, không nhận nhầm video cũ cùng prompt.
- Cách tìm ô prompt / nút Tạo nằm trong `%APPDATA%\VeoTool\flow_selectors.json`, sửa được mà không cần bản mới.
- ⚙ Cài đặt: mục Google Flow (địa chỉ Flow, số video cùng lúc, đường dẫn Chrome, cổng điều khiển).
- Mọi tính năng cũ (API, Prompt AI, Viết AI, Tạo ảnh, Thuyết minh, Nối video) giữ nguyên.
- Thêm 6 bài kiểm thử chạy với trang Flow giả lập (tổng 22 bài đều qua).

## v0.8.2 (sửa lỗi Vbee 400 "voiceOwnership is required")
- Tải danh sách giọng gửi đúng tham số Vbee yêu cầu (voiceOwnership, languageCode). Lấy cả giọng Vbee và giọng riêng của bạn.
- Đọc đúng thông báo lỗi kiểu mới của Vbee.

## v0.8.1 (sửa lỗi Vbee 401)
- Tự bỏ chữ "Bearer", dấu cách, xuống dòng lẫn vào Token khi copy.
- Báo rõ khi ô Token đang là App ID hoặc Token bị copy thiếu (token đúng bắt đầu bằng eyJ…).
- Kiểm tra kết nối thử Token với cả máy chủ đọc giọng (không trừ điểm), gửi App ID theo mọi cách tài liệu Vbee ghi.
- Cài đặt có hướng dẫn chỗ lấy Token.

## v0.8 (giọng đọc Vbee)
- Tab **🎙️ Thuyết minh** có thêm **Nguồn giọng: Vbee (giọng Việt)** bên cạnh Google Chirp 3 HD.
- Nút **🔄 Tải giọng Vbee**: lấy toàn bộ giọng tiếng Việt tài khoản của bạn được dùng (giọng Vbee, cộng đồng, giọng riêng), lưu lại cho lần sau. Có thể dán thẳng mã giọng.
- Đọc theo .srt hoặc dán chữ như cũ, đặt đúng mốc thời gian, tự ghép vào video + phụ đề. Tốc độ Vbee 0.25–1.9×.
- Câu ngắn dùng Realtime API (nhanh); câu > 300 ký tự tự cắt ở dấu câu; giọng không có realtime tự chuyển Batch API và chờ link âm thanh (link Vbee hết hạn sau 3 phút nên tải ngay).
- Tự chờ và thử lại khi Vbee báo quá nhiều yêu cầu (429) hoặc lỗi máy chủ; lỗi sai Token / hết credit / sai mã giọng có ghi cách sửa.
- **⚙ Cài đặt**: thêm mục App ID, Token (ẩn ký tự, có nút Hiện), Webhook URL (không bắt buộc).
- **🔌 Kiểm tra kết nối** có thêm dòng **Giọng Vbee** (chỉ đọc danh sách giọng, không trừ ký tự).
- Thêm kiểm thử giả lập cho Vbee (15 bài kiểm thử đều qua).

## v0.7 (bản chạy thật + phản biện lần 2)
Lỗi nghiêm trọng khi chạy thật (bản giả lập không lộ ra):
1. **Gemini 2.5 đã bị Google ngừng (20/10/2026)** → Prompt AI / Viết AI sẽ lỗi. Đổi mặc định sang `gemini-3.5-flash-lite`, có danh sách dự phòng và **tự chuyển model** khi Google báo model không tồn tại.
2. **Imagen 4 đã bị Google ngừng (30/06/2026)** → tab Tạo ảnh sẽ lỗi. Chuyển sang model ảnh Gemini (Nano Banana 2 Lite / 2 / Pro).
Bổ sung để chạy thật an toàn:
3. Nút **🔌 KIỂM TRA KẾT NỐI** trong Cài đặt: thử key với Veo, Gemini, tạo ảnh, giọng đọc. Không tạo video, gần như miễn phí. Mỗi lỗi có ghi cách sửa (chưa bật API, thiếu quyền, key hỏng, chưa bật thanh toán…).
4. Lỗi Veo không thử lại được giờ có gợi ý cách sửa (vd 1080p/ảnh nhân vật thường cần 8 giây).
5. `run_dev.bat` tự kiểm tra Python, tự tạo môi trường riêng (.venv), chạy được khi bấm đúp từ bất kỳ đâu.
6. Giao diện vừa màn hình laptop 1366×768 (trước đây cần ~1600px).
7. README có mục **CHẠY THẬT TỪNG BƯỚC** + khuyên đặt ngân sách cảnh báo trên Google Cloud.

## v0.6 (thuyết minh giọng AI)
- Tab **🎙️ Thuyết minh**: đọc lời thuyết minh bằng giọng Google Chirp 3 HD (tiếng Việt / English, 14 giọng nữ, 16 giọng nam), chỉnh tốc độ, nghe thử.
- Đọc theo file .srt (Prompt AI tự tạo Narration.srt) hoặc dán chữ mỗi dòng một cảnh. Mỗi câu đặt đúng mốc thời gian; câu dài hơn cảnh tự đọc nhanh hơn (tối đa 1.35×).
- Tự ghép vào video: giữ tiếng gốc nhỏ lại (chỉnh 0–100%), gắn phụ đề tùy chọn → file *_thuyetminh.mp4.
- Nối video xong, tool hỏi có thêm thuyết minh không và tự điền sẵn video + file .srt.
- Chi phí: miễn phí 1 triệu ký tự/tháng (gói 90 cảnh của bạn ≈ 9.000 ký tự), sau đó ≈ $30 / 1 triệu ký tự.

## v0.5 (bộ công cụ AI theo kiểu vantheweb.com)
- Tab **✍️ Viết AI** (Gemini), 8 công cụ: SEO YouTube (tiêu đề, mô tả, tag, chương), kịch bản YouTube, ý tưởng video theo ngách, bài chuẩn SEO website, bài mạng xã hội, bài affiliate/review, prompt ảnh bán hàng, dịch/viết lại prompt sang tiếng Anh. Kết quả 1 nút chuyển sang Prompt AI, Text to Video hoặc Tạo ảnh; sao chép / lưu .md.
- Tab **🎨 Tạo ảnh** (Imagen 4 Fast/Standard/Ultra ≈ $0.02/0.04/0.06 mỗi ảnh): tạo ảnh hàng loạt, chế độ thumbnail YouTube, tỷ lệ 16:9/9:16/1:1/4:3/3:4, ước tính chi phí. 1 nút **CHUYỂN SANG IMAGE TO VIDEO** hoặc đưa ảnh vào bảng nhân vật.
- Tab gọn hơn, không còn bị tràn.

## v0.4 (sửa lỗi sau rà soát)
1. **Không còn bị tính tiền 2 lần:** trước đây mất mạng khi đang chờ video thì tool gửi lại yêu cầu mới (Google tính phí 2 lần). Nay chỉ hỏi lại trạng thái của video đã gửi.
2. **Nút Dừng an toàn hơn:** bấm Dừng thì không gửi thêm video mới, nhưng các video đã gửi (đã trả tiền) vẫn được chờ và tải về. Bấm lần 2 ("Hủy hẳn") mới bỏ.
3. Sửa lỗi: bấm Dừng trong lúc các luồng đang xếp hàng gửi vẫn gửi thêm video.
4. Chỉ thử lại với lỗi tạm thời (429 quá hạn mức, lỗi máy chủ, mạng). Lỗi sai tham số, sai quyền, prompt bị chặn thì báo ngay, không phí thời gian.
5. Giãn cách 2 giây giữa các lần gửi và chờ tăng dần khi gặp 429 để 5 luồng không bị Google chặn.
6. Ghi file video an toàn (.part rồi mới đổi tên): tắt máy giữa chừng không để lại file hỏng bị "Bỏ qua" lần sau. File rỗng sẽ được tạo lại.
7. Cài đặt được chụp lại khi bấm Bắt đầu: đổi tùy chọn lúc đang chạy không làm sai các cảnh còn lại.
8. Một cảnh lỗi bất ngờ không còn làm treo cả hàng đợi / nút Bắt đầu.
9. **Nối cảnh** lấy đúng khung hình cuối (trước đây có thể lấy nhầm khung đầu).
10. Ảnh đầu vào: tự xoay theo EXIF (ảnh điện thoại), nền trong suốt thành nền trắng, thu nhỏ ảnh quá lớn, tránh trùng tên ảnh khi chạy song song.
11. **Nối video:** chạy nền (không bị "Not Responding"), tự chuẩn hóa khi trộn clip 16:9/9:16 hoặc có/không tiếng, chạy được với đường dẫn tiếng Việt, có dấu nháy, dấu cách trên Windows.
12. Sửa lỗi đọc thông báo ffmpeg trên Windows tiếng Việt (UnicodeDecodeError).
13. Tạo Prompt AI: tự thử lại khi Gemini lỗi tạm thời, tự hỏi lại khi Gemini trả thiếu cảnh, đọc JSON chắc chắn hơn.
14. Ước tính chi phí tính đúng khi tắt âm thanh (rẻ hơn) và chế độ nhân vật (luôn 8 giây). Hỏi xác nhận khi thoát lúc đang tạo video.
- Thêm bộ kiểm thử tự động `tests/` (chạy giả lập, không tốn tiền): `python -m pytest tests`.
