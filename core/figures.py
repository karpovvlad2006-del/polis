"""Процедурные чертежи и карточки формул. Чертёж всегда соответствует варианту задачи:
подписываются только данные из условия, неизвестное помечено «?»."""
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
ALIAS = {"parallelogram": "para", "trapezoid": "trap", "similar": "sim"}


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


def _lbl(v):
    return "?" if v is None else f"{float(v):g}"


def _cap(spec):
    return _txt(320, 242, spec.get("cap", ""), MU, 12)


# ───────── вывод чертежа из формулировки варианта ─────────
def infer_figure(task: dict) -> dict | None:
    spec = task.get("figure")
    if isinstance(spec, dict) and spec.get("type"):
        return spec
    sid = task.get("skill_id", "")
    prompt = str(task.get("prompt", ""))
    low = prompt.lower()
    nums = [float(n) for n in numbers(prompt)]
    T = "Чертёж · "

    if sid == "circle" or "окружн" in low:
        if "диаметр" in low:
            return {"type": "circle", "mode": "diameter", "given": {"дуга": "полуокружность"},
                    "find": "вписанный = ?", "cap": "дуга под углом — полуокружность", "title": T + "окружность"}
        if "вписанный угол равен" in low:
            i = nums[0] if nums else 40
            return {"type": "circle", "mode": "inscribed", "inscribed": i, "given": {"вписанный": f"{i:g}°"},
                    "find": "центральный = ?", "cap": "вписанный = ½ центрального", "title": T + "окружность"}
        c = nums[0] if nums else 110
        return {"type": "circle", "mode": "central", "central": c, "given": {"центральный": f"{c:g}°"},
                "find": "вписанный = ?", "cap": "вписанный = ½ центрального", "title": T + "окружность"}

    if sid == "pythagoras" or "катет" in low or "гипотенуз" in low or "лестниц" in low:
        if "лестниц" in low and len(nums) >= 2:
            return {"type": "right", "hyp": nums[0], "v": nums[1], "h": None,
                    "given": {"лестница": f"{nums[0]:g}", "высота": f"{nums[1]:g}"},
                    "find": "расстояние = ?", "cap": "лестница у стены: гипотенуза известна", "title": T + "треугольник"}
        if low.startswith("гипотенуза") and len(nums) >= 2:
            return {"type": "right", "hyp": nums[0], "v": nums[1], "h": None,
                    "given": {"гипотенуза": f"{nums[0]:g}", "катет": f"{nums[1]:g}"},
                    "find": "второй катет = ?", "cap": "c² = a² + b²", "title": T + "треугольник"}
        if len(nums) >= 2:
            return {"type": "right", "v": nums[0], "h": nums[1], "hyp": None,
                    "given": {"катеты": f"{nums[0]:g} и {nums[1]:g}"},
                    "find": "гипотенуза = ?", "cap": "c² = a² + b²", "title": T + "треугольник"}

    if sid == "quad_fig" or "параллелограмм" in low:
        if "относятся" in low:
            return {"type": "para", "mode": "ratio", "given": {"отношение": "2 : 3"},
                    "find": "больший угол = ?", "cap": "смежные углы в сумме 180°", "title": T + "параллелограмм"}
        a = nums[0] if nums else 65
        if "противоположн" in low:
            return {"type": "para", "mode": "opposite", "angle": a, "given": {"∠A": f"{a:g}°"},
                    "find": "∠C = ?", "cap": "противоположные углы равны", "title": T + "параллелограмм"}
        return {"type": "para", "mode": "adjacent", "angle": a, "given": {"∠A": f"{a:g}°"},
                "find": "∠B = ?", "cap": "смежные углы в сумме 180°", "title": T + "параллелограмм"}

    if sid == "area" or "площад" in low:
        if "вырезали" in low and len(nums) >= 3:
            a, b, c = nums[:3]
            return {"type": "recthole", "a": a, "b": b, "c": c,
                    "given": {"прямоугольник": f"{a:g}×{b:g}", "вырез": f"{c:g}×{c:g}"},
                    "find": "S остатка = ?", "cap": "S = a·b − c²", "title": T + "фигура"}
        if "треугольник" in low and len(nums) >= 2:
            b, h = nums[:2]
            return {"type": "tri", "b": b, "h": h, "given": {"основание": f"{b:g}", "высота": f"{h:g}"},
                    "find": "S = ?", "cap": "S = ½ · b · h", "title": T + "треугольник"}
        if len(nums) >= 3:
            a, b, h = nums[:3]
            return {"type": "trap", "a": a, "b": b, "h": h,
                    "given": {"основания": f"{a:g} и {b:g}", "высота": f"{h:g}"},
                    "find": "S = ?", "cap": "S = ½ · (a + b) · h", "title": T + "трапеция"}

    if sid == "similar" or "подоб" in low:
        if "площади подобных" in low and len(nums) >= 2:
            r = int(math.isqrt(max(1, int(nums[1])))) if nums[1] > 1 else 2
            return {"type": "sim", "mode": "area", "k": r, "val": nums[-1],
                    "given": {"S₁": f"{nums[-1]:g}", "отношение": f"1 : {nums[1]:g}"},
                    "find": "S₂ = ?", "cap": "S₂ / S₁ = k²", "title": T + "подобие"}
        if "периметр" in low and len(nums) >= 2:
            return {"type": "sim", "mode": "perim", "k": nums[1], "val": nums[0],
                    "given": {"P₁": f"{nums[0]:g}", "k": f"{nums[1]:g}"},
                    "find": "P₂ = ?", "cap": "P₂ / P₁ = k", "title": T + "подобие"}
        if len(nums) >= 2:
            return {"type": "sim", "mode": "side", "k": nums[0], "val": nums[1],
                    "given": {"k": f"{nums[0]:g}", "сторона": f"{nums[1]:g}"},
                    "find": "сходственная = ?", "cap": "стороны растут в k раз", "title": T + "подобие"}

    if sid == "ineq" or "неравенств" in low:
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


