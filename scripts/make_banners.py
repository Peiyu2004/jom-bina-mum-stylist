"""Generate the project's banner images from scratch.

Creates:
- docs/assets/social-preview.png (1920x1080, 16:9 — GitHub social preview / Open Graph)
- docs/assets/banner.png (2560x320, wide README banner)

Uses the app's warm earthy palette (olive greens, cream, terracotta).
Run:  python scripts/make_banners.py
"""

from PIL import Image, ImageDraw, ImageFilter, ImageFont

PALETTE = {
    "cream": "#f8f6f1",
    "cream2": "#f0ede6",
    "olive": "#515b49",
    "olive2": "#717b66",
    "olive3": "#a8ad94",
    "terracotta": "#b87962",
    "terracotta2": "#c59d7e",
    "brown": "#51483f",
    "ink": "#302c27",
}

APP_NAME = "Mum's Stylist"
TAGLINE = "Wardrobe & Outfit Matcher"


def find_font(size):
    candidates = [
        r"C:\Windows\Fonts\georgiai.ttf",  # Georgia italic (matches the app monogram)
        r"C:\Windows\Fonts\georgia.ttf",
        r"C:\Windows\Fonts\constan.ttf",
        r"C:\Windows\Fonts\calibri.ttf",
    ]
    for path in candidates:
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default()


def text_size(draw, text, font):
    bbox = draw.textbbox((0, 0), text, font=font)
    return bbox[2] - bbox[0], bbox[3] - bbox[1], bbox[0], bbox[1]


def draw_soft_background(width, height, base_hex):
    base = Image.new("RGB", (width, height), base_hex)
    overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    # soft large colour blobs, earthy tones
    blobs = [
        ((int(width * 0.18), int(height * 0.30)), int(width * 0.22), "#e2c7af", 90),
        ((int(width * 0.45), int(height * 0.72)), int(width * 0.16), "#b8c0ab", 110),
        ((int(width * 0.72), int(height * 0.35)), int(width * 0.20), "#a8ad94", 70),
        ((int(width * 0.88), int(height * 0.80)), int(width * 0.12), "#e7dac6", 95),
        ((int(width * 0.55), int(height * 0.18)), int(width * 0.10), "#efd4cd", 85),
    ]
    for (cx, cy), radius, color, alpha in blobs:
        d.ellipse(
            [cx - radius, cy - radius, cx + radius, cy + radius],
            fill=tuple(int(color[i : i + 2], 16) for i in (1, 3, 5)) + (alpha,),
        )
    overlay = overlay.filter(ImageFilter.GaussianBlur(radius=int(width * 0.045)))
    base = Image.alpha_composite(base.convert("RGBA"), overlay)
    return base.convert("RGB")


def draw_m_badge(draw, cx, cy, radius, ring=True):
    terracotta = tuple(int(PALETTE["terracotta"][i : i + 2], 16) for i in (1, 3, 5))
    cream = tuple(int(PALETTE["cream"][i : i + 2], 16) for i in (1, 3, 5))
    draw.ellipse([cx - radius, cy - radius, cx + radius, cy + radius], fill=terracotta)
    if ring:
        ring_col = tuple(int(PALETTE["terracotta2"][i : i + 2], 16) for i in (1, 3, 5))
        draw.ellipse(
            [cx - radius - 6, cy - radius - 6, cx + radius + 6, cy + radius + 6],
            outline=ring_col,
            width=4,
        )
    font = find_font(int(radius * 1.45))
    w, h, ox, oy = text_size(draw, "m", font)
    draw.text((cx - w / 2 - ox, cy - h / 2 - oy), "m", font=font, fill=cream)


