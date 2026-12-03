#!/usr/bin/env python3
"""分析上屏原图主体的色块分布，输出可直接写进下屏提示词的映射表。

用法:
    python3 analyze_palette.py <top.png> [--json out.json]
                              [--bbox "x0,y0,x1,y1"] [--grid 3]

输出:
    1. 主体包围盒的宽高与长宽比、重心所在格位、延展方向
    2. 3×3 网格内每格的主色 / 次色及其占主体面积的比例
    3. 按「底色 + 点缀色」组合给出的单份食物候选

说明:
    - 背景色取图片四边框的中位色，与背景差异超阈值的像素视为主体
    - 颜色名用于提示词，不是精确色值；提示词里写「橘」「奶白」，不写 RGB
"""
import argparse
import json
import sys
from collections import Counter

try:
    from PIL import Image
except ImportError:
    sys.exit("需要 Pillow：pip3 install pillow")

CELLS = ["左上", "上中", "右上", "左中", "正中", "右中", "左下", "下中", "右下"]

# 底色 + 点缀色 → 单份家常食物（必须是现实里本来就有的一整份）
FOOD_MAP = {
    ("白", "橘"): ["单面煎蛋（铁锅/平底锅，蛋黄对橘斑）", "荷包蛋配少量番茄酱"],
    ("白", "黄"): ["单面煎蛋", "奶白豆腐蒸蛋"],
    ("白", "黑"): ["嫩豆腐淋酱油（酱油渍对深斑）", "白粥配咸菜"],
    ("白", "棕"): ["嫩豆腐淋酱油", "白切馒头配豆沙"],
    ("米白", "黄"): ["白米饭拌玉米粒", "鸡蛋羹"],
    ("米白", "棕"): ["白米饭拌杂粮", "蛋炒饭"],
    ("米白", "黑"): ["米饭配梅干菜", "白粥配皮蛋"],
    ("橘", "白"): ["南瓜浓汤", "糖心煎蛋"],
    ("黄", "棕"): ["蛋饼（焦斑对暗斑）", "焦糖布丁"],
    ("棕", "黄"): ["烤吐司配黄油", "拿铁"],
    ("棕", "黑"): ["烤吐司（焦面对深斑）", "卤蛋"],
    ("灰白", "黑"): ["手擀面配海苔丝", "荞麦面"],
    ("灰", "白"): ["手擀面", "白吉馍"],
    ("白", "灰"): ["嫩豆腐", "馒头"],
}
DEFAULT_FOOD = ["单面煎蛋", "嫩豆腐淋酱油", "白米饭拌杂粮", "蛋饼"]


def color_name(r, g, b):
    """把 RGB 粗分到提示词可用的颜色名。

    阈值刻意偏宽容：室内暖光下白毛的饱和度常在 0.15–0.25，
    若按 0.10 判定会被误报成「橘」，导致下屏选错食物。
    """
    mx, mn = max(r, g, b), min(r, g, b)
    v = mx / 255.0
    s = 0 if mx == 0 else (mx - mn) / mx
    if s < 0.13:
        if v > 0.84:
            return "白"
        if v > 0.66:
            return "米白"
        if v > 0.38:
            return "灰"
        return "黑"
    # 低饱和区（0.13–0.36）：灰褐色的毛、暖白毛都落在这里。
    # 直接按色相分会把灰虎斑判成「橘」，必须先按明度定性。
    if s < 0.36:
        if v > 0.86:
            return "白"
        if v > 0.68:
            return "米白"
        if v > 0.42:
            return "灰"
        return "棕" if v > 0.24 else "黑"
    # 色相
    if mx == r:
        h = (60 * ((g - b) / (mx - mn))) % 360
    elif mx == g:
        h = 60 * ((b - r) / (mx - mn) + 2)
    else:
        h = 60 * ((r - g) / (mx - mn) + 4)
    if h < 18 or h >= 340:
        return "橘"
    if h < 42:
        return "橘" if v > 0.55 else "棕"
    if h < 68:
        return "黄" if v > 0.5 else "棕"
    if h < 160:
        return "绿"
    if h < 205:
        return "青"
    if h < 268:
        return "蓝"
    if h < 330:
        return "紫"
    return "粉"


