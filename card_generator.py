"""
Instagram Card Generator  (1080 x 1350, 4:5)
Pillow 기반 카드 이미지 생성
"""

import os
import io
import textwrap
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageEnhance

# ── 카드 사이즈 & 컬러 팔레트 ──────────────────────────────────────
W, H = 1080, 1350

PALETTE = {
    "accent":      (232, 133,  90),   # 코랄 오렌지
    "accent_dark": (180,  95,  60),
    "gold":        (212, 175,  55),
    "white":       (255, 255, 255),
    "off_white":   (250, 248, 245),
    "dark":        ( 30,  28,  26),
    "gray":        (120, 118, 115),
    "light_gray":  (230, 228, 224),
    "overlay_dark":(  0,   0,   0, 160),
    "overlay_mid": (  0,   0,   0, 110),
    "overlay_light":(0,   0,   0,  70),
}


# ── 폰트 로더 ──────────────────────────────────────────────────────

FONT_PATHS = {
    "bold": [
        "/usr/share/fonts/truetype/nanum/NanumGothicBold.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
        str(Path(__file__).parent / "fonts" / "NanumGothicBold.ttf"),
    ],
    "regular": [
        "/usr/share/fonts/truetype/nanum/NanumGothic.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        str(Path(__file__).parent / "fonts" / "NanumGothic.ttf"),
    ],
}

_font_cache: dict = {}


def get_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    key = (size, bold)
    if key in _font_cache:
        return _font_cache[key]

    paths = FONT_PATHS["bold"] if bold else FONT_PATHS["regular"]
    for p in paths:
        if os.path.exists(p):
            try:
                f = ImageFont.truetype(p, size)
                _font_cache[key] = f
                return f
            except Exception:
                continue

    f = ImageFont.load_default()
    _font_cache[key] = f
    return f


# ── 이미지 유틸 ────────────────────────────────────────────────────

def open_photo(data: bytes) -> Image.Image:
    img = Image.open(io.BytesIO(data)).convert("RGB")
    return img


def fit_crop(img: Image.Image, size=(W, H)) -> Image.Image:
    """중앙 크롭 후 리사이즈"""
    tw, th = size
    iw, ih = img.size
    scale = max(tw / iw, th / ih)
    new_w, new_h = int(iw * scale), int(ih * scale)
    img = img.resize((new_w, new_h), Image.LANCZOS)
    left = (new_w - tw) // 2
    top  = (new_h - th) // 2
    return img.crop((left, top, left + tw, top + th))


