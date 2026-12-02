"""Процедурные чертежи и карточки формул в едином blueprint-стиле ПОЛИС."""
from __future__ import annotations

import html
import math

from core.mathcheck import numbers

CSS = """
<style>
 html,body{margin:0;padding:0;background:#08131F;overflow:hidden}
 .fig{height:100vh;display:flex;align-items:center;gap:14px;padding:10px 14px;
   border:1px solid #1E4260;border-radius:14px;
   background:radial-gradient(420px 200px at 20% 15%,rgba(53,214,255,.12),transparent 65%),
              linear-gradient(140deg,#0A1826,#08131F 60%,#0C2033);
   font-family:'Golos Text',Inter,sans-serif;position:relative;overflow:hidden}
 .fig::after{content:"";position:absolute;inset:0;pointer-events:none;
   background:repeating-linear-gradient(0deg,transparent,transparent 21px,rgba(53,214,255,.04) 22px),
              repeating-linear-gradient(90deg,transparent,transparent 21px,rgba(53,214,255,.04) 22px)}
 .fig svg{flex:1;height:100%;position:relative;z-index:2}
 .meta{flex:0 0 176px;position:relative;z-index:2;display:flex;flex-direction:column;gap:7px}
 .gtag{font-family:'JetBrains Mono',monospace;font-size:11px;padding:6px 10px;border-radius:9px;
   border:1px solid #1E4260;background:rgba(8,19,31,.7);color:#CFEEFF}
 .gtag.find{border-color:#FFB020;color:#FFE7BC}
 .gtag b{color:#3FE07A}
 .ttl{font-size:10.5px;letter-spacing:2px;color:#7FA6C6;text-transform:uppercase;margin-bottom:2px}
 .q{animation:qp 1.6s ease-in-out infinite}
 .dash{animation:flow 1.6s linear infinite}
 .part{cursor:pointer;transition:filter .2s}
 .part:hover{filter:url(#fglow)}
 @keyframes qp{0%,100%{opacity:.55}50%{opacity:1}}
 @keyframes flow{to{stroke-dashoffset:-24}}
 @media (max-width:620px){.meta{display:none}}
 @media (prefers-reduced-motion:reduce){.q,.dash{animation:none}}
</style>
"""
DEFS = """<defs>
 <filter id="fglow" x="-60%" y="-60%" width="220%" height="220%">
   <feGaussianBlur stdDeviation="3" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>
 </filter>
 <linearGradient id="fillg" x1="0" y1="0" x2="0.4" y2="1">
   <stop offset="0%" stop-color="#35D6FF" stop-opacity=".16"/><stop offset="100%" stop-color="#2B7FFF" stop-opacity=".05"/>
 </linearGradient>
</defs>"""
CY, GR, AM, WM, MU = "#35D6FF", "#3FE07A", "#FFB020", "#F3E7D3", "#7FA6C6"


def _txt(x, y, s, fill=WM, size=14, anchor="middle", cls="", mono=False):
    fam = "JetBrains Mono, monospace" if mono else "Golos Text, Inter, sans-serif"
    c = f' class="{cls}"' if cls else ""
    return (f'<text x="{x:.1f}" y="{y:.1f}" fill="{fill}" font-size="{size}" text-anchor="{anchor}" '
            f'font-family="{fam}"{c}>{html.escape(str(s))}</text>')


def _arc(cx, cy, r, a1, a2, color):
    x1, y1 = cx + r * math.cos(math.radians(a1)), cy - r * math.sin(math.radians(a1))
    x2, y2 = cx + r * math.cos(math.radians(a2)), cy - r * math.sin(math.radians(a2))
    large = 1 if abs(a2 - a1) > 180 else 0
    sweep = 0 if a2 < a1 else 1
    return (f'<path d="M{x1:.1f} {y1:.1f} A{r} {r} 0 {large} {sweep} {x2:.1f} {y2:.1f}" '
            f'fill="none" stroke="{color}" stroke-width="2"/>')


