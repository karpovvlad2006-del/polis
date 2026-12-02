"""ДЕЛЬТА — интерактивный робот-тьютор по математике.
Процедурный SVG-персонаж: следит взглядом за курсором, реагирует на клик,
показывает математические фокусы, говорит репликами тьютора."""
from __future__ import annotations

import html
import json

MOODS = {
    "idle":      {"chip": "на связи",      "accent": "#35D6FF", "eye": "open",  "anim": "bob",     "mouth": "smile"},
    "ask":       {"chip": "задаёт вопрос", "accent": "#35D6FF", "eye": "open",  "anim": "point",   "mouth": "small"},
    "think":     {"chip": "думает",        "accent": "#FFB020", "eye": "think", "anim": "tilt",    "mouth": "flat"},
    "happy":     {"chip": "рад за тебя",   "accent": "#3FE07A", "eye": "happy", "anim": "jump",    "mouth": "smile"},
    "oops":      {"chip": "подсказывает",  "accent": "#FFB020", "eye": "oops",  "anim": "shake",   "mouth": "wave"},
    "guard":     {"chip": "на страже",     "accent": "#FF4D4D", "eye": "cross", "anim": "shake",   "mouth": "flat"},
    "celebrate": {"chip": "объект сдан",   "accent": "#3FE07A", "eye": "star",  "anim": "spin",    "mouth": "smile"},
    "sleep":     {"chip": "перерыв",       "accent": "#7FA6C6", "eye": "sleep", "anim": "breathe", "mouth": "flat"},
}

GENERAL_FACTS = [
    "Сумма углов любого треугольника — 180°. Проверь: оторви углы бумажного треугольника и сложи вместе.",
    "√(a²) = |a|, а не просто a. Корень всегда неотрицательный — это его определение.",
    "Пифагоровы тройки: 3-4-5, 5-12-13, 8-15-17. Их знали ещё в Древнем Египте для прямых углов.",
    "Слово «дискриминант» — от латинского discriminans, «различающий»: он различает случаи числа корней.",
    "Теорема Виета работает только для приведённого уравнения, где коэффициент при x² равен единице.",
    "Любое ненулевое число в нулевой степени равно единице. Это следует из правила деления степеней.",
    "Параллелограмм буквально означает «несущий параллельные линии» — от греческих корней.",
    "Квадрат любого действительного числа неотрицателен. Поэтому D < 0 закрывает вопрос о корнях.",
    "Число π нельзя записать дробью из двух целых — это доказал Ламберт в 1761 году.",
    "Диагонали ромба перпендикулярны. Именно поэтому ромб складывается в четыре одинаковых треугольника.",
    "Отношение площадей подобных фигур равно квадрату коэффициента подобия, а не самому коэффициенту.",
    "Вписанный угол, опирающийся на диаметр, всегда прямой. Это следствие теоремы о половине дуги.",
]

