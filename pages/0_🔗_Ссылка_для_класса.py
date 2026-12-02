"""Публичная ссылка на ПОЛИС: адрес, QR-код, статус деплоя."""
from __future__ import annotations

import html
import os
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

from core.gigachat_client import GigaChatClient
from rag.store import VectorStore
from rag.textbooks import get as get_book, list_textbooks

st.set_page_config(page_title="ПОЛИС · ссылка для класса", page_icon="🔗", layout="wide")
css = Path("assets/theme.css")
if css.exists():
    st.markdown(f"<style>{css.read_text(encoding='utf-8')}</style>", unsafe_allow_html=True)
st.markdown("""<style>
.linkcard{border:1px solid #1E4260;border-left:3px solid #35D6FF;border-radius:16px;padding:20px 24px;
  background:radial-gradient(600px 240px at 12% 0%,rgba(53,214,255,.14),transparent 62%),
             linear-gradient(140deg,#0E2033,#08131F 65%,#0C2033);position:relative;overflow:hidden}
.linkcard::after{content:"";position:absolute;inset:0;pointer-events:none;
  background:repeating-linear-gradient(0deg,transparent,transparent 23px,rgba(53,214,255,.05) 24px),
             repeating-linear-gradient(90deg,transparent,transparent 23px,rgba(53,214,255,.05) 24px)}
.linkcard h2{margin:0 0 6px;font-size:26px;letter-spacing:3px;color:#E6F1FF}
.linkcard p{margin:0;color:#8FB6D6;font-size:13px}
.url{font-family:'JetBrains Mono',monospace;font-size:19px;color:#3FE07A;word-break:break-all;
  margin:14px 0 0;padding:14px 16px;border:1px dashed rgba(63,224,122,.45);border-radius:12px;
  background:rgba(8,19,31,.72);position:relative;z-index:2}
.qrbox{border:1px solid #1E4260;border-radius:16px;padding:16px;background:#0A1826;text-align:center}
.qrbox svg{width:100%;max-width:260px;height:auto}
.qrcap{font-family:'JetBrains Mono',monospace;font-size:11px;color:#7FA6C6;letter-spacing:1px;margin-top:10px}
.stepcard{border:1px solid #1E4260;border-radius:12px;padding:14px 16px;background:#12233A;height:100%}
.stepcard b{display:block;color:#35D6FF;font-size:12px;letter-spacing:1.4px;margin-bottom:6px}
.stepcard span{color:#DCEBFA;font-size:13.5px;line-height:1.5}
</style>""", unsafe_allow_html=True)

SAVE = Path("data/public_url.txt")


def detect_url() -> str:
    env = os.getenv("PUBLIC_URL", "").strip()
    if env:
        return env.rstrip("/")
    if SAVE.exists():
        saved = SAVE.read_text(encoding="utf-8").strip()
        if saved:
            return saved.rstrip("/")
    try:
        h = st.context.headers
        host = h.get("X-Forwarded-Host") or h.get("Host") or ""
        proto = h.get("X-Forwarded-Proto") or "https"
        if host and "localhost" not in host and "127.0.0.1" not in host:
            return f"{proto}://{host}".rstrip("/")
    except Exception:
        pass
    return "http://localhost:8501"


def qr_svg(text: str) -> str:
    try:
        import qrcode
    except Exception:
        return ""
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=1, border=3)
    qr.add_data(text)
    qr.make(fit=True)
    m = qr.get_matrix()
    n = len(m)
    cell = 8
    finders = [(0, 0), (0, n - 7), (n - 7, 0)]

    def in_finder(r, c):
        return any(fr <= r < fr + 7 and fc <= c < fc + 7 for fr, fc in finders)

    rects = []
    for r, row in enumerate(m):
        for c, on in enumerate(row):
            if not on:
                continue
            color = "#3FE07A" if in_finder(r, c) else "#35D6FF"
            rects.append(f'<rect x="{c * cell}" y="{r * cell}" width="{cell - 1}" height="{cell - 1}" '
                         f'rx="2" fill="{color}"/>')
    size = n * cell
    return (f'<svg viewBox="0 0 {size} {size}" xmlns="http://www.w3.org/2000/svg">'
            f'<rect width="{size}" height="{size}" rx="14" fill="#08131F"/>' + "".join(rects) + "</svg>")


@st.cache_resource
def get_client() -> GigaChatClient:
    return GigaChatClient()


@st.cache_resource
def get_store(_c) -> VectorStore:
    return VectorStore.load(_c)


client = get_client()
store = get_store(client)
books = list_textbooks()
url = detect_url()