def add_gradient(img: Image.Image, direction="bottom", opacity=0.65) -> Image.Image:
    """아래쪽 or 전체 그라디언트 오버레이"""
    base = img.convert("RGBA")
    overlay = Image.new("RGBA", base.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    iw, ih = base.size

    if direction == "bottom":
        start_y = int(ih * 0.45)
        for y in range(start_y, ih):
            alpha = int(opacity * 255 * (y - start_y) / (ih - start_y))
            draw.line([(0, y), (iw, y)], fill=(0, 0, 0, alpha))
    elif direction == "top":
        end_y = int(ih * 0.5)
        for y in range(0, end_y):
            alpha = int(opacity * 255 * (end_y - y) / end_y)
            draw.line([(0, y), (iw, y)], fill=(0, 0, 0, alpha))
    else:  # full
        for y in range(ih):
            alpha = int(opacity * 255)
            draw.line([(0, y), (iw, y)], fill=(0, 0, 0, alpha))

    result = Image.alpha_composite(base, overlay)
    return result.convert("RGB")


def draw_centered_text(draw, text, y, font, color, max_width=920):
    """중앙 정렬 텍스트 (자동 줄바꿈)"""
    words = list(text)
    lines, line = [], ""
    for ch in text:
        test = line + ch
        bbox = draw.textbbox((0, 0), test, font=font)
        if bbox[2] - bbox[0] > max_width and line:
            lines.append(line)
            line = ch
        else:
            line = test
    if line:
        lines.append(line)

    for i, l in enumerate(lines):
        bbox = draw.textbbox((0, 0), l, font=font)
        tw = bbox[2] - bbox[0]
        x = (W - tw) // 2
        draw.text((x, y + i * (font.size + 12)), l, font=font, fill=color)

    return y + len(lines) * (font.size + 12)


def draw_card_number(draw, num, total=10, dark_bg=True):
    """카드 번호 (우하단)"""
    color = (200, 200, 200) if dark_bg else PALETTE["gray"]
    font = get_font(30)
    text = f"{num} / {total}"
    bbox = draw.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    draw.text((W - tw - 60, H - 70), text, font=font, fill=color)


def draw_accent_line(draw, y, x_start=80, x_end=180):
    """강조 선"""
    draw.rectangle([x_start, y, x_end, y + 4], fill=PALETTE["accent"])


# ── 카드 타입별 생성 함수 ──────────────────────────────────────────

def card_cover(photo_bytes: bytes, title: str, subtitle: str, num=1) -> Image.Image:
    """1번 커버 카드"""
    img = fit_crop(open_photo(photo_bytes))
    img = add_gradient(img, "full", 0.55)
    draw = ImageDraw.Draw(img)

    # 상단 브랜드 로고 자리
    font_brand = get_font(32)
    draw.text((60, 60), "MATJIP STUDIO", font=font_brand, fill=(255, 255, 255, 160))

    # 장식 선
    draw.rectangle([60, 110, 200, 114], fill=PALETTE["accent"])

    # 메인 타이틀
    font_title = get_font(96, bold=True)
    draw_centered_text(draw, title, H // 2 - 80, font_title, PALETTE["white"])

    # 구분선
    draw.rectangle([W // 2 - 80, H // 2 + 50, W // 2 + 80, H // 2 + 53],
                   fill=PALETTE["accent"])

    # 부제목
    font_sub = get_font(46)
    draw_centered_text(draw, subtitle, H // 2 + 80, font_sub,
                       (240, 235, 230))

    draw_card_number(draw, num)
    return img


def card_photo(photo_bytes: bytes, title: str, body: str, emoji: str, num=1) -> Image.Image:
    """음식/메뉴 사진 카드"""
    img = fit_crop(open_photo(photo_bytes))
    img = add_gradient(img, "bottom", 0.80)
    draw = ImageDraw.Draw(img)

    bottom_y = H - 340
    draw_accent_line(draw, bottom_y)

    font_emoji = get_font(52)
    draw.text((80, bottom_y + 20), emoji, font=font_emoji, fill=PALETTE["white"])

    font_title = get_font(72, bold=True)
    draw_centered_text(draw, title, bottom_y + 90, font_title, PALETTE["white"], max_width=900)

    font_body = get_font(40)
    draw_centered_text(draw, body, bottom_y + 190, font_body, (230, 225, 220), max_width=900)

    draw_card_number(draw, num)
    return img


def card_info(info_dict: dict, title: str, emoji: str, num=1) -> Image.Image:
    """정보 카드 (밝은 배경)"""
    img = Image.new("RGB", (W, H), PALETTE["off_white"])
    draw = ImageDraw.Draw(img)

    # 상단 컬러 배너
    draw.rectangle([0, 0, W, 260], fill=PALETTE["dark"])
    draw.rectangle([0, 240, W, 264], fill=PALETTE["accent"])

    font_header = get_font(80, bold=True)
    draw_centered_text(draw, f"{emoji}  {title}", 70, font_header, PALETTE["white"])

    # 정보 항목
    font_label = get_font(36)
    font_value = get_font(44, bold=True)

    label_colors = {
        "주소": PALETTE["accent"],
        "영업시간": (80, 160, 120),
        "가격대": (180, 120, 60),
        "전화번호": (80, 120, 180),
        "카테고리": PALETTE["gray"],
    }

    y = 310
    for label, value in info_dict.items():
        if not value:
            continue
        color = label_colors.get(label, PALETTE["accent"])

        # 왼쪽 강조 바
        draw.rectangle([60, y, 68, y + 95], fill=color)

        draw.text((90, y + 5), label, font=font_label, fill=PALETTE["gray"])
        # 긴 텍스트 줄바꿈
        wrapped = textwrap.fill(str(value), width=20)
        draw.text((90, y + 42), wrapped.split("\n")[0], font=font_value, fill=PALETTE["dark"])
        if "\n" in wrapped:
            draw.text((90, y + 95), wrapped.split("\n")[1], font=font_value, fill=PALETTE["dark"])
            y += 160
        else:
            y += 120

        # 구분선
        draw.line([(90, y), (W - 90, y)], fill=PALETTE["light_gray"], width=1)
        y += 20

    draw_card_number(draw, num, dark_bg=False)
    return img


def card_review(rating: float, highlights: list, one_liner: str, num=9) -> Image.Image:
    """종합 평가 카드"""
    img = Image.new("RGB", (W, H), PALETTE["dark"])
    draw = ImageDraw.Draw(img)

    # 배경 장식 원
    draw.ellipse([W - 350, -150, W + 100, 300], fill=(45, 42, 38))
    draw.ellipse([-150, H - 300, 250, H + 150], fill=(45, 42, 38))

    # 제목
    font_title = get_font(80, bold=True)
    draw_centered_text(draw, "총  평", 100, font_title, PALETTE["accent"])

    draw.rectangle([W // 2 - 80, 210, W // 2 + 80, 214], fill=PALETTE["accent"])

    # 별점
    full_star = "★"
    empty_star = "☆"
    stars = full_star * int(rating) + empty_star * (5 - int(rating))
    font_stars = get_font(90, bold=True)
    draw_centered_text(draw, stars, 260, font_stars, PALETTE["gold"])

    font_score = get_font(55)
    draw_centered_text(draw, f"{rating:.1f} / 5", 390, font_score, (200, 195, 190))

    draw.rectangle([W // 2 - 120, 470, W // 2 + 120, 473], fill=(60, 58, 54))

    # 한줄평
    font_quote = get_font(48)
    draw_centered_text(draw, f'"{one_liner}"', 510, font_quote, PALETTE["white"])

    # 하이라이트
    font_hl = get_font(40)
    y = 680
    for hl in highlights[:4]:
        draw_centered_text(draw, f"✓   {hl}", y, font_hl, (200, 195, 190))
        y += 100

    draw_card_number(draw, num)
    return img


def card_cta(photo_bytes: bytes, handle: str, restaurant_name: str,
             address: str, num=10) -> Image.Image:
    """마무리 CTA 카드"""
    img = fit_crop(open_photo(photo_bytes))
    img = add_gradient(img, "full", 0.65)
    draw = ImageDraw.Draw(img)

    # 중앙 상단 핸들
    font_handle = get_font(64, bold=True)
    draw_centered_text(draw, f"@{handle}", 160, font_handle, PALETTE["accent"])

    draw.rectangle([W // 2 - 100, 255, W // 2 + 100, 259], fill=PALETTE["accent"])

    font_cta1 = get_font(44)
    draw_centered_text(draw, "팔로우하면 매주 새로운", 290, font_cta1, (235, 230, 225))
    draw_centered_text(draw, "서울 · 경기 맛집 정보를 알려드려요 🍽️", 350, font_cta1, (235, 230, 225))

    # 가게명
    font_name = get_font(78, bold=True)
    draw_centered_text(draw, restaurant_name, H // 2 + 50, font_name, PALETTE["white"])

    # 주소
    font_addr = get_font(38)
    draw_centered_text(draw, f"📍  {address}", H // 2 + 160, font_addr, (210, 205, 200))

    draw_card_number(draw, num)
    return img


# ── 메인 생성 함수 ──────────────────────────────────────────────────

def generate_all_cards(
    photos_bytes: list,
    restaurant_info: dict,
    content_data: dict,
) -> list:
    """10장 카드 전체 생성"""

    cards_meta = content_data.get("cards", [])
    images = []

    # 폴백용 플레이스홀더 이미지
    def placeholder(color=(200, 198, 195)):
        img = Image.new("RGB", (W, H), color)
        draw = ImageDraw.Draw(img)
        font = get_font(50, bold=True)
        draw.text((W // 2 - 80, H // 2 - 30), "사진 없음", font=font, fill=(150, 148, 145))
        return img

    def get_photo(idx: int) -> bytes | None:
        if not photos_bytes:
            return None
        idx = max(0, min(idx, len(photos_bytes) - 1))
        return photos_bytes[idx]

    restaurant_name = restaurant_info.get("name", "가게명")
    address = (restaurant_info.get("address")
               or restaurant_info.get("roadAddress")
               or restaurant_info.get("location", ""))
    handle = restaurant_info.get("instagram_handle", "matjip_official")
    overall = float(restaurant_info.get("overall_rating", 4))

    for meta in cards_meta[:10]:
        num = meta.get("card_number", len(images) + 1)
        ctype = meta.get("type", "photo")
        title = meta.get("title", "")
        subtitle = meta.get("subtitle", "")
        body = meta.get("body", subtitle)
        emoji = meta.get("emoji", "🍴")
        photo_idx = meta.get("photo_index", max(0, num - 1))

        try:
            pb = get_photo(photo_idx)

            if ctype == "cover":
                img = card_cover(pb, restaurant_name, subtitle or title, num) if pb else placeholder()

            elif ctype == "info":
                info_dict = {}
                if address:
                    info_dict["주소"] = address
                if restaurant_info.get("hours"):
                    info_dict["영업시간"] = restaurant_info["hours"]
                if restaurant_info.get("price"):
                    info_dict["가격대"] = restaurant_info["price"]
                if restaurant_info.get("telephone"):
                    info_dict["전화번호"] = restaurant_info["telephone"]
                if restaurant_info.get("category"):
                    info_dict["카테고리"] = restaurant_info["category"]
                img = card_info(info_dict, title, emoji, num)

            elif ctype == "review":
                highlights = [body] if body else ["맛있어요", "분위기 좋아요", "또 오고 싶어요"]
                img = card_review(overall, highlights,
                                  subtitle or "강력 추천합니다!", num)

            elif ctype == "cta":
                img = card_cta(pb, handle, restaurant_name, address, num) if pb else placeholder()

            else:  # photo (기본)
                img = card_photo(pb, title, body, emoji, num) if pb else placeholder()

        except Exception as e:
            print(f"[card_generator] 카드 {num} 오류: {e}")
            img = placeholder((210, 205, 200))

        images.append(img)

    # 10장 미만이면 빈 카드 채우기
    while len(images) < 10:
        images.append(placeholder())

    return images