def infer_figure(task: dict) -> dict | None:
    sid = task.get("skill_id", "")
    prompt = str(task.get("prompt", ""))
    nums = [float(n) for n in numbers(prompt)]
    low = prompt.lower()
    if sid == "quad_fig":
        return {"type": "parallelogram", "angle": nums[0] if nums else 65,
                "given": {"∠A": f"{nums[0] if nums else 65:g}°"}, "find": "∠B = ?",
                "title": "Чертёж · параллелограмм"}
    if sid == "area":
        a, b, h = (nums + [8, 5, 4])[:3]
        return {"type": "trapezoid", "a": a, "b": b, "h": h,
                "given": {"основания": f"{a:g} и {b:g}", "высота": f"{h:g}"},
                "find": "S = ?", "title": "Чертёж · трапеция"}
    if sid == "pythagoras":
        if "гипотенуза" in low and len(nums) >= 2 and nums[0] > nums[1]:
            return {"type": "right", "c": nums[0], "a": nums[1], "b": None,
                    "given": {"гипотенуза": f"{nums[0]:g}", "катет": f"{nums[1]:g}"},
                    "find": "второй катет = ?", "title": "Чертёж · прямоугольный треугольник"}
        a, b = (nums + [12, 5])[:2]
        return {"type": "right", "a": a, "b": b, "c": None,
                "given": {"катеты": f"{a:g} и {b:g}"}, "find": "гипотенуза = ?",
                "title": "Чертёж · прямоугольный треугольник"}
    if sid == "similar":
        k, s = (nums + [3, 4])[:2]
        return {"type": "similar", "k": k, "side": s,
                "given": {"k": f"{k:g}", "сторона": f"{s:g}"}, "find": "сходственная = ?",
                "title": "Чертёж · подобие"}
    if sid == "circle":
        return {"type": "circle", "central": nums[0] if nums else 110,
                "given": {"центральный": f"{nums[0] if nums else 110:g}°"},
                "find": "вписанный = ?", "title": "Чертёж · окружность"}
    if sid == "ineq":
        return {"type": "line", "given": {"неравенство": prompt[:26]}, "find": "промежуток = ?",
                "title": "Числовая прямая"}
    cards = {
        "quad_eq": ("Формула корней", "x = (−b ± √D) / (2a)", "D = b² − 4ac"),
        "discriminant": ("Дискриминант", "D = b² − 4ac", "D>0 → 2 корня · D=0 → 1 · D<0 → нет"),
        "vieta": ("Теорема Виета", "x₁ + x₂ = −p", "x₁ · x₂ = q"),
        "quad_roots": ("Свойства корней", "√(ab) = √a · √b", "√(a²) = |a|"),
        "rat_frac": ("Разность квадратов", "a² − b² = (a − b)(a + b)", "сокращаем общий множитель"),
        "frac_ops": ("Общий знаменатель", "a/b + c/d = (ad + cb) / (bd)", "приводим к одному делению"),
        "int_pow": ("Свойства степеней", "aᵐ · aⁿ = aᵐ⁺ⁿ", "a⁻ⁿ = 1 / aⁿ"),
    }
    if sid in cards:
        t, f1, f2 = cards[sid]
        return {"type": "card", "title": t, "f1": f1, "f2": f2}
    return None


