#!/usr/bin/env python3
"""生成二楼黑白补印 SVG（单文件、可断网打开、自带打印所需内容）。

数据来源全部为经审定的公开资料：
- materials/floor-2-closed.svg      更正版二楼图（release_lib 只取 data-approval=public）
- materials/plans.json              公开地点（visible 过滤）与公开标记线稿
- materials/mono-print-sheets.json  随题黑白制图截面：共用段、上跨范围、纸面核对位置

黑白线型（图例与图中画法保持一致）：
- 普通路线：黑色实线
- 无阶路线：黑色虚线
- 共用段：实线与虚线在原中心线两侧平行绘制（偏移 ±3.5，笔画外沿 ≤±5 图纸单位）
- 上跨处：在上的无阶虚线自白底黑框桥面板跨越普通竖线（实线在板边中断），旁注“不可转线”
- 两条路线末端各有实心箭头指向本路线获准出口

仅使用 Python 标准库。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from release_lib import parse_svg_public, public_rooms  # noqa: E402

MATERIALS = ROOT / "materials"
OUT_DIR = ROOT / "public" / "print"
OUT_FILE = OUT_DIR / "floor-2-mono.svg"

INK = "#111"
PAPER = "#fff"
FONT = "WenQuanYi Zen Hei,Noto Sans CJK SC,sans-serif"
# 路线在原中心线两侧的最大偏移（图纸单位，题目允许 5）。
# 取 3.5：笔画外沿恰好落在中心线 ±5.0；小图框 150dpi 下两线间保留约 4 单位白缝。
OFFSET = 3.5
ROUTE_SW = 3.0
MARK_SW = 1.6
ROOM_R = 2.8
DASH = "9 6"
NOTE_FS = 10.0
LABEL_FS = 9.5


def load_inputs():
    svg = parse_svg_public(MATERIALS / "floor-2-closed.svg")
    plans = json.loads((MATERIALS / "plans.json").read_text(encoding="utf-8"))
    sheets = json.loads((MATERIALS / "mono-print-sheets.json").read_text(encoding="utf-8"))
    entry = plans["replacement"]
    return svg, entry, sheets, plans["shared"]


def route_by_id(parsed, rid: str) -> list[list[int]]:
    for r in parsed.routes:
        if r["id"] == rid:
            return r["points"]
    raise SystemExit(f"黑白图生成失败：公开路线 {rid} 不存在（审定过滤异常）")


def contains(points, a, b) -> bool:
    return any(points[i] == a and points[i + 1] == b for i in range(len(points) - 1))


def build_svg() -> tuple[str, dict]:
    svg_pub, entry, sheets, shared_shapes = load_inputs()
    walk = route_by_id(svg_pub, "detour")        # 普通路线中心线
    step = route_by_id(svg_pub, "backup")        # 无阶路线中心线
    exits = svg_pub.exits
    rooms = public_rooms(entry)
    marks = entry["symbols_at"]

    (sx1, sy1), (sx2, sy2) = sheets["shared"]["from"], sheets["shared"]["to"]
    assert (sx1, sy1) == (138, 164) and (sx2, sy2) == (300, 164)
    ox, oy, ow, oh = sheets["overpass"]["box"]
    assert (ox, oy, ow, oh) == (438, 124, 24, 24)
    assert sheets["overpass"]["upperRoute"] in ("detour", "backup")

    # 中心线几何自检：两条公开路线必须确实共用 138,164 -> 300,164。
    assert contains(walk, [sx1, sy1], [sx2, sy2]), "普通路线缺少共用段中心线"
    assert contains(step, [sx1, sy1], [sx2, sy2]), "无阶路线缺少共用段中心线"

    el: list[str] = []

    # ---- 公开标记：40 个线稿编号进 defs，104 处用 use 引用，控制体积 ----
    used_keys = sorted({str(k) for _x, _y, k in marks}, key=int)
    el.append("<defs>")
    for key in used_keys:
        shape = shared_shapes[key]
        p = " ".join(f"{x},{y}" for x, y in shape)
        el.append(f'<polyline id="m{key}" points="{p}"/>')
    el.append("</defs>")

    # ---- 纸面与边框 ------------------------------------------------------
    el.append(f'<rect width="640" height="300" fill="{PAPER}"/>')
    el.append(f'<rect x="0.5" y="0.5" width="639" height="299" fill="none" '
              f'stroke="{INK}" stroke-width="1"/>')

    # ---- 公开地点点位（不印名称，名称不属于公开数据契约） ---------------
    el.append(f'<g fill="{INK}" opacity="0.5">')
    for _key, _name, x, y in rooms:
        el.append(f'<circle cx="{x}" cy="{y}" r="{ROOM_R}"/>')
    el.append("</g>")

    # ---- 公开标记线稿（本图命名空间的共用线稿） -------------------------
    el.append(f'<g fill="none" stroke="{INK}" stroke-width="{MARK_SW}" '
              'stroke-linecap="round" stroke-linejoin="round" opacity="0.85">')
    for x, y, key in marks:
        el.append(f'<use href="#m{key}" x="{x}" y="{y}"/>')
    el.append("</g>")

    # ---- 路线：共用段之前 / 共用段 / 分岔之后 ---------------------------
    # 普通（实线）：入口(25,90) -> (138,90) -> 共用段上侧 (138,161.8)
    el.append(
        f'<path d="M25,90H138V{sy1 - OFFSET}" fill="none" stroke="{INK}" '
        f'stroke-width="{ROUTE_SW}" stroke-linecap="round" stroke-linejoin="round"/>'
    )
    # 无阶（虚线）：入口(25,210) -> (96,210) -> (96,166.2) -> (138,166.2)
    el.append(
        f'<path d="M25,210H96V{sy1 + OFFSET}H138" fill="none" stroke="{INK}" '
        f'stroke-width="{ROUTE_SW}" stroke-dasharray="{DASH}"/>'
    )
    # 共用段：两条路线都可走 —— 实线（普通）与虚线（无阶）平行，均在中心线 ±5 内。
    el.append(f'<line x1="{sx1}" y1="{sy1 - OFFSET}" x2="{sx2}" y2="{sy1 - OFFSET}" '
              f'stroke="{INK}" stroke-width="{ROUTE_SW}" stroke-linecap="round"/>')
    el.append(f'<line x1="{sx1}" y1="{sy1 + OFFSET}" x2="{sx2}" y2="{sy1 + OFFSET}" '
              f'stroke="{INK}" stroke-width="{ROUTE_SW}" stroke-dasharray="{DASH}"/>')

    # ---- 分岔之后 --------------------------------------------------------
    # 普通路线（实线，在下穿过上跨步道）：300 处回到中心线，沿 450,164 -> 450,110 -> 565,110
    el.append(
        f'<path d="M300,{sy1 - OFFSET}L300,164H450V110H565" fill="none" stroke="{INK}" '
        f'stroke-width="{ROUTE_SW}" stroke-linecap="round" stroke-linejoin="round"/>'
    )
    # 无阶路线（虚线，在上跨越）：桥壳范围 [438,462] 内先断开，桥壳上重绘。
    el.append(
        f'<path d="M300,{sy1 + OFFSET}L300,164V136H{ox}" fill="none" stroke="{INK}" '
        f'stroke-width="{ROUTE_SW}" stroke-dasharray="{DASH}"/>'
    )
    el.append(
        f'<path d="M{ox + ow},136H480V252H565" fill="none" stroke="{INK}" '
        f'stroke-width="{ROUTE_SW}" stroke-dasharray="{DASH}"/>'
    )
    # 桥面：白底黑框的桥面板盖住下方普通竖线（实线在板边明确中断），
    # 虚线自桥面内通过——标准上跨画法，缩印后也不会被认成可转向路口。
    el.append(f'<rect x="{ox}" y="132" width="{ow}" height="8" fill="{PAPER}" '
              f'stroke="{INK}" stroke-width="0.9"/>')
    el.append(f'<line x1="{ox}" y1="136" x2="{ox + ow}" y2="136" stroke="{INK}" '
              f'stroke-width="{ROUTE_SW}" stroke-dasharray="{DASH}"/>')
    # 不透明白底标注框：标记网格密集，白框保证缩印后“不可转线”仍可读。
    el.append('<rect x="418" y="186" width="60" height="17" fill="' + PAPER +
              f'" stroke="{INK}" stroke-width="0.8"/>')
    el.append(
        f'<text x="448" y="{186 + 12.2}" font-size="{NOTE_FS}" font-weight="700" '
        f'text-anchor="middle" fill="{INK}">不可转线</text>'
    )

    # ---- 终点箭头：各指向本路线出口（两翼半宽 5，整体仍在中心线 ±5 内） -
    for x, y, rid in ((565, 110, "detour"), (565, 252, "backup")):
        el.append(f'<path d="M{x},{y}l-13,-5l0,10Z" fill="{INK}"/>')

    # ---- 入口注记（两条路线各自的西侧起点） -----------------------------
    el.append(f'<text x="22" y="84" font-size="{LABEL_FS}" text-anchor="end" fill="{INK}" '
              f'stroke="{PAPER}" stroke-width="2.2" paint-order="stroke">入口</text>')
    el.append(f'<text x="22" y="204" font-size="{LABEL_FS}" text-anchor="end" fill="{INK}" '
              f'stroke="{PAPER}" stroke-width="2.2" paint-order="stroke">入口</text>')

    # ---- 出口：与公开图同名同位置（黑色实心圆） -------------------------
    for e in exits:
        el.append(f'<circle cx="{e["x"]}" cy="{e["y"]}" r="5.5" fill="{INK}"/>')
    exit_labels = [
        ("西口", 40, 78, "start"),
        ("改走东口", 632, 98, "end"),
        ("东侧无阶出口", 632, 240, "end"),
    ]
    for name, x, y, anchor in exit_labels:
        el.append(f'<text x="{x}" y="{y}" font-size="{LABEL_FS}" font-weight="700" '
                  f'text-anchor="{anchor}" fill="{INK}" stroke="{PAPER}" '
                  f'stroke-width="2.4" paint-order="stroke">{name}</text>')

    # ---- 顶部标题（楼层识别）与图例（画法与图中一致） -------------------
    el.append(f'<text x="8" y="16" font-size="12.5" font-weight="700" fill="{INK}">'
              "二楼黑白疏散图 · 2F</text>")
    lx = 152
    cy = 12

    def solid(x1, x2, w=ROUTE_SW):
        return (f'<line x1="{x1}" y1="{cy}" x2="{x2}" y2="{cy}" stroke="{INK}" '
                f'stroke-width="{w}" stroke-linecap="round"/>')

    def dashed(x1, x2, w=ROUTE_SW):
        return (f'<line x1="{x1}" y1="{cy}" x2="{x2}" y2="{cy}" stroke="{INK}" '
                f'stroke-width="{w}" stroke-dasharray="{DASH}"/>')

    samples: list[str] = []
    # 1 普通路线（实线）
    samples.append(solid(lx, lx + 24))
    # 2 无阶路线（虚线）
    x2 = lx + 76
    samples.append(dashed(x2, x2 + 24))
    # 3 共用段（与图中相同：上实下虚平行、同宽同偏移）
    x3 = x2 + 76
    samples.append(f'<line x1="{x3}" y1="{cy - OFFSET}" x2="{x3 + 24}" y2="{cy - OFFSET}" '
                   f'stroke="{INK}" stroke-width="{ROUTE_SW}" stroke-linecap="round"/>')
    samples.append(f'<line x1="{x3}" y1="{cy + OFFSET}" x2="{x3 + 24}" y2="{cy + OFFSET}" '
                   f'stroke="{INK}" stroke-width="{ROUTE_SW}" stroke-dasharray="{DASH}"/>')
    # 4 出口（实心圆）
    x4 = x3 + 72
    samples.append(f'<circle cx="{x4 + 6}" cy="{cy}" r="4.6" fill="{INK}"/>')
    # 5 终点箭头
    x5 = x4 + 44
    samples.append(f'<path d="M{x5 + 16},{cy}l-12,-5l0,10Z" fill="{INK}"/>')
    # 6 上跨不可转线（与图中相同：白底黑框桥面板，虚线自板面通过、下方实线中断）
    x6 = x5 + 58
    samples.append(f'<line x1="{x6}" y1="{cy + 3.6}" x2="{x6 + 26}" y2="{cy + 3.6}" '
                   f'stroke="{INK}" stroke-width="2"/>')
    samples.append(f'<rect x="{x6 + 4}" y="{cy - 5.6}" width="18" height="7.6" '
                   f'fill="{PAPER}" stroke="{INK}" stroke-width="0.8"/>')
    samples.append(f'<line x1="{x6 + 4}" y1="{cy - 1.8}" x2="{x6 + 22}" y2="{cy - 1.8}" '
                   f'stroke="{INK}" stroke-width="2" stroke-dasharray="5 3"/>')

    labels = [
        (lx + 28, "普通路线"),
        (x2 + 28, "无阶路线"),
        (x3 + 28, "共用段"),
        (x4 + 15, "出口"),
        (x5 + 21, "终点箭头"),
        (x6 + 31, "上跨·不可转线"),
    ]
    for x, text in labels:
        samples.append(f'<text x="{x}" y="{cy + 3.2}" font-size="10" fill="{INK}">{text}</text>')
    el.extend(samples)
    assert labels[-1][0] + 9 * len(labels[-1][1]) < 636, "图例超宽"

    body = "".join(el)
    svg = (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<svg xmlns="http://www.w3.org/2000/svg" version="1.1" '
        'width="166.4mm" height="78mm" viewBox="0 0 640 300" '
        'preserveAspectRatio="xMidYMid meet" font-family="' + FONT + '" '
        'data-floor="2" data-revision="closed" role="img" aria-label="二楼黑白疏散路线图（普通路线、无阶路线与共用段；上跨处不可转线）">'
        '<title>二楼黑白疏散路线图（2F，封闭改线版）</title>'
        '<desc>普通路线为黑色实线，无阶路线为黑色虚线，二者共用段以实线与虚线在中心线两侧平行绘制；'
        '上跨步道处无阶路线自上方跨越，普通路线在下方继续，桥端挡边表示不可转线；'
        '两路线末端箭头分别指向改走东口与东侧无阶出口。</desc>'
        f'{body}</svg>'
    )
    meta = {
        "walkCenter": walk,
        "stepCenter": step,
        "shared": sheets["shared"],
        "overpass": sheets["overpass"],
        "exits": exits,
        "markCount": len(marks),
        "roomCount": len(rooms),
        "paperMillimeters": sheets["paperMillimeters"],
        "samples": sheets["samples"],
    }
    return svg, meta


def main() -> int:
    svg, meta = build_svg()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(svg, encoding="utf-8")
    size = OUT_FILE.stat().st_size
    print(f"[mono] 写出 {OUT_FILE.relative_to(ROOT)}：{size} B（上限 18 KiB = {18 * 1024} B）")
    if size > 18 * 1024:
        print("[mono] 文件超过 18 KiB", file=sys.stderr)
        return 1
    print(f"[mono] 公开标记 {meta['markCount']} 个，公开地点 {meta['roomCount']} 个，"
          f"出口 {len(meta['exits'])} 个，纸面规格 {meta['paperMillimeters']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
