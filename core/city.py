"""Процедурная изометрия ПОЛИС: чертёжный город с живой стройкой."""
from __future__ import annotations

import html
import math

from core.knowledge_graph import BY_ID, EDGES, NODES

P = {"ink": "#08131F", "slate": "#0E2033", "line": "#14304A", "road": "#245C7E",
     "cyan": "#35D6FF", "azure": "#2B7FFF", "green": "#3FE07A", "sber": "#21A038",
     "amber": "#FFB020", "magenta": "#FF3D9A", "warm": "#F3E7D3", "text": "#DCEBFA",
     "muted": "#7FA6C6", "lock": "#2A4A66"}

CSS = """
<style>
  .polis-wrap{background:#08131F;border-radius:14px;overflow:hidden;font-family:'Golos Text',Inter,system-ui,sans-serif}
  .b{cursor:pointer}
  .b:hover .face{filter:url(#glow)}
  .beacon{animation:pulse 2.4s ease-in-out infinite}
  .crane{animation:sway 5s ease-in-out infinite;transform-box:fill-box;transform-origin:bottom center}
  .road-live{animation:flow 1.6s linear infinite}
  .aurora{animation:drift 22s ease-in-out infinite alternate}
  .aurora2{animation:drift 31s ease-in-out infinite alternate-reverse}
  .spark{animation:rise 1.6s ease-out infinite}
  @keyframes pulse{0%,100%{opacity:.45;r:2.6}50%{opacity:1;r:4.2}}
  @keyframes sway{0%,100%{transform:rotate(-2.5deg)}50%{transform:rotate(2.5deg)}}
  @keyframes flow{to{stroke-dashoffset:-22}}
  @keyframes drift{0%{transform:translate(-26px,6px)}100%{transform:translate(30px,-10px)}}
  @keyframes rise{0%{opacity:0;transform:translateY(0)}20%{opacity:1}100%{opacity:0;transform:translateY(-46px)}}
  @media (prefers-reduced-motion: reduce){.beacon,.crane,.road-live,.aurora,.aurora2,.spark{animation:none}}
</style>
"""

DEFS = """
<defs>
  <linearGradient id="sky" x1="0" y1="0" x2="0.4" y2="1">
    <stop offset="0%" stop-color="#08131F"/><stop offset="55%" stop-color="#0E2033"/>
    <stop offset="100%" stop-color="#122A44"/>
  </linearGradient>
  <linearGradient id="au1" x1="0" y1="0" x2="1" y2="0">
    <stop offset="0%" stop-color="#35D6FF" stop-opacity="0"/><stop offset="50%" stop-color="#35D6FF" stop-opacity=".55"/>
    <stop offset="100%" stop-color="#2B7FFF" stop-opacity="0"/>
  </linearGradient>
  <linearGradient id="au2" x1="0" y1="0" x2="1" y2="0">
    <stop offset="0%" stop-color="#FF3D9A" stop-opacity="0"/><stop offset="55%" stop-color="#FF3D9A" stop-opacity=".38"/>
    <stop offset="100%" stop-color="#3FE07A" stop-opacity="0"/>
  </linearGradient>
  <linearGradient id="fade" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0%" stop-color="#08131F" stop-opacity=".85"/><stop offset="35%" stop-color="#08131F" stop-opacity="0"/>
    <stop offset="82%" stop-color="#08131F" stop-opacity="0"/><stop offset="100%" stop-color="#08131F" stop-opacity=".9"/>
  </linearGradient>
  <filter id="glow" x="-60%" y="-60%" width="220%" height="220%">
    <feGaussianBlur stdDeviation="3.2" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>
  </filter>
  <filter id="soft" x="-40%" y="-40%" width="180%" height="180%"><feGaussianBlur stdDeviation="16"/></filter>
  <filter id="grain"><feTurbulence type="fractalNoise" baseFrequency="0.9" numOctaves="2"/>
    <feColorMatrix type="saturate" values="0"/></filter>
</defs>
"""


def _iso(x, y, z, ox, oy, s):
    return ox + (x - y) * s, oy + (x + y) * s * 0.5 - z * s


def _poly(pts, fill, stroke, dash="", cls="face", op=1.0):
    p = " ".join(f"{a:.1f},{b:.1f}" for a, b in pts)
    d = f' stroke-dasharray="{dash}"' if dash else ""
    return (f'<polygon class="{cls}" points="{p}" fill="{fill}" fill-opacity="{op}" '
            f'stroke="{stroke}" stroke-width="1.4"{d}/>')