def _body(spec: dict) -> str:
    t = spec.get("type")
    if t == "parallelogram":
        ang = float(spec.get("angle", 65))
        ax, ay, ln = 150, 195, 130
        dx, dy = ln * math.cos(math.radians(ang)), -ln * math.sin(math.radians(ang))
        bx, by = 400, 195
        dxx, dyy = ax + dx, ay + dy
        cx, cy = bx + dx, by + dy
        return (f'<polygon class="part" points="{ax},{ay} {bx},{by} {cx:.1f},{cy:.1f} {dxx:.1f},{dyy:.1f}" '
                f'fill="url(#fillg)" stroke="{CY}" stroke-width="2.2"/>'
                + _arc(ax, ay, 34, 0, ang, GR) + _txt(ax + 52, ay - 16, f"{ang:g}°", GR, 14)
                + _arc(bx, by, 34, 180, ang, AM) + _txt(bx - 6, by - 44, "?", AM, 20, cls="q")
                + _txt(ax - 14, ay + 16, "A", MU, 12) + _txt(bx + 14, by + 16, "B", MU, 12)
                + _txt(cx + 14, cy - 6, "C", MU, 12) + _txt(dxx - 14, dyy - 6, "D", MU, 12)
                + f'<line class="dash" x1="{ax}" y1="{ay}" x2="{bx}" y2="{by}" stroke="{CY}" '
                  f'stroke-width="1" stroke-dasharray="6 6" opacity=".5"/>'
                + _txt(275, 232, "AB ∥ DC   ·   AD ∥ BC", MU, 11))
    if t == "right":
        cx0, cy0, ax0, ay0, bx0, by0 = 160, 200, 160, 70, 430, 200
        a, b, c = spec.get("a"), spec.get("b"), spec.get("c")
        la = f"{a:g}" if a is not None else "?"
        lb = f"{b:g}" if b is not None else "?"
        lc = f"{c:g}" if c is not None else "?"
        return (f'<polygon class="part" points="{cx0},{cy0} {ax0},{ay0} {bx0},{by0}" fill="url(#fillg)" '
                f'stroke="{CY}" stroke-width="2.2"/>'
                f'<path d="M{cx0} {cy0 - 20} L{cx0 + 20} {cy0 - 20} L{cx0 + 20} {cy0}" fill="none" '
                f'stroke="{GR}" stroke-width="2"/>'
                + _txt(cx0 - 24, 140, la, GR if a is not None else AM, 16,
                       cls="" if a is not None else "q")
                + _txt(295, cy0 + 24, lb, GR if b is not None else AM, 16,
                       cls="" if b is not None else "q")
                + _txt(310, 120, lc, GR if c is not None else AM, 16,
                       cls="" if c is not None else "q")
                + _txt(cx0 - 12, cy0 + 18, "C", MU, 12) + _txt(ax0 - 12, ay0 - 8, "A", MU, 12)
                + _txt(bx0 + 14, by0 + 6, "B", MU, 12)
                + _txt(300, 236, "c² = a² + b²", MU, 12, mono=True))
    if t == "trapezoid":
        a, b, h = spec.get("a", 8), spec.get("b", 5), spec.get("h", 4)
        pts = "140,200 440,200 370,90 210,90"
        return (f'<polygon class="part" points="{pts}" fill="url(#fillg)" stroke="{CY}" stroke-width="2.2"/>'
                f'<line class="dash" x1="210" y1="90" x2="210" y2="200" stroke="{AM}" stroke-width="2" '
                f'stroke-dasharray="6 5"/>'
                f'<path d="M210 186 L224 186 L224 200" fill="none" stroke="{AM}" stroke-width="1.6"/>'
                + _txt(290, 222, f"{a:g}", GR, 15) + _txt(290, 80, f"{b:g}", GR, 15)
                + _txt(190, 150, f"{h:g}", AM, 15) + _txt(500, 150, "S = ?", AM, 17, cls="q")
                + _txt(300, 240, "S = ½ · (a + b) · h", MU, 12, mono=True))
    if t == "similar":
        k, s = spec.get("k", 3), spec.get("side", 4)
        return (f'<polygon class="part" points="120,190 190,190 155,130" fill="url(#fillg)" stroke="{CY}" stroke-width="2"/>'
                f'<polygon class="part" points="300,200 510,200 405,20" fill="url(#fillg)" stroke="{GR}" stroke-width="2"/>'
                + _txt(126, 160, f"{s:g}", GR, 14) + _txt(330, 120, "?", AM, 20, cls="q")
                + _arc(120, 190, 20, 0, 60, CY) + _arc(300, 200, 26, 0, 60, CY)
                + _txt(330, 236, f"k = {k:g}", MU, 13, mono=True))
    if t == "circle":
        cen = float(spec.get("central", 110))
        ox, oy, r = 300, 130, 85
        a1, a2 = 215, 215 + cen
        pa = (ox + r * math.cos(math.radians(a1)), oy - r * math.sin(math.radians(a1)))
        pb = (ox + r * math.cos(math.radians(a2)), oy - r * math.sin(math.radians(a2)))
        pp = (ox, oy - r)
        return (f'<circle class="part" cx="{ox}" cy="{oy}" r="{r}" fill="url(#fillg)" stroke="{CY}" stroke-width="2"/>'
                f'<line x1="{ox}" y1="{oy}" x2="{pa[0]:.1f}" y2="{pa[1]:.1f}" stroke="{GR}" stroke-width="2"/>'
                f'<line x1="{ox}" y1="{oy}" x2="{pb[0]:.1f}" y2="{pb[1]:.1f}" stroke="{GR}" stroke-width="2"/>'
                f'<line x1="{pp[0]:.1f}" y1="{pp[1]:.1f}" x2="{pa[0]:.1f}" y2="{pa[1]:.1f}" stroke="{AM}" stroke-width="2"/>'
                f'<line x1="{pp[0]:.1f}" y1="{pp[1]:.1f}" x2="{pb[0]:.1f}" y2="{pb[1]:.1f}" stroke="{AM}" stroke-width="2"/>'
                + _arc(ox, oy, 30, a1, a2, GR) + _txt(ox, oy + 46, f"{cen:g}°", GR, 14)
                + _txt(pp[0], pp[1] - 12, "?", AM, 20, cls="q")
                + _txt(ox + 8, oy - 6, "O", MU, 12)
                + _txt(300, 240, "вписанный = ½ · центрального", MU, 12))
    if t == "line":
        ticks = "".join(f'<line x1="{x}" y1="144" x2="{x}" y2="156" stroke="{MU}" stroke-width="1.4"/>'
                        for x in range(90, 561, 47))
        return (f'<line x1="80" y1="150" x2="570" y2="150" stroke="{CY}" stroke-width="2"/>{ticks}'
                f'<path class="dash" d="M320 150 L110 150" stroke="{AM}" stroke-width="4" '
                f'stroke-dasharray="10 6" fill="none"/>'
                f'<circle cx="320" cy="150" r="7" fill="#08131F" stroke="{AM}" stroke-width="2.4"/>'
                + _txt(320, 128, "?", AM, 20, cls="q")
                + _txt(325, 200, "граница и направление — твой ответ", MU, 12))
    if t == "card":
        return (f'<rect x="40" y="40" width="560" height="160" rx="16" fill="url(#fillg)" stroke="{CY}" stroke-width="1.8"/>'
                + _txt(320, 78, spec.get("title", "Формула"), MU, 12)
                + _txt(320, 128, spec.get("f1", ""), "#3FE07A", 26, mono=True)
                + _txt(320, 168, spec.get("f2", ""), CY, 15, mono=True))
    return _txt(320, 130, "Чертёж готовится", MU, 14)


def render_figure(spec: dict) -> str:
    if not spec:
        return ""
    meta = ""
    if spec.get("type") != "card":
        tags = "".join(f'<div class="gtag">{html.escape(str(k))}: <b>{html.escape(str(v))}</b></div>'
                       for k, v in (spec.get("given") or {}).items())
        find = f'<div class="gtag find">{html.escape(str(spec.get("find", "?")))}</div>'
        meta = (f'<div class="meta"><div class="ttl">{html.escape(spec.get("title", "Чертёж"))}</div>'
                f'{tags}{find}</div>')
    return (CSS + '<div class="fig">'
            f'<svg viewBox="0 0 640 250" xmlns="http://www.w3.org/2000/svg">{DEFS}{_body(spec)}</svg>'
            f'{meta}</div>')


def figure_height(spec: dict) -> int:
    return 168 if spec and spec.get("type") == "card" else 258