CSS = """
<style>
  html,body{margin:0;padding:0;background:#08131F;overflow:hidden}
  *{box-sizing:border-box}
  .stage{display:flex;align-items:center;gap:14px;height:100vh;padding:10px 12px;
    font-family:'Golos Text',Inter,system-ui,sans-serif;
    background:
      radial-gradient(420px 220px at 18% 20%, rgba(53,214,255,.14), transparent 65%),
      radial-gradient(360px 200px at 88% 80%, rgba(255,61,154,.10), transparent 65%),
      linear-gradient(140deg,#0A1826,#08131F 60%,#0C2033);
    border:1px solid #1E4260;border-radius:14px;position:relative;overflow:hidden}
  .stage::after{content:"";position:absolute;inset:0;pointer-events:none;
    background:repeating-linear-gradient(0deg,transparent,transparent 21px,rgba(53,214,255,.045) 22px),
               repeating-linear-gradient(90deg,transparent,transparent 21px,rgba(53,214,255,.045) 22px)}
  .botwrap{flex:0 0 216px;height:100%;display:flex;align-items:center;justify-content:center;position:relative;z-index:2}
  .botwrap svg{width:100%;height:100%;overflow:visible}
  #bot{cursor:pointer}
  #bot:hover .shell{filter:url(#rglow)}
  .part{cursor:pointer}
  .part:hover{filter:url(#rglow)}
  .bubble{flex:1;min-width:0;position:relative;z-index:2;
    background:linear-gradient(150deg,rgba(18,42,68,.96),rgba(8,19,31,.96));
    border:1px solid var(--acc);border-radius:14px;padding:11px 14px 10px;
    box-shadow:0 16px 44px -28px var(--acc)}
  .bubble::before{content:"";position:absolute;left:-9px;top:34px;width:0;height:0;
    border-top:9px solid transparent;border-bottom:9px solid transparent;border-right:9px solid var(--acc)}
  .bhead{display:flex;align-items:center;gap:8px;margin-bottom:7px;flex-wrap:wrap}
  .bhead b{font-size:12.5px;letter-spacing:3px;color:#DCEBFA}
  .dot{width:7px;height:7px;border-radius:50%;background:var(--acc);box-shadow:0 0 10px var(--acc);
    animation:blip 1.9s ease-in-out infinite}
  .chip{font-family:'JetBrains Mono',monospace;font-size:10px;letter-spacing:.7px;padding:2px 8px;
    border-radius:999px;border:1px solid var(--acc);color:var(--acc);background:rgba(8,19,31,.6)}
  .pokes{margin-left:auto;font-family:'JetBrains Mono',monospace;font-size:10px;color:#7FA6C6}
  .btext{font-size:14px;line-height:1.55;color:#E8F4FF;white-space:pre-wrap;
    max-height:132px;overflow-y:auto;padding-right:8px;scrollbar-width:thin;scrollbar-color:var(--acc) #0B1B2B}
  .btext::-webkit-scrollbar{width:9px}
  .btext::-webkit-scrollbar-track{background:#0B1B2B;border-radius:8px}
  .btext::-webkit-scrollbar-thumb{background:linear-gradient(180deg,var(--acc),#2B7FFF);border-radius:8px;border:2px solid #0B1B2B}
  .btext::-webkit-scrollbar-thumb:hover{background:linear-gradient(180deg,#3FE07A,var(--acc))}
  .bfoot{margin-top:8px;font-size:10.5px;color:#7FA6C6;letter-spacing:.3px;
    border-top:1px dashed #1E4260;padding-top:6px}
  .caret{display:inline-block;width:7px;height:15px;background:var(--acc);vertical-align:-2px;
    animation:caret .7s steps(1) infinite}
  .compact .botwrap{flex:0 0 152px}
  .compact .btext{max-height:76px;font-size:13px}
  .compact .bfoot{display:none}
  .compact .bubble{padding:9px 12px}

  .bob{animation:bob 3.4s ease-in-out infinite;transform-box:view-box;transform-origin:110px 150px}
  .point{animation:point 3.8s ease-in-out infinite;transform-box:view-box;transform-origin:110px 150px}
  .tilt{animation:tilt 4.2s ease-in-out infinite;transform-box:view-box;transform-origin:110px 200px}
  .jump{animation:jump 1.1s ease-in-out infinite;transform-box:view-box;transform-origin:110px 210px}
  .shake{animation:shake .5s ease-in-out infinite;transform-box:view-box;transform-origin:110px 150px}
  .spin{animation:spinbot 2.6s ease-in-out infinite;transform-box:view-box;transform-origin:110px 150px}
  .breathe{animation:breathe 4.6s ease-in-out infinite;transform-box:view-box;transform-origin:110px 210px}
  .bounce{animation:bounce .55s ease-out 1 !important}
  .eyes{animation:blink 5.4s infinite;transform-box:view-box;transform-origin:110px 90px}
  .orbit{animation:orb 26s linear infinite;transform-box:view-box;transform-origin:110px 140px}
  .oi{animation:orbrev 26s linear infinite;transform-box:view-box}
  .gear{animation:orb 9s linear infinite;transform-box:view-box}
  .gearL{transform-origin:58px 88px}
  .gearR{transform-origin:162px 88px;animation-direction:reverse}
  .ant{animation:ant 2.1s ease-in-out infinite}
  .flame{animation:flame .28s steps(2) infinite;transform-box:view-box;transform-origin:110px 206px}
  .hover-ring{animation:orb 12s linear infinite;transform-box:view-box;transform-origin:110px 228px}
  .arm{animation:arm 3.6s ease-in-out infinite;transform-box:view-box;transform-origin:158px 140px}
  .spark{animation:spark .95s ease-out forwards}
  .fxstar{animation:spark 1.4s ease-out infinite}
  .zz{animation:zz 3s ease-in-out infinite}

  @keyframes bob{0%,100%{transform:translateY(0)}50%{transform:translateY(-6px)}}
  @keyframes point{0%,100%{transform:translateY(0) rotate(0)}50%{transform:translateY(-4px) rotate(1.6deg)}}
  @keyframes tilt{0%,100%{transform:rotate(-2.4deg)}50%{transform:rotate(2.4deg)}}
  @keyframes jump{0%,100%{transform:translateY(0) scaleY(1)}30%{transform:translateY(-13px) scaleY(1.05)}60%{transform:translateY(0) scaleY(.96)}}
  @keyframes shake{0%,100%{transform:translateX(0)}25%{transform:translateX(-3.5px)}75%{transform:translateX(3.5px)}}
  @keyframes spinbot{0%,70%,100%{transform:rotate(0)}85%{transform:rotate(360deg)}}
  @keyframes breathe{0%,100%{transform:scale(1)}50%{transform:scale(1.03)}}
  @keyframes bounce{0%{transform:translateY(0) scale(1)}35%{transform:translateY(-16px) scale(1.06)}70%{transform:translateY(0) scale(.95)}100%{transform:translateY(0) scale(1)}}
  @keyframes blink{0%,94%,100%{transform:scaleY(1)}97%{transform:scaleY(.08)}}
  @keyframes orb{to{transform:rotate(360deg)}}
  @keyframes orbrev{to{transform:rotate(-360deg)}}
  @keyframes ant{0%,100%{opacity:.55;r:4}50%{opacity:1;r:6}}
  @keyframes flame{0%{transform:scaleY(1);opacity:.85}100%{transform:scaleY(.72);opacity:.55}}
  @keyframes arm{0%,100%{transform:rotate(0)}50%{transform:rotate(-13deg)}}
  @keyframes spark{0%{opacity:1;transform:translate(0,0) scale(1)}100%{opacity:0;transform:translate(var(--dx),var(--dy)) scale(.2)}}
  @keyframes blip{0%,100%{opacity:.5}50%{opacity:1}}
  @keyframes caret{0%,49%{opacity:1}50%,100%{opacity:0}}
  @keyframes zz{0%{opacity:0;transform:translate(0,0)}30%{opacity:1}100%{opacity:0;transform:translate(10px,-18px)}}
  @media (max-width:560px){
    .stage{flex-direction:column;gap:6px;padding:8px}
    .botwrap{flex:0 0 118px;width:132px}
    .bubble::before{left:26px;top:-9px;border-left:9px solid transparent;border-right:9px solid transparent;
      border-bottom:9px solid var(--acc);border-top:0}
    .btext{max-height:62px;font-size:12.5px}
    .bfoot{display:none}
  }
  @media (prefers-reduced-motion: reduce){
    .bob,.point,.tilt,.jump,.shake,.spin,.breathe,.eyes,.orbit,.oi,.gear,.ant,.flame,.hover-ring,.arm,.fxstar,.zz,.dot{animation:none}
  }
</style>
"""