def _structure(node, frac, ox, oy, s, sparks=False):
    x, y, w, d = node["x"], node["y"], 0.78, 0.78
    full = node["h"]
    built = frac >= 1.0
    started = frac > 0.0
    h = max(0.10, full * (0.16 + 0.84 * min(1.0, frac)))
    if built:
        top, fl, fr, st, dash, op = "#1B6E36", "#12401F", "#0E3319", P["green"], "", 1.0
    elif started:
        top, fl, fr, st, dash, op = "#17415F", "#102D45", "#0C2337", P["cyan"], "", 1.0
    else:
        top, fl, fr, st, dash, op = "#0E2033", "#0B1B2B", "#091624", P["lock"], "4 3", 0.75
    q = lambda a, b, c: _iso(a, b, c, ox, oy, s)
    out = [
        _poly([q(x + w, y, h), q(x + w, y + d, h), q(x + w, y + d, 0), q(x + w, y, 0)], fl, st, dash, op=op),
        _poly([q(x, y + d, h), q(x + w, y + d, h), q(x + w, y + d, 0), q(x, y + d, 0)], fr, st, dash, op=op),
        _poly([q(x, y, h), q(x + w, y, h), q(x + w, y + d, h), q(x, y + d, h)], top, st, dash, op=op),
    ]
    if started and not built:
        for k in range(1, 4):
            z = h * k / 4
            a, b = q(x, y + d, z), q(x + w, y + d, z)
            out.append(f'<line x1="{a[0]:.1f}" y1="{a[1]:.1f}" x2="{b[0]:.1f}" y2="{b[1]:.1f}" '
                       f'stroke="{P["amber"]}" stroke-opacity=".45" stroke-width="1"/>')
        cx, cy = q(x + w / 2, y + d / 2, h)
        out.append(f'<g class="crane"><line x1="{cx:.1f}" y1="{cy:.1f}" x2="{cx:.1f}" y2="{cy - 34:.1f}" '
                   f'stroke="{P["amber"]}" stroke-width="1.6"/>'
                   f'<line x1="{cx - 16:.1f}" y1="{cy - 34:.1f}" x2="{cx + 22:.1f}" y2="{cy - 34:.1f}" '
                   f'stroke="{P["amber"]}" stroke-width="1.6"/>'
                   f'<line x1="{cx + 18:.1f}" y1="{cy - 34:.1f}" x2="{cx + 18:.1f}" y2="{cy - 22:.1f}" '
                   f'stroke="{P["amber"]}" stroke-opacity=".7" stroke-width="1"/></g>')
    lit = int(round(frac * 5))
    for k in range(lit):
        z = h * (0.22 + 0.14 * k)
        px, py = q(x + w, y + 0.2 + 0.12 * k, z)
        col = P["green"] if built else P["amber"]
        out.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="1.7" fill="{col}" fill-opacity=".9"/>')
    if built:
        cx, cy = q(x + w / 2, y + d / 2, h)
        out.append(f'<circle class="beacon" cx="{cx:.1f}" cy="{cy - 8:.1f}" r="3.2" '
                   f'fill="{P["green"]}" filter="url(#glow)"/>')
    if sparks:
        cx, cy = q(x + w / 2, y + d / 2, h)
        for k in range(7):
            dx = (k - 3) * 5.5
            col = [P["green"], P["cyan"], P["amber"], P["magenta"]][k % 4]
            out.append(f'<circle class="spark" cx="{cx + dx:.1f}" cy="{cy - 6:.1f}" r="2.1" fill="{col}" '
                       f'style="animation-delay:{k * 0.18:.2f}s"/>')
    return "".join(out)