# ───────── отрисовка ─────────
def _para(spec):
    mode = spec.get("mode", "adjacent")
    ang = float(spec.get("angle", 65)) if spec.get("angle") else 65
    ax, ay, ln = 150, 195, 130
    dx, dy = ln * math.cos(math.radians(ang)), -ln * math.sin(math.radians(ang))
    bx, by = 400, 195
    cx, cy = bx + dx, by + dy
    dxx, dyy = ax + dx, ay + dy
    shown = "?" if mode == "ratio" else f"{ang:g}°"
    out = [f'<polygon class="part" points="{ax},{ay} {bx},{by} {cx:.1f},{cy:.1f} {dxx:.1f},{dyy:.1f}" '
           f'fill="url(#fillg)" stroke="{CY}" stroke-width="2.2"/>',
           _arc(ax, ay, 34, 0, ang, GR), _txt(ax + 52, ay - 16, shown, GR if mode != "ratio" else AM, 14,
                                              cls="q" if mode == "ratio" else "")]
    if mode == "opposite":
        out += [_txt(cx + 4, cy - 12, "?", AM, 20, cls="q")]
    else:
        out += [_arc(bx, by, 34, 180, ang, AM), _txt(bx - 6, by - 44, "?", AM, 20, cls="q")]
    out += [_txt(ax - 14, ay + 16, "A", MU, 12), _txt(bx + 14, by + 16, "B", MU, 12),
            _txt(cx + 14, cy - 6, "C", MU, 12), _txt(dxx - 14, dyy - 6, "D", MU, 12),
            _txt(275, 232, "AB ∥ DC   ·   AD ∥ BC", MU, 11)]
    return "".join(out) + _cap(spec)


def _right(spec):
    C, A, B = (160, 200), (160, 70), (430, 200)
    v, h, hyp = spec.get("v"), spec.get("h"), spec.get("hyp")
    return (f'<polygon class="part" points="{C[0]},{C[1]} {A[0]},{A[1]} {B[0]},{B[1]}" fill="url(#fillg)" '
            f'stroke="{CY}" stroke-width="2.2"/>'
            f'<path d="M{C[0]} {C[1] - 20} L{C[0] + 20} {C[1] - 20} L{C[0] + 20} {C[1]}" fill="none" '
            f'stroke="{GR}" stroke-width="2"/>'
            + _txt(132, 140, _lbl(v), GR if v is not None else AM, 16, cls="" if v is not None else "q")
            + _txt(295, 224, _lbl(h), GR if h is not None else AM, 16, cls="" if h is not None else "q")
            + _txt(312, 118, _lbl(hyp), GR if hyp is not None else AM, 16, cls="" if hyp is not None else "q")
            + _txt(C[0] - 12, C[1] + 18, "C", MU, 12) + _txt(A[0] - 12, A[1] - 8, "A", MU, 12)
            + _txt(B[0] + 14, B[1] + 6, "B", MU, 12) + _cap(spec))


