"""OG 이미지(1200x630) 생성. 수치는 넣지 않는다(금방 낡음)."""
from PIL import Image, ImageDraw, ImageFont
S = 2
W, H = 1200 * S, 630 * S
F = "C:/Windows/Fonts/NotoSansKR-VF.ttf"
def font(px, w):
    f = ImageFont.truetype(F, px * S)
    try: f.set_variation_by_axes([w])
    except Exception: pass
    return f
im = Image.new("RGB", (W, H), (11, 14, 19)); d = ImageDraw.Draw(im)
for x in range(0, W, 28 * S):  # 옅은 격자
    d.line([(x, 0), (x, H)], fill=(18, 22, 29))
for y in range(0, H, 28 * S):
    d.line([(0, y), (W, y)], fill=(18, 22, 29))
d.text((80 * S, 120 * S), "WATCH SERIES", font=font(26, 600), fill=(255, 90, 54))
d.text((76 * S, 170 * S), "Hacking워치", font=font(120, 800), fill=(232, 236, 242))
d.rectangle([80 * S, 345 * S, 180 * S, 352 * S], fill=(255, 90, 54))
d.text((80 * S, 380 * S), "대한민국 금융권 해킹·정보유출 사고 현황판", font=font(44, 500), fill=(167, 176, 191))
d.text((80 * S, 530 * S), "databrew", font=font(30, 800), fill=(232, 236, 242))
d.text((250 * S, 534 * S), "hacking.databrew.co.kr", font=font(24, 400), fill=(115, 125, 142))
# 자물쇠 아이콘
cx, cy = 1010 * S, 300 * S
d.arc([cx - 90 * S, cy - 170 * S, cx + 90 * S, cy + 10 * S], 180, 360, fill=(255, 90, 54), width=26 * S)
d.rounded_rectangle([cx - 130 * S, cy - 40 * S, cx + 130 * S, cy + 160 * S], radius=22 * S, fill=(255, 90, 54))
d.ellipse([cx - 22 * S, cy + 30 * S, cx + 22 * S, cy + 74 * S], fill=(11, 14, 19))
d.rectangle([cx - 9 * S, cy + 60 * S, cx + 9 * S, cy + 115 * S], fill=(11, 14, 19))
im.resize((1200, 630), Image.LANCZOS).save("site/og.png", optimize=True)
print("ok")