st.markdown("""<div class="linkcard"><h2>ССЫЛКА ДЛЯ КЛАССА</h2>
<p>Один адрес — ученик, учитель и родитель открывают ПОЛИС в браузере без установки.</p></div>""",
            unsafe_allow_html=True)
st.markdown(f'<div class="url">{html.escape(url)}</div>', unsafe_allow_html=True)

c1, c2 = st.columns([1.35, 1])
with c1:
    st.code(url, language="text")
    components.html(f"""
    <button id="cp" style="width:100%;padding:12px 16px;border-radius:10px;cursor:pointer;
      border:1px solid rgba(63,224,122,.5);background:linear-gradient(180deg,#14401F,#0C2A16);
      color:#B9F5CF;font:600 14px 'Golos Text',Inter,sans-serif;letter-spacing:.6px">
      📋 Скопировать ссылку</button>
    <script>
      const b=document.getElementById('cp');
      b.onclick=async()=>{{
        const t={url!r};
        try{{await navigator.clipboard.writeText(t);b.textContent='✔ Скопировано';}}
        catch(e){{
          const a=document.createElement('textarea');a.value=t;document.body.appendChild(a);
          a.select();document.execCommand('copy');a.remove();b.textContent='✔ Скопировано';
        }}
        setTimeout(()=>b.textContent='📋 Скопировать ссылку',1800);
      }};
    </script>""", height=64)
    st.link_button("🚀 Открыть ПОЛИС в новой вкладке", url, use_container_width=True)

    st.markdown("### Адрес вручную")
    manual = st.text_input("Публичный адрес деплоя", value=url,
                           placeholder="https://polis.example.ru", label_visibility="collapsed")
    a, b = st.columns(2)
    with a:
        if st.button("💾 Сохранить адрес", use_container_width=True):
            SAVE.parent.mkdir(parents=True, exist_ok=True)
            SAVE.write_text(manual.strip().rstrip("/"), encoding="utf-8")
            st.toast("Адрес сохранён")
            st.rerun()
    with b:
        if st.button("🔄 Определить автоматически", use_container_width=True):
            if SAVE.exists():
                SAVE.unlink()
            st.rerun()

with c2:
    svg = qr_svg(url)
    if svg:
        st.markdown(f'<div class="qrbox">{svg}<div class="qrcap">НАВЕДИ КАМЕРУ ТЕЛЕФОНА</div></div>',
                    unsafe_allow_html=True)
        st.download_button("⬇️ Скачать QR (SVG)", svg.encode("utf-8"), "polis-qr.svg", "image/svg+xml",
                           use_container_width=True)
    else:
        st.info("QR недоступен: установи пакет qrcode.")

st.markdown("### Статус деплоя")
if st.button("🔌 Проверить GigaChat", use_container_width=True):
    st.session_state.h = client.healthcheck()
h = st.session_state.get("h")
stats = store.stats()
school = None
try:
    from core import game_state as gs
    s = gs.load()
    sb = s.get("settings", {}).get("school_book")
    school = get_book(sb) if sb else None
except Exception:
    pass

t1, t2, t3, t4 = st.columns(4)
t1.metric("GigaChat", "MOCK" if client.mock else ("LIVE" if h and h["ok"] else "ключ есть"))
t2.metric("Отклик API", f"{h['latency_ms']} мс" if h and h["ok"] else "—")
t3.metric("RAG-чанков", stats["чанков"])
t4.metric("Учебников", stats["учебников"])
if h and not h["ok"]:
    st.warning(h["error"])
st.caption(f"Учебник школы: {school['title'] if school else 'базовый корпус'} · "
           f"эмбеддинги: {stats['бэкенд']} · TLS: "
           f"{'НУЦ Минцифры' if isinstance(client._verify, str) else 'dev-режим'}")

st.markdown("### Как зайти")
s1, s2, s3 = st.columns(3)
with s1:
    st.markdown('<div class="stepcard"><b>ШАГ 1 · УЧЕНИК</b><span>Открывает ссылку, роль «Ученик», '
                'берёт заказ в городе и решает по шагам с Дельтой.</span></div>', unsafe_allow_html=True)
with s2:
    st.markdown('<div class="stepcard"><b>ШАГ 2 · УЧИТЕЛЬ</b><span>Роль «Учитель», грузит школьный учебник, '
                'агент разбирает его на блоки, темы и задачи.</span></div>', unsafe_allow_html=True)
with s3:
    st.markdown('<div class="stepcard"><b>ШАГ 3 · РОДИТЕЛЬ</b><span>Роль «Родитель», видит самостоятельность, '
                'инспекции знания и лимит экранного времени.</span></div>', unsafe_allow_html=True)