def _trap(spec):
    a, b, h = spec.get("a", 8), spec.get("b", 5), spec.get("h", 4)
    return (f'<polygon class="part" points="140,200 440,200 370,90 210,90" fill="url(#fillg)" stroke="{CY}" stroke-width="2.2"/>'
            f'<line class="dash" x1="210" y1="90" x2="210" y2="200" stroke="{AM}" stroke-width="2" stroke-dasharray="6 5"/>'
            f'<path d="M210 186 L224 186 L224 200" fill="none" stroke="{AM}" stroke-width="1.6"/>'
            + _txt(290, 222, f"{a:g}", GR, 15) + _txt(290, 80, f"{b:g}", GR, 15)
            + _txt(190, 150, f"{h:g}", AM, 15) + _txt(500, 150, "S = ?", AM, 17, cls="q") + _cap(spec))


def _tri(spec):
    b, h = spec.get("b", 10), spec.get("h", 6)
    sc = 22
    A = (140, 200); B = (140 + b * sc, 200); P = (140 + b * sc * 0.4, 200 - h * sc)
    return (f'<polygon class="part" points="{A[0]},{A[1]} {B[0]},{B[1]} {P[0]:.0f},{P[1]:.0f}" fill="url(#fillg)" stroke="{CY}" stroke-width="2.2"/>'
            f'<line class="dash" x1="{P[0]:.0f}" y1="{P[1]:.0f}" x2="{P[0]:.0f}" y2="200" stroke="{AM}" stroke-width="2" stroke-dasharray="6 5"/>'
            + _txt((A[0] + B[0]) / 2, 222, f"{b:g}", GR, 15)
            + _txt(P[0] - 18, (P[1] + 200) / 2, f"{h:g}", AM, 15)
            + _txt(B[0] - 30, 150, "S = ?", AM, 17, cls="q") + _cap(spec))


def _recthole(spec):
    a, b, c = spec.get("a", 9), spec.get("b", 6), spec.get("c", 2)
    sc = 16
    x0, y0 = 150, 90
    W, Hh, s = a * sc, b * sc, c * sc
    return (f'<rect class="part" x="{x0}" y="{y0}" width="{W}" height="{Hh}" fill="url(#fillg)" stroke="{CY}" stroke-width="2.2"/>'
            f'<rect x="{x0 + W - s}" y="{y0}" width="{s}" height="{s}" fill="#08131F" stroke="{AM}" stroke-width="2" stroke-dasharray="5 4"/>'
            + _txt(x0 + W / 2, y0 + Hh + 22, f"{a:g}", GR, 15)
            + _txt(x0 - 16, y0 + Hh / 2, f"{b:g}", GR, 15)
            + _txt(x0 + W - s / 2, y0 + s / 2 + 4, f"{c:g}", AM, 12)
            + _txt(x0 + (W - s) / 2, y0 + Hh / 2, "S = ?", AM, 18, cls="q") + _cap(spec))


def _sim(spec):
    mode = spec.get("mode", "side")
    k, val = spec.get("k", 3), spec.get("val", 4)
    small = f'<polygon class="part" points="120,190 190,190 155,130" fill="url(#fillg)" stroke="{CY}" stroke-width="2"/>'
    big = f'<polygon class="part" points="300,200 480,200 390,50" fill="url(#fillg)" stroke="{GR}" stroke-width="2"/>'
    if mode == "side":
        lab = (_txt(126, 160, f"{val:g}", GR, 14), _txt(330, 120, "?", AM, 20, cls="q"))
    elif mode == "area":
        lab = (_txt(155, 175, f"S={val:g}", GR, 12), _txt(390, 160, "S=?", AM, 16, cls="q"))
    else:
        lab = (_txt(155, 175, f"P={val:g}", GR, 12), _txt(390, 160, "P=?", AM, 16, cls="q"))
    return (small + big + lab[0] + lab[1]
            + _arc(120, 190, 20, 0, 60, CY) + _arc(300, 200, 26, 0, 60, CY)
            + _txt(330, 236, f"k = {k:g}", MU, 13, mono=True) + _cap(spec))


