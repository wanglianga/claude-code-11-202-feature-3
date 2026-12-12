#!/usr/bin/env python3
"""150 dpi 黑白纸面核对（题目 202-3）。

渲染 verify/mono-pdf 下的 PDF 为 150 dpi 灰度图并二值化，按
materials/mono-print-sheets.json 的截面位置核对：
- 共用段能看出两种路线都可走（平行实线/虚线，中间有白缝）；
- 分岔后能分别沿正确线型到达对应出口（水平实线 y=164 / 水平虚线 y=136）；
- 上跨处两侧路线各向何处继续，桥面板内竖线中断、不可换路；
- 两个终点箭头与三个出口位置同公开图；
- 图框尺寸 166.4×78mm、115.2×54mm，各允许 ±0.5mm。

依赖：PyMuPDF(fitz) + Pillow（装在项目 .venv 内，非交付依赖）。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import fitz  # PyMuPDF
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
PDF_DIR = ROOT / "verify" / "mono-pdf"
SHOT_DIR = ROOT / "verify" / "mono-paper"
SHEETS = json.loads((ROOT / "materials" / "mono-print-sheets.json").read_text(encoding="utf-8"))
DPI = 150
MM_TOL = 0.5
BLACK = 128  # 灰度阈值


def mm(pt: float) -> float:
    return pt / 72.0 * 25.4


class Paper:
    def __init__(self, pdf_path: Path, page_index: int, tag: str):
        doc = fitz.open(pdf_path)
        self.page = doc[page_index]
        self.tag = tag
        self.w_mm, self.h_mm = mm(self.page.rect.width), mm(self.page.rect.height)
        pix = self.page.get_pixmap(dpi=DPI, colorspace=fitz.csGRAY, alpha=False)
        self.img = Image.frombytes("L", (pix.width, pix.height), pix.samples)
        self.px = self.img.load()
        self.w, self.h = pix.width, pix.height
        doc.close()

    def xy(self, x: float, y: float) -> tuple[int, int]:
        """图纸坐标 640×300 -> 像素（SVG 满铺页面）。"""
        return round(x / 640.0 * self.w), round(y / 300.0 * self.h)

    def dark(self, px: int, py: int) -> bool:
        if 0 <= px < self.w and 0 <= py < self.h:
            return self.px[px, py] < BLACK
        return False

    def dark_near(self, x: float, y: float, win: float = 6.0) -> bool:
        """截面位置附近窗口内是否出现黑像素（虚线在精确 x 上可能落在空档）。"""
        cx, cy = self.xy(x, y)
        r = max(1, round(win / 640.0 * self.w))
        for ix in range(cx - r, cx + r + 1):
            for iy in range(cy - r, cy + r + 1):
                if self.dark(ix, iy):
                    return True
        return False

    def band_dark_ratio(self, x0: float, x1: float, y0: float, y1: float) -> float:
        """图纸坐标矩形域内黑像素占比（带域统计，抗亚像素/标记线稿干扰）。"""
        l, t = self.xy(x0, y0)
        r, b = self.xy(x1, y1)
        l, r = max(0, l), min(self.w, r)
        t, b = max(0, t), min(self.h, b)
        if r <= l or b <= t:
            return 0.0
        dark = 0
        total = (r - l) * (b - t)
        for ix in range(l, r):
            for iy in range(t, b):
                if self.dark(ix, iy):
                    dark += 1
        return dark / total

    def save_crop(self, name: str, box: tuple[float, float, float, float]) -> None:
        x0, y0, w, h = box
        l, t = self.xy(x0, y0)
        r, b = self.xy(x0 + w, y0 + h)
        self.img.crop((max(0, l), max(0, t), min(self.w, r), min(self.h, b))).save(
            SHOT_DIR / f"{self.tag}-{name}.png")


def analyze(p: Paper) -> tuple[list[tuple[str, bool, str]], dict]:
    checks: list[tuple[str, bool, str]] = []

    def ck(name: str, ok: bool, detail: str = "") -> None:
        checks.append((name, bool(ok), detail))

    # ---- 图框尺寸 --------------------------------------------------------
    (lw, lh), (sw, sh) = SHEETS["paperMillimeters"]
    target = (lw, lh) if p.tag.startswith(("large", "wrapper-1")) else (sw, sh)
    dw, dh = abs(p.w_mm - target[0]), abs(p.h_mm - target[1])
    ck(f"[{p.tag}] 图框尺寸 {target[0]}×{target[1]}mm（±{MM_TOL}mm）",
       dw <= MM_TOL and dh <= MM_TOL, f"实测 {p.w_mm:.2f}×{p.h_mm:.2f}mm，偏差 {dw:.2f}/{dh:.2f}mm；{p.w}×{p.h}px@150dpi")

    # ---- 共用段之前：两条路线各自可追读 ---------------------------------
    before_walk = p.band_dark_ratio(135, 141, 96, 158)
    ck(f"[{p.tag}] 共用段之前·普通竖线 (138,120) 有实线笔迹",
       before_walk >= 0.12, f"带域黑占比 {before_walk:.2f}")
    ck(f"[{p.tag}] 共用段之前·无阶竖线 (96,190) 有虚线笔迹",
       p.dark_near(96, 190, 7), "")

    # ---- 共用段：两种路线都可走，两线间有白缝 ---------------------------
    # 截面位置 ±14 单位取带域；公开标记网格（每 42 单位、14–16 单位线稿）可能在中心
    # 留白带留下细笔迹，因此判据是“两条粗路线带显著深于中心带”，而非中心带全白。
    for sx, sy in SHEETS["samples"]["shared"]:
        upper_ratio = p.band_dark_ratio(sx - 14, sx + 14, sy - 5.2, sy - 1.8)
        gap_ratio = p.band_dark_ratio(sx - 14, sx + 14, sy - 1.4, sy + 1.4)
        lower_ratio = p.band_dark_ratio(sx - 14, sx + 14, sy + 1.8, sy + 5.2)
        ok = (upper_ratio >= 0.50 and lower_ratio >= 0.35 and gap_ratio <= 0.45
              and gap_ratio <= 0.7 * upper_ratio)
        ck(f"[{p.tag}] 共用段 ({sx},{sy}) 上下两线均可辨且中间有白缝",
           ok, f"upper={upper_ratio:.2f} gap={gap_ratio:.2f} lower={lower_ratio:.2f}")

    # ---- 分岔之后：各沿正确线型到达对应出口 -----------------------------
    ck(f"[{p.tag}] 分岔后·普通实线沿 y=164 向东 (360,164)",
       p.band_dark_ratio(352, 368, 161.5, 166.5) >= 0.45, "")
    ck(f"[{p.tag}] 分岔后·无阶虚线沿 y=136 向东 (370,136)",
       p.band_dark_ratio(356, 384, 132.5, 139.5) >= 0.15, "")
    ck(f"[{p.tag}] 分岔后·无阶下行段 (480,200) 虚线笔迹",
       p.dark_near(480, 200, 7), "")

    # ---- 上跨：两侧各向何处继续 + 桥面内竖线中断（不可换路） ------------
    ck(f"[{p.tag}] 上跨西侧虚线 (430,136) 连续", p.dark_near(430, 136, 5), "")
    ck(f"[{p.tag}] 上跨东侧虚线 (465,136) 连续", p.dark_near(465, 136, 5), "")
    above = p.band_dark_ratio(447, 453, 112, 130)
    below = p.band_dark_ratio(447, 453, 142, 160)
    ck(f"[{p.tag}] 普通竖线在上跨上方 (450,116) 与下方 (450,155) 各有继续",
       above >= 0.12 and below >= 0.12, f"above={above:.2f} below={below:.2f}")
    # 桥面内部：探针收窄到竖线本体列（x 448.5..451.5），取水平虚线行 y≈136 之外的
    # 上下两条窄带；竖线若在桥面内贯通，这两条带会被填满，实测均为 0。
    deck_top = p.band_dark_ratio(448.5, 451.5, 133.4, 135.0)
    deck_bottom = p.band_dark_ratio(448.5, 451.5, 137.0, 137.7)
    ck(f"[{p.tag}] 桥面板内普通竖线中断（无转向连接）",
       deck_top <= 0.08 and deck_bottom <= 0.08,
       f"deckTop={deck_top:.2f} deckBottom={deck_bottom:.2f}")
    ck(f"[{p.tag}] “不可转线”标注框内有文字笔迹",
       any(p.dark_near(x, 194.5, 2) for x in range(424, 474, 5)), "")

    # ---- 终点箭头与出口 --------------------------------------------------
    for ex, ey in SHEETS["samples"]["routeEnds"]:
        ck(f"[{p.tag}] 终点箭头/出口 ({ex},{ey}) 有黑色笔迹", p.dark_near(ex, ey, 6), "")
    for e in ((30, 90), (568, 110), (568, 252)):
        ck(f"[{p.tag}] 公开出口圆点 {e} 在位", p.dark_near(e[0], e[1], 5), "")

    # ---- 楼层识别与图例区域有字迹 ---------------------------------------
    ck(f"[{p.tag}] 左上角楼层标题有字迹", p.dark_near(60, 12, 10), "")
    ck(f"[{p.tag}] 顶部图例区有字迹", p.dark_near(400, 12, 12), "")

    # ---- 留档裁剪 --------------------------------------------------------
    p.save_crop("shared", (100, 140, 240, 45))
    p.save_crop("split", (270, 120, 90, 60))
    p.save_crop("overpass", (405, 100, 100, 110))
    p.save_crop("legend", (140, 0, 500, 26))
    p.img.save(SHOT_DIR / f"{p.tag}-full.png")

    info = {"sizeMm": [round(p.w_mm, 2), round(p.h_mm, 2)],
            "pixels150dpi": [p.w, p.h]}
    return checks, info


def main() -> int:
    SHOT_DIR.mkdir(parents=True, exist_ok=True)
    jobs = [
        (PDF_DIR / "direct-large.pdf", 0, "large"),
        (PDF_DIR / "direct-small.pdf", 0, "small"),
        (PDF_DIR / "wrapper-both.pdf", 0, "wrapper-1-large"),
        (PDF_DIR / "wrapper-both.pdf", 1, "wrapper-2-small"),
    ]
    report: dict = {"dpi": DPI, "papers": {}}
    total = failed = 0
    for pdf, idx, tag in jobs:
        if not pdf.exists():
            print(f"缺少 {pdf}，请先运行 node verify/run-mono-print.cjs", file=sys.stderr)
            return 2
        print(f"\n=== {tag}：{pdf.name}#p{idx} ===")
        paper = Paper(pdf, idx, tag)
        checks, info = analyze(paper)
        report["papers"][tag] = {"info": info, "checks": [
            {"name": n, "ok": ok, "detail": d} for n, ok, d in checks]}
        for n, ok, d in checks:
            total += 1
            failed += 0 if ok else 1
            print(f"{'PASS' if ok else 'FAIL'}  {n}{(' — ' + d) if d else ''}")
    report["total"] = total
    report["failed"] = failed
    (ROOT / "verify" / "mono-paper-results.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n纸面核对 {total - failed}/{total} 通过 -> verify/mono-paper-results.json")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
