"""Danh mục ngách video. Mỗi mẫu là chỉ dẫn phong cách cho AI viết prompt Veo.
Bạn có thể thêm mẫu riêng trong file %APPDATA%/VeoTool/templates_custom.json
dạng [{"group": "...", "name": "...", "guide": "..."}]."""
from __future__ import annotations

import json

from .config import config_dir

_T = [
    # (nhóm, tên, chỉ dẫn phong cách)
    ("Hoạt hình", "Hoạt hình 2D tài liệu", "2D hand-drawn digital cartoon documentary animation, clean outlines, flat colors with soft shading, explanatory visuals, maps and diagrams WITHOUT any text."),
    ("Hoạt hình", "Hoạt hình 2D truyện cổ tích", "Warm 2D storybook animation, painterly backgrounds, expressive characters, fairy-tale lighting, gentle camera moves."),
    ("Hoạt hình", "Hoạt hình 3D ý nghĩa", "Pixar-like 3D animation, soft global illumination, emotional character acting, heart-warming life lessons."),
    ("Hoạt hình", "Hoạt hình 3D thiếu nhi", "Bright, colorful 3D kids animation, rounded cute characters, simple clear actions, safe and cheerful tone."),
    ("Hoạt hình", "Sitcom gia đình 2D", "2D family sitcom cartoon, comedic timing, exaggerated expressions, cozy home interiors, short dialogue lines."),
    ("Hoạt hình", "Truyện tranh vintage cổ điển", "1930s rubber-hose vintage cartoon style, film grain, sepia/limited palette, bouncy motion."),
    ("Hoạt hình", "Stickman kể chuyện / biết tuốt", "Minimal stickman animation on clean white background, simple icons and props, clear visual metaphors, playful motion."),
    ("Hoạt hình", "Hoạt hình trái cây drama", "3D anthropomorphic fruit characters in soap-opera drama, glossy textures, kitchen or market settings, over-the-top emotions."),
    ("Hoạt hình", "Roblox / Minecraft style", "Blocky voxel game-style 3D world, bright saturated colors, playful adventure and building actions."),
    ("ASMR & Ẩm thực", "Nấu ăn ASMR", "Close-up macro cooking ASMR, crisp sizzling and chopping sounds, shallow depth of field, satisfying textures, no talking."),
    ("ASMR & Ẩm thực", "Nấu ăn Ghibli ASMR", "Studio-Ghibli-inspired hand-painted anime look, cozy rustic kitchen, steam and warm light, gentle cooking ASMR sounds."),
    ("ASMR & Ẩm thực", "Nấu ăn tí hon (miniature)", "Miniature cooking with tiny utensils and tiny stove, tilt-shift macro look, satisfying ASMR sounds."),
    ("ASMR & Ẩm thực", "Nấu ăn trên đá / ngoài trời", "Outdoor primitive cooking on hot stone in nature, wild landscape, crackling fire, sizzling ASMR."),
    ("ASMR & Ẩm thực", "Trái cây ASMR / trái cây siêu to", "Hyper-real fruit cutting ASMR, giant or glass-like fruits, slow motion juice, crisp cutting sounds."),
    ("ASMR & Ẩm thực", "POV ẩm thực Việt Nam", "First-person POV street-food tour in Vietnam, handheld feel, vendors cooking, vivid local ambience."),
    ("POV", "POV trượt nước / phiêu lưu", "First-person POV action camera, fast motion, wide-angle lens, thrilling water-slide or adventure ride."),
    ("POV", "POV cưỡi rồng / huyền ảo", "First-person POV riding a dragon over epic fantasy landscapes, wind, clouds, cinematic scale."),
    ("POV", "POV góc nhìn động vật", "Camera at the animal's eye level and perspective, natural behavior, immersive nature sounds."),
    ("POV", "POV đạp xe", "First-person cycling POV through scenic roads, golden hour, handlebar view, natural ambience."),
    ("Timelapse", "Timelapse thi công / kiến trúc", "Construction timelapse from empty lot to finished building, fixed camera, workers and machines in fast motion, day-night cycles."),
    ("Timelapse", "Timelapse phục hồi (xe cũ, rỉ sét)", "Restoration timelapse: rusty old object cleaned, repaired and repainted to like-new, satisfying before/after."),
    ("Timelapse", "Timelapse cây trồng phát triển", "Plant growth timelapse from seed to bloom/fruit, macro lens, soil cross-section optional, soft light."),
    ("Timelapse", "Timelapse thời tiền sử", "Prehistoric world evolution timelapse, dinosaurs and ancient landscapes changing over ages, epic documentary look."),
    ("Timelapse", "Timelapse tạo hình trái cây / điêu khắc", "Fruit carving / sculpting timelapse, hands at work, intricate final reveal."),
    ("Phim & Drama", "Phim ngắn đời sống", "Realistic cinematic short film about everyday life, natural lighting, emotional beats, subtle acting."),
    ("Phim & Drama", "Drama gia đình / mẹ chồng nàng dâu", "Vietnamese family drama with Vietnamese characters, home kitchen and living room, tense dialogue, close-ups on reactions."),
    ("Phim & Drama", "Phim tổng tài", "Glossy CEO romance drama, luxury offices and cars, dramatic slow motion, sharp suits."),
    ("Phim & Drama", "Phim kinh dị", "Horror short, low-key lighting, slow creeping camera, eerie sound design, jump-scare timing (not gory)."),
    ("Phim & Drama", "Phim cinematic 4D", "Epic blockbuster cinematic shots, dramatic lighting, anamorphic lens flares, sweeping camera moves."),
    ("Phim & Drama", "Chuyện vợ chồng nông thôn Việt", "Rural Vietnamese village life with Vietnamese characters, rice fields, simple house, humorous and warm husband-wife moments."),
    ("Giáo dục & Khoa học", "Phim tài liệu AI", "Documentary style, realistic footage look, informative visuals, steady cinematic camera, narrator-driven."),
    ("Giáo dục & Khoa học", "Giải đáp khoa học", "Clear science explainer visuals, 3D cutaways and simulations, no on-screen text."),
    ("Giáo dục & Khoa học", "Sức khỏe 3D / nội tạng hài hước", "3D medical visualization inside the human body; optionally cute talking organs for humor."),
    ("Giáo dục & Khoa học", "Động vật X-quang / giải mã động vật", "Animal anatomy and behavior explained with X-ray/cutaway visuals, documentary tone."),
    ("Giáo dục & Khoa học", "Học tiếng Anh cùng bé", "Kids' English learning, bright 3D classroom or playground, one simple word or sentence per scene, cheerful."),
    ("Giáo dục & Khoa học", "Tâm lý học chữa lành / đạo lý", "Calm, healing visuals with symbolic metaphors, soft colors, slow camera, reflective narration."),
    ("Động vật", "Động vật mini siêu đỉnh", "Tiny cute animals in macro photography style, everyday objects for scale, adorable actions."),
    ("Động vật", "Cứu hộ động vật tí hon ASMR", "Gentle rescue of tiny animals, macro close-ups, caring hands, satisfying cleaning ASMR."),
    ("Động vật", "Động vật biển", "Underwater documentary, coral reefs, marine animals, caustic light rays."),
    ("Động vật", "Capybara học nấu ăn", "Cute capybara chef character cooking step by step, cozy kitchen, warm humor."),
    ("Sản phẩm & Bán hàng", "Review sản phẩm", "Clean product review shots: unboxing, details close-up, in-use demonstrations, studio lighting."),
    ("Sản phẩm & Bán hàng", "Catwalk quảng cáo thời trang", "Fashion runway ad, model walking, dramatic lighting, slow-motion fabric movement."),
    ("Sản phẩm & Bán hàng", "Video bất động sản", "Real-estate walkthrough, smooth gimbal moves through rooms, drone exterior, bright natural light."),
    ("Sản phẩm & Bán hàng", "Mở hộp xe mô hình / lắp ráp", "Satisfying unboxing and assembly of scale models or motorcycles, macro detail, ASMR clicks."),
    ("Thế giới kỳ ảo", "Thế giới huyền huyễn", "Eastern fantasy (xianxia) world, floating mountains, cultivators, glowing magic, epic scale."),
    ("Thế giới kỳ ảo", "Thế giới tí hon", "Tiny people living in a giant everyday world, tilt-shift, whimsical adventures."),
    ("Thế giới kỳ ảo", "Bước vào giấc mơ", "Surreal dreamlike transitions, impossible architecture, soft glow, slow floating camera."),
]


def all_templates() -> list[dict]:
    out = [{"group": g, "name": n, "guide": d} for g, n, d in _T]
    p = config_dir() / "templates_custom.json"
    if p.exists():
        try:
            for t in json.loads(p.read_text(encoding="utf-8")):
                if t.get("name") and t.get("guide"):
                    out.append({"group": t.get("group") or "Mẫu của tôi", "name": t["name"], "guide": t["guide"]})
        except Exception:
            pass
    out.append({"group": "Tùy chỉnh", "name": "Tự mô tả phong cách", "guide": ""})
    return out