def _circle(spec):
    mode = spec.get("mode", "central")
    ox, oy, r = 300, 130, 85
    out = [f'<circle class="part" cx="{ox}" cy="{oy}" r="{r}" fill="url(#fillg)" stroke="{CY}" stroke-width="2"/>']
    if mode == "diameter":
        A, B, P = (ox - r, oy), (ox + r, oy), (ox, oy - r)
        out += [f'<line x1="{A[0]}" y1="{A[1]}" x2="{B[0]}" y2="{B[1]}" stroke="{GR}" stroke-width="2.4"/>',
                f'<line x1="{P[0]}" y1="{P[1]}" x2="{A[0]}" y2="{A[1]}" stroke="{AM}" stroke-width="2"/>',
                f'<line x1="{P[0]}" y1="{P[1]}" x2="{B[0]}" y2="{B[1]}" stroke="{AM}" stroke-width="2"/>',
                _txt(P[0], P[1] - 12, "?", AM, 20, cls="q"),
                _txt(ox, oy + 20, "диаметр", MU, 11)]
    else:
        theta = spec.get("central") if mode == "central" else 2 * spec.get("inscribed", 40)
        theta = min(160, max(40, int(theta)))
        a1, a2 = 215, 215 + theta
        pa = (ox + r * math.cos(math.radians(a1)), oy - r * math.sin(math.radians(a1)))
        pb = (ox + r * math.cos(math.radians(a2)), oy - r * math.sin(math.radians(a2)))
        pp = (ox, oy - r)
        out += [f'<line x1="{ox}" y1="{oy}" x2="{pa[0]:.1f}" y2="{pa[1]:.1f}" stroke="{GR}" stroke-width="2"/>',
                f'<line x1="{ox}" y1="{oy}" x2="{pb[0]:.1f}" y2="{pb[1]:.1f}" stroke="{GR}" stroke-width="2"/>',
                f'<line x1="{pp[0]}" y1="{pp[1]}" x2="{pa[0]:.1f}" y2="{pa[1]:.1f}" stroke="{AM}" stroke-width="2"/>',
                f'<line x1="{pp[0]}" y1="{pp[1]}" x2="{pb[0]:.1f}" y2="{pb[1]:.1f}" stroke="{AM}" stroke-width="2"/>',
                _arc(ox, oy, 30, a1, a2, GR),
                _txt(ox + 8, oy - 6, "O", MU, 12)]
        if mode == "central":
            out += [_txt(ox, oy + 46, f"{theta:g}°", GR, 14), _txt(pp[0], pp[1] - 12, "?", AM, 20, cls="q")]
        else:
            out += [_txt(ox, oy + 46, "?", AM, 20, cls="q"),
                    _txt(pp[0], pp[1] - 12, f"{spec.get('inscribed'):g}°", GR, 14)]
    return "".join(out) + _cap(spec)


def _line(spec):
    ticks = "".join(f'<line x1="{x}" y1="144" x2="{x}" y2="156" stroke="{WM}" stroke-width="1.4"/>'
                    for x in range(90, 561, 47))
    return (f'<line x1="80" y1="150" x2="570" y2="150" stroke="{CY}" stroke-width="2"/>{ticks}'
            f'<path class="dash" d="M320 150 L110 150" stroke="{AM}" stroke-width="4" stroke-dasharray="10 6" fill="none"/>'
            f'<circle cx="320" cy="150" r="7" fill="#08131F" stroke="{AM}" stroke-width="2.4"/>'
            + _txt(320, 128, "?", AM, 20, cls="q")
            + _txt(325, 200, "граница и направление — твой ответ", MU, 12) + _cap(spec))


def _card(spec):
    return (f'<rect x="40" y="40" width="560" height="160" rx="16" fill="url(#fillg)" stroke="{CY}" stroke-width="1.8"/>'
            + _txt(320, 78, spec.get("title", "Формула"), MU, 12)
            + _txt(320, 128, spec.get("f1", ""), "#3FE07A", 26, mono=True)
            + _txt(320, 168, spec.get("f2", ""), CY, 15, mono=True))


def _body(spec: dict) -> str:
    t = ALIAS.get(spec.get("type"), spec.get("type"))
    fn = {"para": _para, "right": _right, "trap": _trap, "tri": _tri, "recthole": _recthole,
          "sim": _sim, "circle": _circle, "line": _line, "card": _card}.get(t)
    if not fn:
        return _txt(320, 130, "Чертёж готовится", MU, 14)
    return fn(spec)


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