def make_social_preview(path):
    W, H = 1920, 1080
    img = draw_soft_background(W, H, PALETTE["cream"])
    d = ImageDraw.Draw(img)

    # left: badge cluster
    draw_m_badge(d, int(W * 0.19), int(H * 0.40), 110)
    # small satellite dots echoing jewellery/hijab pins
    for (cx, cy, r, color) in [
        (int(W * 0.33), int(H * 0.22), 15, "#717b66"),
        (int(W * 0.34), int(H * 0.62), 12, "#c59d7e"),
        (int(W * 0.28), int(H * 0.78), 9, "#515b49"),
        (int(W * 0.10), int(H * 0.68), 10, "#a8ad94"),
    ]:
        col = tuple(int(color[i : i + 2], 16) for i in (1, 3, 5))
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=col)

    # right: app name + tagline
    title_font = find_font(126)
    tag_font = find_font(60)
    sub_font = find_font(39)

    ink = tuple(int(PALETTE["ink"][i : i + 2], 16) for i in (1, 3, 5))
    olive = tuple(int(PALETTE["olive"][i : i + 2], 16) for i in (1, 3, 5))
    brown = tuple(int(PALETTE["brown"][i : i + 2], 16) for i in (1, 3, 5))

    tx = int(W * 0.42)
    tw, th, ox, oy = text_size(d, APP_NAME, title_font)
    d.text((tx, int(H * 0.26) - oy), APP_NAME, font=title_font, fill=ink)
    sw, sh, sx, sy = text_size(d, TAGLINE, tag_font)
    d.text((tx, int(H * 0.26) + th + 18 - sy), TAGLINE, font=tag_font, fill=olive)

    tech = "Flask  ·  Vue  ·  SQLite  ·  ILMU vision"
    w2, h2, x2, y2 = text_size(d, tech, sub_font)
    d.text((tx, int(H * 0.26) + th + 18 + sh + 26 - y2), tech, font=sub_font, fill=brown)

    img.save(path, "PNG")
    print(f"wrote {path} ({W}x{H})")


def make_wide_banner(path):
    W, H = 2560, 320
    img = draw_soft_background(W, H, PALETTE["cream2"])
    d = ImageDraw.Draw(img)

    draw_m_badge(d, int(H * 0.42), int(H * 0.55), 88)

    title_font = find_font(96)
    tag_font = find_font(48)
    ink = tuple(int(PALETTE["ink"][i : i + 2], 16) for i in (1, 3, 5))
    olive = tuple(int(PALETTE["olive"][i : i + 2], 16) for i in (1, 3, 5))

    tx = int(H * 1.15)
    tw, th, ox, oy = text_size(d, APP_NAME, title_font)
    d.text((tx, int(H * 0.24) - oy), APP_NAME, font=title_font, fill=ink)
    sw, sh, sx, sy = text_size(d, TAGLINE, tag_font)
    d.text((tx, int(H * 0.24) + th + 12 - sy), TAGLINE, font=tag_font, fill=olive)

    # right side: small tech chips
    sub_font = find_font(28)
    brown = tuple(int(PALETTE["brown"][i : i + 2], 16) for i in (1, 3, 5))
    chips = ["Flask", "Vue", "SQLite", "ILMU vision"]
    chip_h = 52
    chip_y = int(H * 0.55)
    x = W - 40
    for label in reversed(chips):
        w2, h2, x2, y2 = text_size(d, label, sub_font)
        chip_w = w2 + 36
        chip_fill = (255, 250, 245)
        chip_edge = tuple(int(PALETTE["olive3"][i : i + 2], 16) for i in (1, 3, 5))
        d.rounded_rectangle(
            [x - chip_w, chip_y, x, chip_y + chip_h],
            radius=26,
            fill=chip_fill,
            outline=chip_edge,
            width=2,
        )
        d.text((x - chip_w + 18, chip_y + (chip_h - h2) / 2 - y2), label, font=sub_font, fill=brown)
        x -= chip_w + 18

    img.save(path, "PNG")
    print(f"wrote {path} ({W}x{H})")


if __name__ == "__main__":
    import os

    out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs", "assets")
    os.makedirs(out_dir, exist_ok=True)
    make_social_preview(os.path.join(out_dir, "social-preview.png"))
    make_wide_banner(os.path.join(out_dir, "banner.png"))