DEFS = """
<defs>
  <linearGradient id="shell" x1="0" y1="0" x2="0.6" y2="1">
    <stop offset="0%" stop-color="#1B3E5C"/><stop offset="55%" stop-color="#122A44"/><stop offset="100%" stop-color="#0B1D2E"/>
  </linearGradient>
  <linearGradient id="head" x1="0.1" y1="0" x2="0.9" y2="1">
    <stop offset="0%" stop-color="#22506F"/><stop offset="60%" stop-color="#143250"/><stop offset="100%" stop-color="#0D2338"/>
  </linearGradient>
  <linearGradient id="visor" x1="0" y1="0" x2="0.4" y2="1">
    <stop offset="0%" stop-color="#061A28"/><stop offset="100%" stop-color="#020C14"/>
  </linearGradient>
  <linearGradient id="flameg" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0%" stop-color="#FFB020" stop-opacity=".95"/><stop offset="60%" stop-color="#FF3D9A" stop-opacity=".45"/>
    <stop offset="100%" stop-color="#35D6FF" stop-opacity="0"/>
  </linearGradient>
  <filter id="rglow" x="-70%" y="-70%" width="240%" height="240%">
    <feGaussianBlur stdDeviation="3" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>
  </filter>
  <filter id="softblur" x="-60%" y="-60%" width="220%" height="220%"><feGaussianBlur stdDeviation="6"/></filter>
</defs>
"""

