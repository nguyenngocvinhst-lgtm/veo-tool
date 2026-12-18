"""Công thức video viral (v1.0.7).

Nguồn: skill "viral-video-script" của Nghề Content, trang aiviral.vn/thu-vien-skill/viral-video-script
(người dùng gửi). Bảng 20 công thức và các nguyên tắc dưới đây chép theo đúng nội dung trang đó;
chỉ bỏ những phần chỉ dành cho quay bằng điện thoại (chữ trên màn hình, CapCut, chân máy).
"""
from __future__ import annotations

# (số, tên, cốt lõi, hợp với)
FORMULAS = [
    (1, "Câu hỏi đối lập lớn", "Đặt câu đố \"ít hay nhiều hơn X?\" rồi làm thử thách", "Ăn uống, thời trang, làm đẹp, gym"),
    (2, "Phong cách", "Một món đồ quen thuộc, làm theo phong cách của nhiều nước hay vùng miền", "Thời trang, ăn uống, đồ thủ công"),
    (3, "Lợi ích phút chót", "Các bước đơn giản, kết quả bất ngờ ở cuối", "Nấu ăn, chăm da, đồ thủ công"),
    (4, "So sánh hai phe", "Chia đôi màn hình so gu của hai nhóm người", "Thời trang, làm tóc, trang trí"),
    (5, "Tính tiền tinh tinh", "Quay lúc bán hàng, cộng dồn doanh thu kèm tiếng \"tinh tinh\"", "Bán hàng, kinh doanh"),
    (6, "Lén lút", "Lén làm điều mình thích khi người \"canh\" vắng mặt", "Nấu ăn, văn phòng, mẹ bỉm"),
    (7, "Đắt hay rẻ", "Cho người xem đoán món đồ đắt hay rẻ", "Nội thất, thời trang, mỹ phẩm"),
    (8, "Một mình", "Kể trải nghiệm làm mọi việc một mình", "Ăn uống, du lịch, làm đêm"),
    (9, "Lắp ráp nhanh", "Ghép các phần rời thành món hoàn chỉnh", "Nội thất, đồ thủ công, công nghệ"),
    (10, "Tiếng \"póc\"", "Mở đầu bằng âm thanh đặc trưng của nghề", "Nấu ăn, công nghệ, làm đẹp"),
    (11, "Cuộc sống nổi bật", "Cho thấy công việc hay cuộc sống khác người", "Nghề đặc thù, lối sống lạ"),
    (12, "Thay đổi bối cảnh", "Cùng một hành động, bối cảnh đổi liên tục", "Du lịch, thời trang, ăn uống"),
    (13, "So sánh đối lập", "Hai thứ trái ngược: trước và sau, sang và bình dân", "Mọi ngành"),
    (14, "Review đồ tệ", "Review món đồ hỏng hay tệ một cách hài hước", "Review, mua sắm online"),
    (15, "Kể chuyện cá nhân", "Câu chuyện thật chạm cảm xúc", "Mọi ngành"),
    (16, "Bất thường trong bình thường", "Điều lạ trong thứ quen thuộc", "Đời sống, giáo dục"),
    (17, "Nỗ lực ít", "Kết quả ấn tượng từ công sức hay chi phí rất ít", "Nấu ăn, làm đẹp, đồ tự làm"),
    (18, "Cuộc sống mơ ước", "Lối sống nhiều người ao ước", "Du lịch, nghề nghiệp"),
    (19, "Khổng lồ", "Làm phiên bản rất lớn của thứ quen thuộc", "Nấu ăn, thử thách"),
    (20, "Đi chợ", "Quay lúc đi chợ mua nguyên liệu tới khi ra món", "Nấu ăn, kinh doanh, gia đình"),
]

OFF = "Không dùng công thức viral"
AUTO = "AI tự chọn công thức hợp nhất"


def choices() -> list[str]:
    return [OFF, AUTO] + [f"{n}. {name}" for n, name, _, _ in FORMULAS]


def _table() -> str:
    return "\n".join(f"{n}. {name}: {core} (hợp với: {fit})" for n, name, core, fit in FORMULAS)


def find(choice: str):
    for f in FORMULAS:
        if choice.startswith(f"{f[0]}. "):
            return f
    return None


# Các nguyên tắc của skill áp dụng được cho video AI (Veo tạo từng cảnh 8 giây, không quay điện thoại)
PRINCIPLES = """VIRAL SHORT-VIDEO PRINCIPLES (from the user's viral-script source, follow them):
1. The first 3 seconds decide whether viewers stay or swipe: scene 1 must be the strongest, most surprising image.
2. Keep viewers through curiosity: leave something unfinished until the end, or let the viewer guess the result.
3. Sound matters as much as the picture: give each scene a signature sound (sizzle, cutting, "ting ting" cash sound...).
4. Give viewers a reason to comment: offer two choices to pick from, or end openly.
5. Narration is written like talking to a friend, not like a book.
6. Prefer simple, clear ideas; one strong idea per scene."""


def rules(choice: str) -> str:
    """Đoạn chỉ dẫn thêm cho Gemini. Rỗng nếu tắt."""
    if not choice or choice == OFF:
        return ""
    f = find(choice)
    if f:
        pick = (f"Use viral formula #{f[0]} \"{f[1]}\": {f[2]}. Build the whole story around this formula.")
    else:
        pick = ("Pick the 1 or 2 viral formulas from this table that best fit the idea and niche, and build the story "
                "around them:\n" + _table())
    return PRINCIPLES + "\n" + pick


def outline_fields() -> dict:
    return {
        "formula": {"type": "string", "description": "The viral formula(s) used and in one sentence why"},
        "hooks": {"type": "array", "items": {"type": "object", "properties": {
            "hook": {"type": "string", "description": "Opening for the first 3 seconds (image + first narration line)"},
            "why": {"type": "string", "description": "One line: why it keeps viewers watching"}},
            "required": ["hook", "why"]}, "description": "3 to 5 alternative openings; beat 1 uses the best one"},
        "comment_bait": {"type": "string", "description": "The question/choice at the end that makes viewers comment"},
    }