# 合并同名族：米白与白在提示词里都写「奶白/白」，分开统计会互相稀释
MERGE = {"米白": "白"}


def load_small(path, max_side=360):
    im = Image.open(path)
    im.load()
    im = im.convert("RGB")
    w, h = im.size
    if max(w, h) > max_side:
        s = max_side / max(w, h)
        im = im.resize((max(1, int(w * s)), max(1, int(h * s))), Image.NEAREST)
    return im


def border_color(im, band=4):
    w, h = im.size
    px = im.load()
    samples = []
    for x in range(0, w, max(1, w // 40)):
        for y in list(range(band)) + list(range(h - band, h)):
            samples.append(px[x, y])
    for y in range(0, h, max(1, h // 40)):
        for x in list(range(band)) + list(range(w - band, w)):
            samples.append(px[x, y])
    rs = sorted(s[0] for s in samples)
    gs = sorted(s[1] for s in samples)
    bs = sorted(s[2] for s in samples)
    m = len(rs) // 2
    return rs[m], gs[m], bs[m]


def otsu(vals, vmax=442):
    """一维 Otsu，返回平台区中点。

    背景与主体色彩差距很大时，类间方差会在一段区间内并列最大；
    取第一个 t 会把阈值压到噪点区，因此取并列最大区间的中点。
    """
    hist = [0] * (vmax + 1)
    for v in vals:
        hist[min(vmax, int(v))] += 1
    n = len(vals)
    total_sum = sum(i * c for i, c in enumerate(hist))
    w0 = s0 = 0.0
    scores = []
    for t in range(1, vmax):
        w0 += hist[t]
        s0 += t * hist[t]
        w1 = n - w0
        if w0 == 0 or w1 == 0:
            scores.append((t, -1.0))
            continue
        m0 = s0 / w0
        m1 = (total_sum - s0) / w1
        scores.append((t, w0 * w1 * (m0 - m1) ** 2))
    best = max(s for _, s in scores)
    if best <= 0:
        return 1.0
    plateau = [t for t, s in scores if s >= best * 0.95]
    return float(sum(plateau) / len(plateau)) if plateau else 1.0


def largest_components(mask, w, h, keep_ratio=0.15):
    """4 邻接连通域，保留面积 ≥ 最大域 keep_ratio 的部分，去掉背景碎块。"""
    from collections import deque

    seen = bytearray(w * h)
    comps = []
    for start in range(w * h):
        if not mask[start] or seen[start]:
            continue
        q = deque([start])
        seen[start] = 1
        comp = []
        while q:
            i = q.popleft()
            comp.append(i)
            x, y = i % w, i // w
            for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                if 0 <= nx < w and 0 <= ny < h:
                    j = ny * w + nx
                    if mask[j] and not seen[j]:
                        seen[j] = 1
                        q.append(j)
        comps.append(comp)
    if not comps:
        return []
    biggest = max(len(c) for c in comps)
    return [c for c in comps if len(c) >= max(1, int(biggest * keep_ratio))]


def subject_mask(im, bbox=None):
    """返回 (主体像素 (x, y, 颜色名), 阈值)。

    未给 bbox 时按背景色差 + 连通域自动找主体；
    给了 bbox 就只取框内像素——白猫趴白床单这类「主体与背景同色」的画面，
    自动分割必然失败，此时人工框比算法可靠。
    """
    w, h = im.size
    px = im.load()
    pix = [px[x, y] for y in range(h) for x in range(w)]

    if bbox:
        x0, y0, x1, y1 = bbox
        keep = [y * w + x for y in range(max(0, y0), min(h, y1 + 1))
                for x in range(max(0, x0), min(w, x1 + 1))]
        chosen = 0.0
    else:
        br, bg_, bb = border_color(im)
        dists = [((r - br) ** 2 + (g - bg_) ** 2 + (b - bb) ** 2) ** 0.5 for (r, g, b) in pix]

        chosen = float(otsu(dists))
        cov = sum(1 for d in dists if d > chosen) / len(dists)
        # 覆盖率夹紧：主体一般占 5%–60%，越界时二分把阈值拉回区间内
        if cov < 0.05 or cov > 0.60:
            target = 0.05 if cov < 0.05 else 0.60
            lo, hi = 1.0, max(2.0, max(dists))
            for _ in range(28):
                mid = (lo + hi) / 2.0
                c = sum(1 for d in dists if d > mid) / len(dists)
                if c > target:
                    lo = mid
                else:
                    hi = mid
            chosen = lo if cov < 0.05 else hi

        mask = [d > chosen for d in dists]
        comps = largest_components(mask, w, h)
        keep = sorted({i for c in comps for i in c})
        if not keep:
            return [], chosen

        # 向内腐蚀 2px，去掉主体边缘与背景混色的「蓝边 / 脏边」
        keep_set = set(keep)
        for _ in range(2):
            if len(keep) < 400:
                break
            pruned = []
            for i in keep:
                x, y = i % w, i // w
                if (x > 0 and (i - 1) in keep_set and x < w - 1 and (i + 1) in keep_set
                        and y > 0 and (i - w) in keep_set and y < h - 1 and (i + w) in keep_set):
                    pruned.append(i)
            if len(pruned) < 200:
                break
            keep = pruned
            keep_set = set(keep)

    # 以主体高光（p95）为白点做一次白平衡 + 亮度归一：
    # 欠曝的白猫若不归一，会整片落到灰/棕与蓝青边里，选错食物
    est = []
    for ch in range(3):
        arr = sorted(pix[i][ch] for i in keep)
        est.append(max(20, arr[int(len(arr) * 0.95)]))
    gains = [min(1.45, max(0.70, 235.0 / e)) for e in est]

    hits = []
    for i in keep:
        r, g, b = pix[i]
        nr = min(255, int(r * gains[0]))
        ng = min(255, int(g * gains[1]))
        nb = min(255, int(b * gains[2]))
        name = color_name(nr, ng, nb)
        hits.append((i % w, i // w, MERGE.get(name, name)))
    return hits, chosen


def bbox_of(hits, w, h):
    xs = sorted(p[0] for p in hits)
    ys = sorted(p[1] for p in hits)
    n = len(xs)
    lo, hi = int(n * 0.02), max(int(n * 0.98), int(n * 0.02) + 1)
    x0, x1 = xs[lo], xs[min(hi, n - 1)]
    y0, y1 = ys[lo], ys[min(hi, n - 1)]
    return max(0, x0), max(0, y0), min(w - 1, x1), min(h - 1, y1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("image")
    ap.add_argument("--grid", type=int, default=3)
    ap.add_argument("--bbox", default=None,
                    help='"x0,y0,x1,y1"，传比例(0–1)或像素；主体与背景同色时手工框选')
    ap.add_argument("--json", default=None, help="把结构结果写到该 json 路径")
    a = ap.parse_args()

    try:
        im = load_small(a.image)
    except FileNotFoundError:
        sys.exit(f"读不到图片：{a.image}")
    except Exception as exc:
        sys.exit(f"图片无法解析：{exc}")
    w, h = im.size

    box = None
    if a.bbox:
        try:
            vals = [float(v) for v in a.bbox.split(",")]
            if len(vals) != 4:
                raise ValueError
        except ValueError:
            sys.exit('--bbox 需形如 "x0,y0,x1,y1"，可传比例 0–1 或分析尺度像素')
        if all(v <= 1.0 for v in vals):
            x0, y0, x1, y1 = (int(vals[0] * w), int(vals[1] * h),
                              int(vals[2] * w), int(vals[3] * h))
        else:
            x0, y0, x1, y1 = (int(v) for v in vals)
        box = (x0, y0, x1, y1)

    hits, th = subject_mask(im, box)
    if not hits:
        sys.exit("未检测到主体：请用 --bbox 手工指定主体框")
    if box is None:
        x0, y0, x1, y1 = bbox_of(hits, w, h)

    bw, bh = max(1, x1 - x0), max(1, y1 - y0)
    in_box = [p for p in hits if x0 <= p[0] <= x1 and y0 <= p[1] <= y1]
    if not in_box:
        sys.exit("包围盒内无主体像素，检查 --bbox")

    g = a.grid
    cell_counts = [[{} for _ in range(g)] for _ in range(g)]
    cell_totals = [[0] * g for _ in range(g)]
    for x, y, name in in_box:
        cy = min(g - 1, int((y - y0) * g / bh))
        cx = min(g - 1, int((x - x0) * g / bw))
        cell_counts[cy][cx][name] = cell_counts[cy][cx].get(name, 0) + 1
        cell_totals[cy][cx] += 1

    total = len(in_box)
    global_counts = Counter(p[2] for p in in_box)
    rows = []
    for cy in range(g):
        for cx in range(g):
            d = cell_counts[cy][cx]
            if not d:
                continue
            ranked = sorted(d.items(), key=lambda kv: -kv[1])
            ct = cell_totals[cy][cx]
            second = ranked[1] if len(ranked) > 1 else None
            rows.append({
                "cell": cy * g + cx + 1,
                "pos": CELLS[cy * g + cx] if g == 3 else f"格{cy * g + cx + 1}",
                "color": ranked[0][0],
                "share": round(ranked[0][1] * 100.0 / ct, 1),
                "second": second[0] if second else None,
                "second_share": round(second[1] * 100.0 / ct, 1) if second else 0.0,
                "cell_share": round(ct * 100.0 / total, 1),
            })

    cx_px = sum(p[0] for p in in_box) / total
    cy_px = sum(p[1] for p in in_box) / total
    centroid_cell = (min(g - 1, int((cy_px - y0) * g / bh)) * g
                     + min(g - 1, int((cx_px - x0) * g / bw)) + 1)

    ratio = bw / bh
    if ratio >= 1.35:
        direction = "横向延展（长椭圆）"
    elif ratio <= 0.78:
        direction = "竖向延展（竖椭圆）"
    else:
        direction = "团块（近圆）"

    ranked_all = global_counts.most_common()
    main_c = ranked_all[0][0]
    main_share = round(ranked_all[0][1] * 100.0 / total, 1)
    # 灰、浅灰多半是同一主体的暗部，不作为「点缀色」推荐
    accent_pairs = [(c, round(n * 100.0 / total, 1)) for c, n in ranked_all[1:]
                    if c != main_c and c != "灰" and n * 100.0 / total >= 6.0]
    accent = accent_pairs[0][0] if accent_pairs else None
    foods = FOOD_MAP.get((main_c, accent)) or FOOD_MAP.get((accent, main_c)) or DEFAULT_FOOD

    print("# 上屏主体色块映射")
    print(f"包围盒 {bw}×{bh}px  长宽比 {ratio:.2f}  → {direction}")
    print(f"底色 {main_c} {main_share}%  重心格位 {centroid_cell}"
          + (f"  点缀 {accent}" if accent else ""))
    print()
    print("| 格位 | 格内主色 | 格内占比 | 次色 | 次色占比 | 该格占主体 |")
    print("| --- | --- | --- | --- | --- | --- |")
    for r in sorted(rows, key=lambda x: -x["cell_share"]):
        print(f"| {r['cell']} {r['pos']} | {r['color']} | {r['share']}% | "
              f"{r['second'] or '-'} | {r['second_share']}% | {r['cell_share']}% |")
    print()
    print("可直接替换进提示词的片段：")
    print(f"- 底色：{main_c}，约占主体 {main_share}%")
    if accent_pairs:
        for c, sh in accent_pairs[:2]:
            cells = [r["pos"] for r in rows if r["color"] == c or r["second"] == c]
            where = "、".join(dict.fromkeys(cells)) or "中部"
            print(f"- 色块：{c}，位于{where}，约占主体 {sh}%")
    else:
        print("- 色块：无第二色，选纯色食物（白粥 / 嫩豆腐 / 白馒头）")
    print(f"- 轮廓：{direction}，长宽比 {ratio:.2f}，重心在{CELLS[centroid_cell - 1]}")
    print()
    print("建议食物（单份、家常、自带色块）：")
    for f in foods:
        print(f"- {f}")

    payload = {
        "bbox": [x0, y0, x1, y1],
        "bbox_size": [bw, bh],
        "aspect_ratio": round(ratio, 2),
        "direction": direction,
        "centroid_cell": centroid_cell,
        "grid": g,
        "cells": rows,
        "main_color": main_c,
        "main_share": main_share,
        "accent_color": accent,
        "accent_pairs": accent_pairs[:2],
        "food_candidates": foods,
        "threshold": th,
    }
    if a.json:
        with open(a.json, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2)
        print(f"\nJSON → {a.json}")


if __name__ == "__main__":
    main()