JS = """
<script>
(function(){
  try{
    var stage=document.getElementById('stage'), bot=document.getElementById('bot'),
        pupils=document.getElementById('pupils'), btext=document.getElementById('btext'),
        pokeEl=document.getElementById('pokes'), fx=document.getElementById('fx'),
        chip=document.getElementById('chip');
    var FACTS=__FACTS__;
    var START=__START__;
    var reduce=window.matchMedia&&window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    var pokes=START, timer=null, idx=0;

    function type(text){
      if(timer){clearInterval(timer);timer=null;}
      if(reduce){btext.textContent=text;btext.scrollTop=btext.scrollHeight;return;}
      var i=0; btext.textContent='';
      timer=setInterval(function(){
        i+=2; btext.textContent=text.slice(0,i); btext.scrollTop=btext.scrollHeight;
        if(i>=text.length){clearInterval(timer);timer=null;}
      },12);
    }
    function burst(n,colors){
      if(!fx||reduce) return;
      for(var k=0;k<n;k++){
        var c=document.createElementNS('http://www.w3.org/2000/svg','circle');
        var a=Math.random()*Math.PI*2, d=26+Math.random()*40;
        c.setAttribute('cx',110+(Math.random()*30-15)); c.setAttribute('cy',120+(Math.random()*30-15));
        c.setAttribute('r',(1.6+Math.random()*2.4).toFixed(1));
        c.setAttribute('fill',colors[k%colors.length]); c.setAttribute('class','spark');
        c.style.setProperty('--dx',(Math.cos(a)*d).toFixed(1)+'px');
        c.style.setProperty('--dy',(Math.sin(a)*d-18).toFixed(1)+'px');
        fx.appendChild(c);
        (function(node){setTimeout(function(){if(node.parentNode)node.parentNode.removeChild(node);},1000);})(c);
      }
    }
    function say(text,label,colors){
      type(text);
      if(chip&&label) chip.textContent=label;
      burst(10,colors||['#35D6FF','#3FE07A','#FFB020','#FF3D9A']);
      bot.classList.remove('bounce'); void bot.offsetWidth; bot.classList.add('bounce');
    }
    if(btext&&btext.dataset.full) type(btext.dataset.full);

    stage.addEventListener('pointermove',function(e){
      if(!pupils||!bot) return;
      var r=bot.getBoundingClientRect();
      var cx=r.left+r.width/2, cy=r.top+r.height*0.34;
      var dx=Math.max(-1,Math.min(1,(e.clientX-cx)/(r.width*0.85)));
      var dy=Math.max(-1,Math.min(1,(e.clientY-cy)/(r.height*0.85)));
      pupils.setAttribute('transform','translate('+(dx*3.6).toFixed(2)+','+(dy*2.8).toFixed(2)+')');
    });
    stage.addEventListener('pointerleave',function(){
      if(pupils) pupils.setAttribute('transform','translate(0,0)');
    });

    var parts=bot.querySelectorAll('[data-fact]');
    for(var p=0;p<parts.length;p++){
      parts[p].addEventListener('click',function(ev){
        ev.stopPropagation();
        say(this.getAttribute('data-fact'),'фокус узла',['#35D6FF','#2B7FFF','#F3E7D3']);
      });
    }
    bot.addEventListener('click',function(){
      pokes++; if(pokeEl) pokeEl.textContent='тык: '+pokes;
      if(pokes%7===0){
        say('Секретный фокус: a² + b² = c². Возьми катеты 3 и 4 — гипотенуза ровно 5, без всяких дробей. Проверь на клетчатой бумаге!','секрет найден',['#3FE07A','#FFB020','#FF3D9A','#35D6FF']);
        burst(22,['#3FE07A','#FFB020','#FF3D9A','#35D6FF','#F3E7D3']);
      }else{
        idx=(idx+1)%FACTS.length;
        say(FACTS[idx],'математический фокус');
      }
    });
  }catch(e){}
})();
</script>
"""


