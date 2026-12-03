#!/usr/bin/env python3
"""把上屏原图与下屏食物实拍拼成「上下分屏·食物巧合对照」成图。

用法:
    python3 compose_split.py <out.png> <top.png> <bottom.png>
                             [--aspect 3:4] [--width 1290] [--top 0.54]
                             [--top-anchor center] [--bottom-anchor center]
                             [--grid]

参数:
    out             输出路径（.png / .jpg）
    top             上屏图（用户原始输入；本脚本只缩放裁切，不重绘、不调色）
    bottom          下屏图（生成的食物实拍）
    --aspect        画布比例，"3:4" / "4:5" / "1:1" / "9:16"，默认 3:4
    --width         画布宽度像素，默认 1290
    --top           上屏占比 0.35–0.65，默认 0.54
    --top-anchor    上屏裁切锚点 top/center/bottom，默认 center
    --bottom-anchor 下屏裁切锚点 top/center/bottom，默认 center
    --grid          验收用：在上屏叠 3×3 网格与格位编号，不要用于交付

行为:
    - 两屏同宽、满幅铺满，无边框、无分隔线、无阴影（贴合视觉基准）
    - cover 逻辑等比放大后居中裁切，不拉伸变形
    - 上屏不做任何颜色与清晰度处理
"""
import argparse
import sys

try:
    from PIL import Image, ImageDraw
except ImportError:
    sys.exit("需要 Pillow：pip3 install pillow")

ANCHORS = {"top": 0.0, "center": 0.5, "bottom": 1.0}


def cover(im, w, h, anchor):
    src_w, src_h = im.size
    if src_w == 0 or src_h == 0:
        raise ValueError("空图")
    scale = max(w / src_w, h / src_h)
    nw, nh = max(w, int(round(src_w * scale))), max(h, int(round(src_h * scale)))
    im = im.resize((nw, nh), Image.LANCZOS)
    left = (nw - w) // 2
    top = int(round((nh - h) * ANCHORS.get(anchor, 0.5)))
    return im.crop((left, top, left + w, top + h))


def draw_grid(im):
    d = ImageDraw.Draw(im)
    w, h = im.size
    line = max(1, w // 400)
    for i in (1, 2):
        x = int(w * i / 3)
        y = int(h * i / 3)
        d.line([(x, 0), (x, h)], fill=(255, 40, 40), width=line)
        d.line([(0, y), (w, y)], fill=(255, 40, 40), width=line)
    for n in range(9):
        cx = int(w * ((n % 3) + 0.5) / 3)
        cy = int(h * ((n // 3) + 0.5) / 3)
        d.text((cx - 4, cy - 6), str(n + 1), fill=(255, 255, 0))
    return im


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("top")
    ap.add_argument("bottom")
    ap.add_argument("--aspect", default="3:4")
    ap.add_argument("--width", type=int, default=1290)
    ap.add_argument("--top", dest="top_ratio", type=float, default=0.54)
    ap.add_argument("--top-anchor", default="center")
    ap.add_argument("--bottom-anchor", default="center")
    ap.add_argument("--grid", action="store_true")
    a = ap.parse_args()

    if not (0.35 <= a.top_ratio <= 0.65):
        sys.exit("--top 需在 0.35–0.65 之间")
    try:
        aw, ah = (float(x) for x in a.aspect.split(":"))
    except ValueError:
        sys.exit('--aspect 需形如 "3:4"')

    W = a.width
    H = int(round(W * ah / aw))
    top_h = int(round(H * a.top_ratio))
    bot_h = H - top_h

    try:
        ti = Image.open(a.top)
        ti.load()
        bi = Image.open(a.bottom)
        bi.load()
    except Exception as exc:
        sys.exit(f"读图失败: {exc}")

    ti = cover(ti.convert("RGB"), W, top_h, a.top_anchor)
    bi = cover(bi.convert("RGB"), W, bot_h, a.bottom_anchor)

    canvas = Image.new("RGB", (W, H), (255, 255, 255))
    canvas.paste(ti, (0, 0))
    canvas.paste(bi, (0, top_h))

    if a.grid:
        top_box = canvas.crop((0, 0, W, top_h))
        canvas.paste(draw_grid(top_box), (0, 0))

    if a.out.lower().endswith((".jpg", ".jpeg")):
        canvas.save(a.out, "JPEG", quality=93)
    else:
        canvas.save(a.out, "PNG")
    print(f"OK {a.out} {W}x{H} top={top_h} bottom={bot_h}")


if __name__ == "__main__":
    main()