def render_city(progress: dict[str, float], focus: str | None = None,
                event: str | None = None) -> str:
    ox, oy, s = 470, 120, 44
    body = []
    for i in range(9):
        a, b = _iso(i, 0, 0, ox, oy, s), _iso(i, 8, 0, ox, oy, s)
        c, d = _iso(0, i, 0, ox, oy, s), _iso(8, i, 0, ox, oy, s)
        body.append(f'<line x1="{a[0]:.1f}" y1="{a[1]:.1f}" x2="{b[0]:.1f}" y2="{b[1]:.1f}" stroke="{P["line"]}" stroke-width="1"/>')
        body.append(f'<line x1="{c[0]:.1f}" y1="{c[1]:.1f}" x2="{d[0]:.1f}" y2="{d[1]:.1f}" stroke="{P["line"]}" stroke-width="1"/>')
    for a, b in EDGES:
        na, nb = BY_ID[a], BY_ID[b]
        p1 = _iso(na["x"] + .39, na["y"] + .39, 0, ox, oy, s)
        p2 = _iso(nb["x"] + .39, nb["y"] + .39, 0, ox, oy, s)
        live = progress.get(a, 0) >= 1 and progress.get(b, 0) >= 1
        col = P["green"] if live else P["road"]
        cls = ' class="road-live"' if live else ""
        body.append(f'<line{cls} x1="{p1[0]:.1f}" y1="{p1[1]:.1f}" x2="{p2[0]:.1f}" y2="{p2[1]:.1f}" '
                    f'stroke="{col}" stroke-opacity="{0.85 if live else 0.5}" stroke-width="2.4" stroke-dasharray="6 5"/>')
    for node in sorted(NODES, key=lambda n: n["x"] + n["y"]):
        frac = float(progress.get(node["id"], 0.0))
        body.append(f'<g class="b"><title>{html.escape(node["title"])} — {round(frac * 100)}%</title>'
                    + _structure(node, frac, ox, oy, s, sparks=(event == "complete" and node["id"] == focus))
                    + "</g>")
    labels = []
    for node in NODES:
        frac = float(progress.get(node["id"], 0.0))
        cx, cy = _iso(node["x"] + .39, node["y"] + .39, 0, ox, oy, s)
        col = P["warm"] if frac >= 1 else (P["text"] if frac > 0 else P["muted"])
        mark = "◆" if frac >= 1 else ("◈" if frac > 0 else "◇")
        labels.append(f'<text x="{cx:.1f}" y="{cy + 17:.1f}" fill="{col}" font-size="10.5" text-anchor="middle">'
                      f'{mark} {html.escape(node["building"])}</text>')
    head = (f'<text x="26" y="34" fill="{P["cyan"]}" font-size="12" letter-spacing="3">КВАРТАЛ АЛГЕБРЫ · МАКАРЫЧЕВ</text>'
            f'<text x="612" y="34" fill="{P["magenta"]}" font-size="12" letter-spacing="3">КВАРТАЛ ГЕОМЕТРИИ · АТАНАСЯН</text>')
    legend = (f'<text x="26" y="504" fill="{P["muted"]}" font-size="11.5">'
              f'◇ фундамент · ◈ стройка идёт · ◆ объект сдан</text>'
              f'<text x="26" y="524" fill="{P["muted"]}" font-size="11.5">'
              f'Дороги — связи графа знаний: мост не построить, не освоив опоры</text>')
    return (CSS + '<div class="polis-wrap"><svg viewBox="0 0 980 540" width="100%" '
            'xmlns="http://www.w3.org/2000/svg" font-family="Golos Text, Inter, sans-serif">'
            + DEFS + '<rect width="980" height="540" fill="url(#sky)"/>'
            + f'<ellipse class="aurora" cx="330" cy="90" rx="300" ry="46" fill="url(#au1)" filter="url(#soft)"/>'
            + f'<ellipse class="aurora2" cx="700" cy="130" rx="260" ry="38" fill="url(#au2)" filter="url(#soft)"/>'
            + "".join(body) + "".join(labels) + head + legend
            + '<rect width="980" height="540" fill="url(#fade)" pointer-events="none"/>'
            + '<rect width="980" height="540" filter="url(#grain)" opacity=".05" pointer-events="none"/>'
            + "</svg></div>")


def render_building(node: dict, frac: float, event: str | None = None) -> str:
    n = dict(node, x=0.0, y=0.0, h=2.2)
    frac = max(0.0, min(1.0, frac))
    ring = f"{round(frac * 100)}%"
    body = _structure(n, frac, 160, 150, 62, sparks=(event == "complete"))
    grid = "".join(
        f'<line x1="{a[0]:.1f}" y1="{a[1]:.1f}" x2="{b[0]:.1f}" y2="{b[1]:.1f}" stroke="{P["line"]}" stroke-width="1"/>'
        for a, b in [(_iso(i, 0, 0, 160, 150, 62), _iso(i, 2, 0, 160, 150, 62)) for i in range(3)]
        + [(_iso(0, i, 0, 160, 150, 62), _iso(2, i, 0, 160, 150, 62)) for i in range(3)])
    bar = (f'<rect x="24" y="252" width="272" height="8" rx="4" fill="#0E2033" stroke="{P["line"]}"/>'
           f'<rect x="24" y="252" width="{272 * frac:.1f}" height="8" rx="4" '
           f'fill="{P["green"] if frac >= 1 else P["cyan"]}"/>')
    return (CSS + '<div class="polis-wrap"><svg viewBox="0 0 320 280" width="100%" '
            'xmlns="http://www.w3.org/2000/svg" font-family="Golos Text, Inter, sans-serif">'
            + DEFS + '<rect width="320" height="280" fill="url(#sky)"/>' + grid + body
            + f'<text x="24" y="34" fill="{P["warm"]}" font-size="14" font-weight="600">'
              f'{html.escape(node["building"])}</text>'
            + f'<text x="296" y="34" fill="{P["cyan"]}" font-size="20" font-weight="700" text-anchor="end">{ring}</text>'
            + f'<text x="24" y="54" fill="{P["muted"]}" font-size="11">{html.escape(node["title"])}</text>'
            + bar + '<rect width="320" height="280" filter="url(#grain)" opacity=".05"/>' + "</svg></div>")