def _eyes(kind: str, accent: str) -> str:
    lx, rx, cy = 94, 126, 90
    if kind == "happy":
        return (f'<g fill="none" stroke="{accent}" stroke-width="4.2" stroke-linecap="round">'
                f'<path d="M{lx - 10} {cy + 3} q10 -13 20 0"/><path d="M{rx - 10} {cy + 3} q10 -13 20 0"/></g>')
    if kind == "star":
        def star(cx):
            return (f'<path d="M{cx} {cy - 10} L{cx + 3} {cy - 3} L{cx + 10} {cy} L{cx + 3} {cy + 3} '
                    f'L{cx} {cy + 10} L{cx - 3} {cy + 3} L{cx - 10} {cy} L{cx - 3} {cy - 3} Z" fill="{accent}"/>')
        return f'<g filter="url(#rglow)">{star(lx)}{star(rx)}</g>'
    if kind == "cross":
        def cross(cx):
            return (f'<g stroke="{accent}" stroke-width="4" stroke-linecap="round">'
                    f'<line x1="{cx - 7}" y1="{cy - 7}" x2="{cx + 7}" y2="{cy + 7}"/>'
                    f'<line x1="{cx + 7}" y1="{cy - 7}" x2="{cx - 7}" y2="{cy + 7}"/></g>')
        return cross(lx) + cross(rx)
    if kind == "sleep":
        return (f'<g stroke="{accent}" stroke-width="3.4" stroke-linecap="round">'
                f'<line x1="{lx - 8}" y1="{cy}" x2="{lx + 8}" y2="{cy}"/>'
                f'<line x1="{rx - 8}" y1="{cy}" x2="{rx + 8}" y2="{cy}"/></g>'
                f'<text class="zz" x="150" y="62" fill="{accent}" font-size="13">z</text>'
                f'<text class="zz" x="162" y="50" fill="{accent}" font-size="10" style="animation-delay:.9s">z</text>')
    if kind == "oops":
        return (f'<g class="eyes"><g id="pupils">'
                f'<circle cx="{lx}" cy="{cy + 2}" r="5" fill="{accent}"/>'
                f'<circle cx="{rx}" cy="{cy + 2}" r="5" fill="{accent}"/></g>'
                f'<g stroke="{accent}" stroke-width="3" stroke-linecap="round" opacity=".85">'
                f'<line x1="{lx - 9}" y1="{cy - 10}" x2="{lx + 7}" y2="{cy - 6}"/>'
                f'<line x1="{rx + 9}" y1="{cy - 10}" x2="{rx - 7}" y2="{cy - 6}"/></g></g>')
    if kind == "think":
        return (f'<ellipse cx="{lx}" cy="{cy}" rx="10" ry="4.6" fill="#061726" stroke="{accent}" stroke-opacity=".6"/>'
                f'<ellipse cx="{rx}" cy="{cy}" rx="10.5" ry="11.5" fill="#061726" stroke="{accent}" stroke-opacity=".6"/>'
                f'<g id="pupils"><circle cx="{lx}" cy="{cy}" r="3.4" fill="{accent}"/>'
                f'<circle cx="{rx}" cy="{cy}" r="5.6" fill="{accent}"/>'
                f'<circle cx="{rx - 2}" cy="{cy - 2.4}" r="1.9" fill="#EAFBFF"/></g>'
                f'<text class="zz" x="152" y="58" fill="{accent}" font-size="17" font-weight="700">?</text>')
    return (f'<g class="eyes">'
            f'<ellipse cx="{lx}" cy="{cy}" rx="10.5" ry="11.5" fill="url(#visor)" stroke="{accent}" stroke-opacity=".6"/>'
            f'<ellipse cx="{rx}" cy="{cy}" rx="10.5" ry="11.5" fill="url(#visor)" stroke="{accent}" stroke-opacity=".6"/>'
            f'<g id="pupils">'
            f'<circle cx="{lx}" cy="{cy}" r="5.6" fill="{accent}"/><circle cx="{lx - 2}" cy="{cy - 2.4}" r="1.9" fill="#EAFBFF"/>'
            f'<circle cx="{rx}" cy="{cy}" r="5.6" fill="{accent}"/><circle cx="{rx - 2}" cy="{cy - 2.4}" r="1.9" fill="#EAFBFF"/>'
            f'</g></g>')


