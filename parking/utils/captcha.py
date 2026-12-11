"""图片验证码生成（Pillow 绘制，无需外部字体或网络）。"""
import io
import random

from PIL import Image, ImageDraw, ImageFilter, ImageFont

# 去掉易混淆字符（0/O、1/I/L）
CHARS = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"
CODE_LENGTH = 4
IMAGE_SIZE = (120, 40)


def _font(size=26):
    for name in ("arialbd.ttf", "arial.ttf", "consola.ttf", "simhei.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except Exception:
            continue
    try:
        return ImageFont.load_default(size=size)
    except Exception:  # pragma: no cover - 极老版本 Pillow
        return ImageFont.load_default()


def generate_code(length=CODE_LENGTH):
    return "".join(random.choice(CHARS) for _ in range(length))


def render(code):
    """把验证码绘制成 PNG 字节流。"""
    width, height = IMAGE_SIZE
    image = Image.new("RGB", IMAGE_SIZE, (247, 249, 252))
    draw = ImageDraw.Draw(image)

    # 背景噪点
    for _ in range(140):
        draw.point(
            (random.randint(0, width - 1), random.randint(0, height - 1)),
            fill=(random.randint(160, 210), random.randint(160, 210), random.randint(180, 225)),
        )
    # 干扰线
    for _ in range(4):
        draw.line(
            [
                (random.randint(0, width // 3), random.randint(0, height)),
                (random.randint(width * 2 // 3, width), random.randint(0, height)),
            ],
            fill=(random.randint(120, 180), random.randint(140, 190), random.randint(120, 190)),
            width=1,
        )

    font = _font(27)
    step = width // (len(code) + 1)
    for index, char in enumerate(code):
        color = (random.randint(20, 90), random.randint(40, 110), random.randint(60, 150))
        x = step * (index + 1) - 10 + random.randint(-3, 3)
        y = random.randint(-4, 4)
        draw.text((x, y), char, font=font, fill=color)

    image = image.filter(ImageFilter.SMOOTH)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()