def _mouth(kind: str, accent: str) -> str:
    if kind == "smile":
        return f'<path d="M100 112 q10 8 20 0" fill="none" stroke="{accent}" stroke-width="3" stroke-linecap="round"/>'
    if kind == "wave":
        return f'<path d="M100 113 q5 -5 10 0 q5 5 10 0" fill="none" stroke="{accent}" stroke-width="2.6" stroke-linecap="round"/>'
    if kind == "small":
        return f'<ellipse cx="110" cy="113" rx="5" ry="3.6" fill="{accent}" fill-opacity=".8"/>'
    return f'<line x1="102" y1="113" x2="118" y2="113" stroke="{accent}" stroke-width="2.6" stroke-linecap="round"/>'


def _gear(cx: float, cy: float, accent: str, cls: str) -> str:
    teeth = "".join(
        f'<rect x="{cx - 2.2}" y="{cy - 12}" width="4.4" height="5" rx="1.2" fill="{accent}" fill-opacity=".8" '
        f'transform="rotate({a} {cx} {cy})"/>' for a in range(0, 360, 45))
    return (f'<g class="gear {cls}">{teeth}'
            f'<circle cx="{cx}" cy="{cy}" r="7.6" fill="#0E2033" stroke="{accent}" stroke-width="1.6"/>'
            f'<circle cx="{cx}" cy="{cy}" r="2.6" fill="{accent}" fill-opacity=".7"/></g>')


def render_robot(mood: str = "ask", message: str = "", done: int = 0, total: int = 0,
                 hint: int = 0, facts: list[str] | None = None, pokes: int = 0,
                 compact: bool = False, subtitle: str = "робот-тьютор · 8 класс") -> str:
    m = MOODS.get(mood, MOODS["ask"])
    acc = m["accent"]
    pool = [f for f in (facts or []) if f] or GENERAL_FACTS
    chest = f"{done}/{total}" if total else "Δ"
    sub = "шаги" if total else "b²−4ac"
    ratio = (done / total) if total else 0.0
    msg = message.strip() or "Привет! Я Дельта. Нажми на меня — покажу математический фокус."
    esc = html.escape(msg)

    orbit_items = [("π", 198, 140), ("√", 154, 64), ("Σ", 66, 64),
                   ("∞", 22, 140), ("Δ", 66, 216), ("±", 154, 216)]
    orbit = "".join(
        f'<g class="oi" style="transform-origin:{x}px {y}px">'
        f'<text x="{x}" y="{y + 4}" text-anchor="middle" font-size="13" fill="{acc}" fill-opacity=".5">{s}</text></g>'
        for s, x, y in orbit_items)

    sparks = ""
    if mood in ("happy", "celebrate"):
        pts = [(48, 60), (176, 66), (36, 150), (188, 152), (72, 34), (150, 30)]
        sparks = "".join(
            f'<circle class="fxstar" cx="{x}" cy="{y}" r="2.6" fill="{["#3FE07A", "#FFB020", "#35D6FF", "#FF3D9A"][i % 4]}" '
            f'style="animation-delay:{i * 0.22:.2f}s"/>' for i, (x, y) in enumerate(pts))

    bot = f"""
<svg viewBox="0 0 220 260" xmlns="http://www.w3.org/2000/svg" font-family="Golos Text, Inter, sans-serif">
  {DEFS}
  <ellipse cx="110" cy="238" rx="46" ry="9" fill="#03101A" opacity=".85" filter="url(#softblur)"/>
  <g class="orbit" opacity=".9">{orbit}</g>
  <g class="hover-ring">
    <ellipse cx="110" cy="228" rx="40" ry="10" fill="none" stroke="{acc}" stroke-opacity=".45"
             stroke-width="1.6" stroke-dasharray="5 6"/>
    <circle cx="150" cy="228" r="2.4" fill="{acc}"/><circle cx="70" cy="228" r="2.4" fill="#FF3D9A"/>
  </g>
  <g id="bot" class="{m['anim']}">
    <path class="flame" d="M99 204 L110 226 L121 204 Z" fill="url(#flameg)"/>
    <g class="part" data-fact="Циркуль в моей руке — главный инструмент геометрии 8 класса: им строят равные отрезки и делят углы пополам.">
      <circle cx="188" cy="120" r="5" fill="#122A44" stroke="#FFB020" stroke-width="1.6"/>
      <line x1="188" y1="122" x2="177" y2="152" stroke="#FFB020" stroke-width="2.6" stroke-linecap="round"/>
      <line x1="188" y1="122" x2="199" y2="152" stroke="#F3E7D3" stroke-width="2.6" stroke-linecap="round"/>
      <circle cx="177" cy="153" r="2" fill="#FF3D9A"/>
    </g>
    <g class="arm">
      <path d="M158 140 Q176 146 186 126" fill="none" stroke="#2B7FFF" stroke-width="7" stroke-linecap="round"/>
      <circle cx="187" cy="124" r="5.4" fill="#143250" stroke="{acc}" stroke-width="1.6"/>
    </g>
    <g class="part" data-fact="Линейка слева напомнит: длина всегда неотрицательна. Поэтому из c² = 169 берём только положительный корень.">
      <path d="M62 140 Q44 160 40 182" fill="none" stroke="#2B7FFF" stroke-width="7" stroke-linecap="round"/>
      <circle cx="40" cy="184" r="5.4" fill="#143250" stroke="{acc}" stroke-width="1.6"/>
      <g transform="rotate(-14 34 196)">
        <rect x="26" y="176" width="11" height="40" rx="3" fill="#0E2033" stroke="#F3E7D3" stroke-width="1.3"/>
        <g stroke="#F3E7D3" stroke-width="1" opacity=".8">
          <line x1="26" y1="184" x2="31" y2="184"/><line x1="26" y1="192" x2="33" y2="192"/>
          <line x1="26" y1="200" x2="31" y2="200"/><line x1="26" y1="208" x2="33" y2="208"/>
        </g>
      </g>
    </g>
    <rect class="shell" x="66" y="128" width="88" height="76" rx="18" fill="url(#shell)" stroke="{acc}" stroke-width="1.8"/>
    <g opacity=".55" stroke="{acc}" stroke-width="1"><line x1="72" y1="188" x2="148" y2="188"/></g>
    <circle cx="73" cy="135" r="1.8" fill="{acc}" opacity=".7"/><circle cx="147" cy="135" r="1.8" fill="{acc}" opacity=".7"/>
    <circle cx="73" cy="197" r="1.8" fill="{acc}" opacity=".7"/><circle cx="147" cy="197" r="1.8" fill="{acc}" opacity=".7"/>
    <g class="part" data-fact="На моём экране живёт дискриминант: D = b² − 4ac. Его знак решает, сколько у уравнения действительных корней.">
      <rect x="80" y="142" width="60" height="34" rx="8" fill="#04121C" stroke="{acc}" stroke-width="1.4"/>
      <text x="110" y="160" text-anchor="middle" font-size="15" font-weight="700" fill="{acc}"
            font-family="JetBrains Mono, monospace">{html.escape(chest)}</text>
      <text x="110" y="171" text-anchor="middle" font-size="7.5" fill="#7FA6C6" letter-spacing="1">{html.escape(sub)}</text>
      <rect x="84" y="180" width="52" height="4" rx="2" fill="#0B1B2B"/>
      <rect x="84" y="180" width="{52 * ratio:.1f}" height="4" rx="2" fill="{acc}"/>
    </g>
    <circle cx="148" cy="196" r="7" fill="#0B1B2B" stroke="#3FE07A" stroke-width="1.2"/>
    <text x="148" y="199.5" text-anchor="middle" font-size="8" fill="#3FE07A" font-weight="700">8</text>
    <rect x="100" y="118" width="20" height="12" rx="4" fill="#0E2033" stroke="{acc}" stroke-width="1.2"/>
    {_gear(58, 88, acc, "gearL")}
    {_gear(162, 88, acc, "gearR")}
    <rect class="shell" x="62" y="56" width="96" height="66" rx="20" fill="url(#head)" stroke="{acc}" stroke-width="1.8"/>
    <rect x="72" y="70" width="76" height="40" rx="14" fill="url(#visor)" stroke="{acc}" stroke-opacity=".5" stroke-width="1.2"/>
    {_eyes(m['eye'], acc)}
    {_mouth(m['mouth'], acc)}
    <g class="part" data-fact="Антенна ловит π — число, которое нельзя записать обычной дробью. В 8 классе оно живёт в теме «Окружность».">
      <line x1="110" y1="56" x2="110" y2="34" stroke="{acc}" stroke-width="2.2" stroke-linecap="round"/>
      <circle class="ant" cx="110" cy="30" r="5" fill="{acc}" filter="url(#rglow)"/>
      <text x="110" y="20" text-anchor="middle" font-size="13" fill="#F3E7D3">π</text>
    </g>
    {sparks}
    <g id="fx"></g>
  </g>
</svg>"""

    facts_json = json.dumps(pool[:10], ensure_ascii=False).replace("</", "<\\/")
    js = JS.replace("__FACTS__", facts_json).replace("__START__", str(int(pokes)))
    cls = "stage compact" if compact else "stage"
    return (CSS + f'<div class="{cls}" id="stage" style="--acc:{acc}">'
            f'<div class="botwrap">{bot}</div>'
            f'<div class="bubble"><div class="bhead"><span class="dot"></span><b>ДЕЛЬТА</b>'
            f'<span class="chip" id="chip">{html.escape(m["chip"])}</span>'
            f'<span class="pokes" id="pokes">тык: {int(pokes)}</span></div>'
            f'<div class="btext" id="btext" data-full="{esc}">{esc}</div>'
            f'<div class="bfoot">{html.escape(subtitle)} · нажми на робота или на его циркуль, линейку, антенну и экран</div>'
            f'</div></div>' + js)