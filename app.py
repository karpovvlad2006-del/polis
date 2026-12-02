"""ПОЛИС · игровой ИИ-тьютор 8 класса.
Знак Сбера, зелёная палитра, кабинет ученика с ачивками и рейтингом,
рабочие назначения учителя, разбор школьного учебника, тематические экспедиции."""
from __future__ import annotations

import html
import random
import time
from pathlib import Path

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from agents.guardian import inspect as guard_inspect
from agents.methodist import Methodist
from agents.tutor import Tutor
from core import achievements as ACH
from core import choices as CH
from core import expeditions as EX
from core import figures as FG
from core import game_state as gs
from core import praise
from core.brand import FOOT, sber_mark
from core.city import render_building, render_city
from core.gigachat_client import GigaChatClient
from core.knowledge_graph import BY_ID, NODES, as_dataframe, prereqs
from core.lexicon import topic_words
from core.mathcheck import check_answer, evaluate
from core.robot import GENERAL_FACTS, render_robot
from core.sfx import wav
from rag import parser as PS
from rag.store import VectorStore
from rag.textbooks import (delete_textbook, ensure_settings, get as get_book, list_textbooks,
                           raw_text, save_parsed, save_upload)

st.set_page_config(page_title="ПОЛИС · ИИ-тьютор 8 класс", page_icon="🏛", layout="wide")
css = Path("assets/theme.css")
if css.exists():
    st.markdown(f"<style>{css.read_text(encoding='utf-8')}</style>", unsafe_allow_html=True)


@st.cache_resource
def get_client() -> GigaChatClient:
    return GigaChatClient()


@st.cache_resource
def get_store(_c) -> VectorStore:
    return VectorStore.load(_c)


client = get_client()
store = get_store(client)
methodist = Methodist(client, store)
tutor = Tutor(client, store)
state = gs.load()
ensure_settings(state)
profile = gs.me(state)
BOOKS = list_textbooks()
SCHOOL = state["settings"].get("school_book")
SCHOOL_TB = get_book(SCHOOL) if SCHOOL else None
ASSIGN = state.setdefault("assignments", [])

S = st.session_state
for k, v in {"quest": None, "event": None, "ev_id": 0, "played": 0, "shift_start": time.time(),
             "focus": None, "last_upload": None, "inspect_task": None, "pokes": 0,
             "bot_mood": "idle", "bot_line": "", "sound": state["settings"]["sound"],
             "used_tasks": [], "parse_msg": None, "ex_theme": "finance"}.items():
    S.setdefault(k, v)

HINT_NAMES = {0: "ориентир", 1: "понятие", 2: "действие", 3: "структура", 4: "аналогия"}
GREETINGS = ["Привет! Я Дельта. Ответов не выдаю — задаю вопросы, от которых здание растёт.",
             "На связи Дельта. Выбери заказ — построим объект из твоих шагов.",
             "Дельта в деле. Нажми на меня или на мой циркуль — покажу математический фокус."]


def sfx(kind):
    S.ev_id += 1
    S.event = {"kind": kind, "id": S.ev_id}


def reindex():
    VectorStore.build(client).save()
    get_store.clear()


def resolve_book(skill_id, selected):
    if SCHOOL and get_book(SCHOOL):
        return SCHOOL
    subject = BY_ID.get(skill_id, {}).get("subject")
    for b in BOOKS:
        if b.get("subject") == subject:
            return b["id"]
    return selected


def book_label(skill_id):
    if SCHOOL_TB:
        for ch in SCHOOL_TB.get("chapters", []):
            for sk in ch.get("skills", []):
                if sk.get("skill_id") == skill_id:
                    return f'{ch["title"]} · {sk.get("book_title", sk["title"])}'
    return BY_ID.get(skill_id, {}).get("chapter", "")


def book_seq(skill_id, default):
    if SCHOOL_TB and state["settings"].get("follow_book"):
        for ch in SCHOOL_TB.get("chapters", []):
            for sk in ch.get("skills", []):
                if sk.get("skill_id") == skill_id:
                    return sk.get("sequence", default)
    return default


def assign_of(skill_id):
    for x in reversed(ASSIGN):
        if x.get("skill") == skill_id:
            return x
    return None


def skill_title(sid):
    return BY_ID.get(sid, {}).get("title") or ("Экспедиция" if sid == "expedition" else sid)


def bot_facts(task, tb, skill=None):
    sid = skill or (task or {}).get("skill_id") or "quad_eq"
    out = [c["text"][:227] for c in store.search(f"{BY_ID.get(sid, {}).get('title', sid)} правило",
                                                k=6, skill_id=sid) if c["kind"] == "theory"]
    bank = list(GENERAL_FACTS)
    random.Random(int(time.time() // 60)).shuffle(bank)
    return list(dict.fromkeys(out + bank))[:10]


def city_progress():
    p = dict(profile["mastery"])
    q = S.quest
    if q and not q.get("expedition") and q["stage"] in ("solve", "handover", "twin"):
        p[q["skill"]] = max(p.get(q["skill"], 0.0),
                            min(0.95, sum(q["steps_ok"]) / max(1, len(q["steps_ok"])) * 0.9))
    return p


def next_undone(q):
    for i, ok in enumerate(q["steps_ok"]):
        if not ok:
            return i
    return len(q["steps_ok"])


def set_bot(q, mood, line):
    q["mood"], q["bot_line"] = mood, line


def hist(q):
    return [m["text"] for m in q["chat"] if m.get("role") == "tutor"]


def start_quest(sid, tb, diff, expedition=False, theme=None):
    book = tb if not expedition else None
    task = methodist.generate_task(sid if not expedition else "expedition", book, diff,
                                   off_program=expedition, theme=theme,
                                   prefer_book=bool(SCHOOL and not expedition), used=S.used_tasks)
    if task.get("unavailable"):
        st.toast("По этой теме нет проверенной задачи — выбери соседний заказ.")
        return False
    q = {"skill": task.get("skill_id", sid), "task": task, "stage": "solve",
         "steps_ok": [False] * len(task["steps"]), "assist": [False] * len(task["steps"]),
         "idx": 0, "hint": 0, "stuck": 0, "fails": 0, "ho_tries": 0, "chat": [], "twin": None,
         "analogue": None, "grade": None, "flash": None, "choices": {}, "picked": {},
         "started": time.time(), "expedition": bool(expedition), "mood": "ask", "bot_line": ""}
    opening = tutor.opening(task, q["chat"])
    q["chat"].append({"role": "tutor", "text": opening, "hint": 0})
    set_bot(q, "ask", opening)
    S.quest, S.focus = q, q["skill"]
    gs.log(state, "start", q["skill"], 0,
           ("экспедиция: " + task.get("theme_label", "")) if expedition else task["prompt"][:80])
    sfx("start")
    return True


def exit_quest(reason="выход в город"):
    if S.quest:
        gs.log(state, "abandon", S.quest["skill"], S.quest["hint"], reason)
    S.quest = None
    S.bot_mood, S.bot_line = "idle", random.choice(GREETINGS)
    sfx("hello")
    st.rerun()


def ensure_choices(q, task, key, idx=None):
    if key not in q["choices"]:
        q["choices"][key] = CH.final_choices(task) if idx is None else CH.step_choices(task, idx)
    return q["choices"][key]


def credit_step(q, i, label, comeback=False):
    q["steps_ok"][i] = True
    q["idx"] = next_undone(q)
    q["stuck"] = 0
    q["flash"] = {"kind": "ok", "text": praise.line("comeback" if comeback else "step", hist(q))}
    gs.log(state, "step", q["skill"], q["hint"], label)
    sfx("step")


def finish_quest(q):
    if q.get("expedition"):
        gs.log(state, "complete", q["skill"], q["hint"], "экспедиция пройдена")
        gs.award(state, "complete")
        for src in q["task"].get("sources", []):
            if src not in S.used_tasks:
                S.used_tasks.append(src)
        q["stage"] = "done"
        set_bot(q, "celebrate", praise.line("complete", hist(q)))
        q["flash"] = None
        sfx("complete")
        return
    gs.log(state, "twin", q["skill"], q["hint"], "близнец решён")
    gs.complete_skill(state, q["skill"], q["hint"])
    for src in q["task"].get("sources", []):
        if src not in S.used_tasks:
            S.used_tasks.append(src)
    q["stage"] = "done"
    S.focus = q["skill"]
    set_bot(q, "celebrate", praise.line("complete", hist(q)))
    q["flash"] = None
    sfx("complete")


def accept_handover(q, text):
    grade = tutor.grade_handover(q["task"], text, q["ho_tries"])
    q["grade"] = grade
    if grade["accept"]:
        gs.log(state, "handover", q["skill"], q["hint"], f"{grade['verdict']} · {grade['score']}/3")
        if q.get("expedition"):
            finish_quest(q)
            return
        with st.spinner("Дельта готовит контрольную задачу-близнец…"):
            q["twin"] = methodist.twin(q["task"], q["task"].get("difficulty", 2))
        q["stage"] = "twin"
        q["choices"].pop("twin", None)
        lead = praise.line("handover", hist(q))
        q["flash"] = {"kind": "ok", "text": f"{lead} {grade['verdict']}"}
        set_bot(q, "ask", f"{lead} Последняя проверка — задача-близнец.")
        sfx("handover")
    else:
        q["ho_tries"] += 1
        q["flash"] = {"kind": "warn", "text": grade["feedback"]}
        set_bot(q, "oops", grade["feedback"])
        sfx("miss")


def push_help(text):
    q = S.quest
    q["chat"].append({"role": "student", "text": text})
    q["hint"] = min(4, q["hint"] + 1)
    q["stuck"] += 1
    with st.spinner("Дельта подбирает объяснение…"):
        r = tutor.reply(q["task"], q["idx"], q["hint"], q["chat"], text, {"kind": "help", "recognized": ""},
                        None, intent="help", choice=q["task"].get("answer_mode") == "choice")
    q["chat"].append({"role": "tutor", "text": r["reply"], "hint": q["hint"]})
    set_bot(q, "think", r["reply"])
    q["flash"] = {"kind": "info", "text": f"Подсказка H{q['hint']} · {HINT_NAMES[q['hint']]}"}
    gs.log(state, "hint", q["skill"], q["hint"], "запрос помощи")
    sfx("hint")
    st.rerun()


# ─────────────────────────── ШАПКА ───────────────────────────
lvl, floor, nxt = gs.level_of(profile["xp"])
mins = (time.time() - S.shift_start) / 60
limit = state["settings"]["screen_limit"]
shift_cls = "ok" if mins < limit * .75 else ("warn" if mins < limit else "bad")
school_chip = (f'<span class="chipx ok">Учебник школы <b>{html.escape(SCHOOL_TB["title"][:22])}</b></span>'
               if SCHOOL_TB else '<span class="chipx">Учебник <b>базовый корпус</b></span>')
st.markdown(f"""<div class="topbar">
  <div class="brand">
    <svg width="38" height="38" viewBox="0 0 40 40"><polygon points="20,4 36,13 20,22 4,13" fill="#14602A" stroke="#3FE07A" stroke-width="1.4"/>
    <polygon points="4,13 20,22 20,36 4,27" fill="#10241C" stroke="#A4E22F" stroke-width="1.4"/>
    <polygon points="36,13 20,22 20,36 36,27" fill="#0C1F16" stroke="#21A038" stroke-width="1.4"/></svg>
    <div><h1>ПОЛИС</h1><p>Город, который ты строишь умом · математика 8 класс</p></div>
    {sber_mark(24, .78)}
  </div>
  <div class="chips">{school_chip}
    <span class="chipx">Уровень <b>{lvl}</b></span>
    <span class="chipx">XP <b>{profile['xp']}</b> / {nxt}</span>
    <span class="chipx {shift_cls}">Смена <b>{mins:.0f}</b> / {limit} мин</span>
    <span class="chipx {'ok' if not client.mock else 'warn'}">{'GigaChat LIVE' if not client.mock else 'MOCK-режим'}</span>
  </div></div>""", unsafe_allow_html=True)

c_role, c_sound, _ = st.columns([6, 1.4, 1.6])
with c_role:
    role = st.radio("Роль", ["🧑‍🎓 Ученик", "🏆 Мой кабинет", "👩‍🏫 Учитель", "👨‍👩‍👧 Родитель"],
                    horizontal=True, label_visibility="collapsed", key="role")
with c_sound:
    if st.button("🔊 Звук вкл" if S.sound else "🔇 Звук выкл", use_container_width=True):
        S.sound = not S.sound
        state["settings"]["sound"] = S.sound
        gs.save(state)
        st.rerun()

if S.sound and S.event and S.event["id"] != S.played:
    st.audio(wav(S.event["kind"]), format="audio/wav", autoplay=True)
    S.played = S.event["id"]

# ─────────────────────────── САЙДБАР ───────────────────────────
with st.sidebar:
    if S.quest and st.button("🏙 Выйти в город", use_container_width=True, key="exit_sb"):
        exit_quest("выход через сайдбар")
    st.markdown("### 📚 Учебники")
    tb_id = None
    if BOOKS:
        tb_id = st.selectbox("Программа класса", [b["id"] for b in BOOKS],
                             format_func=lambda i: next(b["title"] for b in BOOKS if b["id"] == i))
    up = st.file_uploader("Быстрая загрузка (JSON / TXT / PDF)", type=["json", "txt", "pdf"])
    if up is not None and S.last_upload != up.name:
        try:
            info = save_upload(up.name, up.getvalue())
            reindex()
            S.last_upload = up.name
            st.toast("Файл принят. Разбор по темам — в кабинете учителя.")
            st.rerun()
        except Exception as e:
            st.error(str(e))
    st.caption(f"Индекс: {store.stats()['чанков']} чанков · {store.stats()['бэкенд']}")
    if st.button("♻️ Пересобрать индекс", use_container_width=True):
        reindex()
        st.rerun()
    st.divider()
    st.markdown("### 🔌 GigaChat")
    if st.button("Проверить связь", use_container_width=True):
        S.health = client.healthcheck()
    if "health" in S:
        h = S.health
        if h["ok"]:
            st.success(f"OK · {h['latency_ms']} мс")
            client.model = st.selectbox("Модель", h["models"],
                                        index=h["models"].index(client.model) if client.model in h["models"] else 0)
        else:
            st.error(h.get("error", "Ошибка"))
    st.caption(f"Токенов за сессию: {client.total_tokens}")
    st.divider()
    if st.button("🗑 Сбросить мой прогресс", use_container_width=True):
        gs.reset_me(state)
        S.quest = None
        S.used_tasks = []
        st.rerun()
    if st.button("⏱ Новая смена", use_container_width=True):
        S.shift_start = time.time()
        st.rerun()

# ─────────────────────────── УЧЕНИК ───────────────────────────
if role.startswith("🧑"):
    q = S.quest
    if mins >= limit:
        components.html(render_robot(mood="sleep", pokes=S.pokes, compact=True,
                                     message="Смена окончена — мне тоже нужна подзарядка. Прогресс сохранён.",
                                     facts=GENERAL_FACTS), height=200, scrolling=False)
        if st.button("Завершить смену и вернуться в город"):
            S.shift_start = time.time()
            S.quest = None
            st.rerun()
        st.stop()

    if q is None:
        prog = city_progress()
        built = sum(1 for v in prog.values() if v >= 1)
        a = gs.analytics(profile)
        st.markdown(f"""<div class="tiles">
          <div class="tile g"><span>Объектов сдано</span><b>{built}/{len(NODES)}</b></div>
          <div class="tile"><span>Мастерство города</span><b>{a['mastery']}%</b></div>
          <div class="tile a"><span>Самостоятельность</span><b>{a['independent']}%</b></div>
          <div class="tile m"><span>Задач решено</span><b>{len(S.used_tasks)}</b></div></div>""",
                    unsafe_allow_html=True)
        if ASSIGN:
            x = ASSIGN[-1]
            node = BY_ID.get(x["skill"])
            if node and prog.get(x["skill"], 0) < 1:
                st.markdown(f'<div class="bookhead"><h4>👩‍🏫 Учитель назначил: {html.escape(node["title"])}</h4>'
                            f'<p>{html.escape(x.get("note") or "Тема идёт по плану класса.")}</p></div>',
                            unsafe_allow_html=True)
                if st.button("🧱 Взять назначенный заказ", use_container_width=True):
                    with st.spinner("Берём задачу из учебника…"):
                        start_quest(x["skill"], tb_id, 2)
                    st.rerun()
        if SCHOOL_TB:
            cov = PS.coverage(SCHOOL_TB)
            st.markdown(f'<div class="bookhead"><h4>📘 Идём по учебнику: {html.escape(SCHOOL_TB["title"])}</h4>'
                        f'<p>{cov["blocks"]} блоков · {cov["topics"]} тем · {cov["tasks"]} задач из книги · '
                        f'порядок: {"как в учебнике" if state["settings"]["follow_book"] else "по графу знаний"}</p></div>',
                        unsafe_allow_html=True)
        assigned = {x["skill"] for x in ASSIGN}
        cands = [n for n in NODES if prog.get(n["id"], 0) < 1
                 and (all(prog.get(p, 0) >= 1 for p in prereqs(n["id"])) or not prereqs(n["id"]))]
        cands.sort(key=lambda n: (n["id"] not in assigned, book_seq(n["id"], 99)))
        rec = cands[0] if cands else None
        rc1, rc2 = st.columns([1.5, 1])
        with rc1:
            line = S.bot_line or random.choice(GREETINGS)
            if rec:
                line += f"\n\nРекомендую «{rec['building']}»: {book_label(rec['id'])}."
            components.html(render_robot(mood=S.bot_mood, message=line, pokes=S.pokes, compact=True,
                                         facts=bot_facts(None, tb_id, rec["id"] if rec else None)),
                            height=215, scrolling=False)
        with rc2:
            st.markdown('<div class="botlabel">Что делать дальше</div>', unsafe_allow_html=True)
            if rec:
                an = assign_of(rec["id"])
                note = f'<br>👩‍🏫 {html.escape(an["note"])}' if an and an.get("note") else ""
                st.markdown(f'<div class="card"><h4>{rec["building"]}: {rec["title"]}</h4>'
                            f'<p>{html.escape(book_label(rec["id"]))}{note}</p></div>', unsafe_allow_html=True)
                b1, b2 = st.columns(2)
                with b1:
                    if st.button("🧱 Взять заказ", use_container_width=True):
                        with st.spinner("Берём задачу из учебника…"):
                            start_quest(rec["id"], tb_id, 2)
                        st.rerun()
                with b2:
                    if st.button("🎲 Фокус Дельты", use_container_width=True):
                        S.pokes += 1
                        S.bot_mood, S.bot_line = "think", random.choice(bot_facts(None, tb_id, rec["id"]))
                        sfx("fact")
                        st.rerun()
        components.html(render_city(prog, focus=S.focus,
                                    event="complete" if S.event and S.event["kind"] == "complete" else None),
                        height=560, scrolling=False)
        tab1, tab2 = st.tabs(["📐 Заказы бюро", "🧭 Экспедиции"])
        with tab1:
            order = sorted(NODES, key=lambda n: (n["id"] not in assigned, book_seq(n["id"], n["x"] + n["y"] + 50)))
            cols = st.columns(3)
            for i, node in enumerate(order):
                sid = node["id"]
                frac = prog.get(sid, 0.0)
                unlocked = all(prog.get(p, 0) >= 1 for p in prereqs(sid)) or not prereqs(sid)
                cls = "built" if frac >= 1 else ("" if unlocked else "locked")
                mode = "варианты 1 из 4" if CH.is_choice_task({"skill_id": sid}) else "чертёж + ввод"
                an = assign_of(sid)
                with cols[i % 3]:
                    badge = '<span class="tag exp">назначено учителем</span>' if an else ""
                    st.markdown(f'<div class="card {cls}"><h4>{node["building"]}: {node["title"]}</h4>'
                                f'<p>{badge}<span class="tag">{round(frac * 100)}%</span>'
                                f'<span class="tag">{mode}</span><br>{html.escape(book_label(sid))}'
                                f'{"<br>👩‍🏫 " + html.escape(an["note"]) if an and an.get("note") else ""}</p></div>',
                                unsafe_allow_html=True)
                    diff = st.select_slider("Сложность", [1, 2, 3], 2, key=f"d_{sid}", label_visibility="collapsed")
                    if st.button("Взять заказ", key=f"take_{sid}", disabled=not unlocked, use_container_width=True):
                        with st.spinner("Берём задачу из учебника…"):
                            start_quest(sid, tb_id, diff)
                        st.rerun()
        with tab2:
            if not state["settings"]["expeditions"]:
                st.markdown('<div class="card warn"><h4>Экспедиции отключены родителем</h4></div>',
                            unsafe_allow_html=True)
            else:
                st.caption("Вне школьной программы: не влияет на отметку и не попадает в аналитику учителя. "
                           "Каждая тема берёт задачи только из своего банка.")
                cols = st.columns(4)
                for i, (k, m) in enumerate(EX.THEMES.items()):
                    c = EX.counts(k)
                    with cols[i]:
                        st.markdown(f'<div class="card {"built" if S.get("ex_theme") == k else ""}">'
                                    f'<h4>{m["short"]}</h4><p>{m["desc"]}<br>'
                                    f'<span class="tag">{c["total"]} задач</span>'
                                    f'<span class="tag">d1:{c["d1"]} d2:{c["d2"]} d3:{c["d3"]}</span></p></div>',
                                    unsafe_allow_html=True)
                        if st.button(f"Выбрать: {m['short']}", key=f"ex_{k}", use_container_width=True):
                            S.ex_theme = k
                            st.rerun()
                theme_key = S.get("ex_theme", "finance")
                diff = st.select_slider("Сложность экспедиции", [1, 2, 3], 2, key="ex_diff")
                st.caption(f"Источник банка: {EX.THEMES[theme_key]['source']}. "
                           f"Задачи не повторяются, пока не пройдёшь весь банк темы.")
                if st.button("🚀 Отправиться в экспедицию", use_container_width=True):
                    with st.spinner("Подбираем задачу из банка темы…"):
                        start_quest("expedition", tb_id, diff, expedition=True, theme=theme_key)
                    st.rerun()

    else:
        task = q["task"]
        if task.get("off_program"):
            node = {"building": "Экспедиция", "title": task.get("theme_label", "Экспедиция"),
                    "subject": "Вне программы", "chapter": task.get("source_note", ""),
                    "h": 1.6, "x": 0, "y": 0}
        else:
            node = BY_ID.get(q["skill"], NODES[0])
        steps = task["steps"]
        done = sum(q["steps_ok"])
        frac = done / max(1, len(steps))
        is_choice = task.get("answer_mode") == "choice"
        an = None if q.get("expedition") else assign_of(q["skill"])
        n1, n2, n3 = st.columns([1.15, 4.2, 1.25])
        with n1:
            if st.button("← В город", use_container_width=True, key="back_top"):
                exit_quest()
        with n2:
            crumb_src = (task.get("source_note", "банк экспедиций") if task.get("off_program")
                         else book_label(q["skill"]))
            st.markdown(f'<div class="crumbs">Город › <b>{html.escape(node["building"])}</b> › '
                        f'{html.escape(crumb_src)} · шаг {min(q["idx"] + 1, len(steps))}/{len(steps)}</div>',
                        unsafe_allow_html=True)
        with n3:
            if st.button("✕ Закрыть", use_container_width=True, key="close_top"):
                exit_quest("заказ закрыт")

        tag = ('<span class="tag exp">экспедиция</span>' if task.get("off_program") else
               f'<span class="tag live">{html.escape(str(task.get("generated_by", "—")))}</span>')
        if an:
            tag += '<span class="tag exp">назначено учителем</span>'
        num = f'<span class="tag">{html.escape(task["book_number"])}</span>' if task.get("book_number") else ""
        note = f'<p>👩‍🏫 Комментарий учителя: {html.escape(an["note"])}</p>' if an and an.get("note") else ""
        st.markdown(f"""<div class="hero">
          <h2>🧱 {html.escape(node['building'])} · {html.escape(node['title'])}</h2>
          <p>{tag}{num}<span class="tag">{'варианты 1 из 4' if is_choice else 'чертёж + свободный ответ'}</span>
             <span class="tag">H{q['hint']} · {HINT_NAMES[q['hint']]}</span>
             <span class="tag">подсказок: {tutor.hint_count(task, min(q['idx'], len(steps)-1), is_choice)}</span></p>
          <div class="task">{html.escape(task['prompt'])}</div>{note}</div>""", unsafe_allow_html=True)
        if task.get("figure"):
            components.html(FG.render_figure(task["figure"]), height=FG.figure_height(task["figure"]), scrolling=False)

        left, right = st.columns([1.55, 1])
        with right:
            components.html(render_building(node, frac if q["stage"] != "done" else 1.0,
                                            event="complete" if q["stage"] == "done" else None),
                            height=300, scrolling=False)
            st.markdown('<div class="rail">' + "".join(
                f'<span class="rung {"on" if i <= q["hint"] else ""}" title="{HINT_NAMES[i]}">H{i}</span>'
                for i in range(5)) + '</div>', unsafe_allow_html=True)
            st.markdown('<div class="steps">' + "".join(
                f'<div class="step {"ok" if ok else ("assist" if q["assist"][i] else ("cur" if i == q["idx"] and q["stage"] == "solve" else ""))}">'
                f'<i>{"✔" if ok else i + 1}</i><span>{html.escape(s["t"])}</span></div>'
                for i, (s, ok) in enumerate(zip(steps, q["steps_ok"]))) + '</div>', unsafe_allow_html=True)
            st.caption("Отвечай в любой форме: числом, словами, дробью или объяснением.")
            b1, b2 = st.columns(2)
            with b1:
                nl = min(4, q["hint"] + 1)
                if st.button(f"💡 H{nl} · {HINT_NAMES[nl]}", use_container_width=True,
                             disabled=q["hint"] >= 4 or q["stage"] != "solve"):
                    q["hint"] = nl
                    text = tutor.hint(task, q["idx"], nl, q["chat"], is_choice)
                    q["chat"].append({"role": "tutor", "text": text, "hint": nl})
                    set_bot(q, "think", text)
                    q["flash"] = {"kind": "info", "text": praise.line("hint", hist(q))}
                    gs.award(state, "hint")
                    gs.log(state, "hint", q["skill"], nl, HINT_NAMES[nl])
                    sfx("hint")
                    st.rerun()
            with b2:
                if st.button("← В город", use_container_width=True, key="back_side"):
                    exit_quest()
            if q["stage"] == "solve" and not q.get("expedition"):
                if st.button("🧩 Разобрать похожую задачу", use_container_width=True,
                             disabled=q["stuck"] < 2 and q["hint"] < 2):
                    with st.spinner("Дельта готовит аналог…"):
                        q["analogue"] = methodist.generate_task(q["skill"], task.get("textbook_id"), 1,
                                                                analogue=True, avoid=task["prompt"])
                    sfx("fact")
                    st.rerun()
            if q["stage"] == "solve":
                if st.button("⏭ Пропустить шаг", use_container_width=True, disabled=q["hint"] < 4):
                    i = q["idx"]
                    q["steps_ok"][i], q["assist"][i] = True, True
                    q["idx"], q["stuck"] = next_undone(q), 0
                    tail = steps[q["idx"]]["start"] if q["idx"] < len(steps) else "Переходим к приёмке."
                    q["chat"].append({"role": "system", "text": f"Шаг закрыт с помощью. {tail}", "hint": None})
                    set_bot(q, "ask", tail)
                    gs.log(state, "assist", q["skill"], q["hint"], steps[i]["t"])
                    st.rerun()
            if q["analogue"] and not q["analogue"].get("unavailable"):
                with st.expander("🧩 Разбор аналога", expanded=True):
                    st.markdown(methodist.worked_solution(q["analogue"]))

        with left:
            if q["flash"]:
                st.markdown(f'<div class="flash {q["flash"]["kind"]}">{html.escape(q["flash"]["text"])}</div>',
                            unsafe_allow_html=True)
            if q["stage"] == "solve":
                components.html(render_robot(mood=q.get("mood", "ask"), message=q.get("bot_line") or "",
                                             done=done, total=len(steps), hint=q["hint"],
                                             facts=bot_facts(task, tb_id), pokes=S.pokes), height=272, scrolling=False)
                r1, r2, r3 = st.columns(3)
                with r1:
                    if st.button("👋 Привет", use_container_width=True):
                        S.pokes += 1
                        set_bot(q, "happy", random.choice(GREETINGS))
                        sfx("hello")
                        st.rerun()
                with r2:
                    if st.button("🎲 Фокус", use_container_width=True):
                        S.pokes += 1
                        set_bot(q, "think", random.choice(bot_facts(task, tb_id)))
                        sfx("fact")
                        st.rerun()
                with r3:
                    if st.button("🧮 Формула темы", use_container_width=True):
                        S.pokes += 1
                        q["hint"] = max(q["hint"], 3)
                        th = tutor.theory(task) or random.choice(bot_facts(task, tb_id))
                        set_bot(q, "think", th)
                        q["chat"].append({"role": "tutor", "text": th, "hint": q["hint"]})
                        sfx("spin")
                        st.rerun()

                if is_choice and q["idx"] < len(steps) and not all(q["steps_ok"]):
                    ch = ensure_choices(q, task, f"s{q['idx']}", q["idx"])
                    if ch:
                        st.markdown(f'<div class="botlabel">Шаг {q["idx"] + 1} · выбери один из четырёх</div>',
                                    unsafe_allow_html=True)
                        picked = q["picked"].get(f"s{q['idx']}", [])
                        grid = st.columns(2)
                        for oi in range(4):
                            with grid[oi % 2]:
                                st.markdown(f'<div class="opt{" bad" if oi in picked else ""}">', unsafe_allow_html=True)
                                if st.button(f"{CH.LETTERS[oi]} · {ch['options'][oi]}", key=f"o{q['idx']}_{oi}",
                                             use_container_width=True, disabled=oi in picked):
                                    st.markdown('</div>', unsafe_allow_html=True)
                                    if oi == ch["correct"]:
                                        credit_step(q, q["idx"], steps[q["idx"]]["t"], q["fails"] >= 2)
                                        q["fails"] = 0
                                        r = tutor.quick(task, q["idx"], "step", q["chat"], steps)
                                        q["chat"].append({"role": "tutor", "text": r["reply"], "hint": q["hint"]})
                                        set_bot(q, "happy", r["reply"])
                                    else:
                                        picked.append(oi)
                                        q["picked"][f"s{q['idx']}"] = picked
                                        q["stuck"] += 1
                                        q["fails"] += 1
                                        if q["stuck"] in (2, 4):
                                            q["hint"] = min(4, q["hint"] + 1)
                                        r = tutor.quick(task, q["idx"], "choice_wrong", q["chat"], steps)
                                        q["chat"].append({"role": "tutor", "text": r["reply"], "hint": q["hint"]})
                                        set_bot(q, "oops", r["reply"])
                                        q["flash"] = {"kind": "warn", "text": praise.line("choice_wrong", hist(q))}
                                        sfx("miss")
                                    st.rerun()
                                st.markdown('</div>', unsafe_allow_html=True)

                st.markdown('<div class="botlabel">Лента диалога</div>', unsafe_allow_html=True)
                with st.container(height=250):
                    for m in q["chat"]:
                        cls = {"student": "me", "tutor": "ai", "guard": "guard", "system": "sys"}[m["role"]]
                        who = {"student": "Ты", "tutor": "Дельта", "guard": "Страж", "system": "Бюро"}[m["role"]]
                        hb = f'<span class="hb">H{m["hint"]}</span>' if m.get("hint") is not None else ""
                        st.markdown(f'<div class="msg {cls}"><div class="who">{who}{hb}</div>'
                                    f'<div class="bub">{html.escape(m["text"])}</div></div>', unsafe_allow_html=True)
                components.html("""<script>try{const d=window.parent.document;
                d.querySelectorAll('[data-testid="stVerticalBlockBorderWrapper"] div[style*="overflow"]')
                .forEach(e=>{e.scrollTop=e.scrollHeight});}catch(e){}</script>""", height=0)

                st.markdown('<div class="quick">', unsafe_allow_html=True)
                h1, h2, h3 = st.columns(3)
                with h1:
                    if st.button("🤔 Не понимаю", use_container_width=True):
                        push_help("Не понимаю, с чего начать")
                with h2:
                    if st.button("📖 Какое правило?", use_container_width=True):
                        push_help("Какое правило здесь работает?")
                with h3:
                    if q.get("expedition"):
                        if st.button("🧩 Дай подсказку", use_container_width=True):
                            push_help("Дай подсказку по этой задаче")
                    else:
                        if st.button("🧩 Дай пример", use_container_width=True):
                            q["hint"] = max(q["hint"], 2)
                            with st.spinner("Дельта готовит аналог…"):
                                q["analogue"] = methodist.generate_task(q["skill"], task.get("textbook_id"), 1,
                                                                        analogue=True, avoid=task["prompt"])
                            sfx("fact")
                            st.rerun()
                st.markdown('</div>', unsafe_allow_html=True)

                if all(q["steps_ok"]):
                    st.markdown('<div class="card built"><h4>✔ Все шаги твои</h4><p>Расскажи своими словами, '
                                'как ты решал — подойдёт любая формулировка.</p></div>', unsafe_allow_html=True)
                    if st.button("🏁 Перейти к сдаче объекта", use_container_width=True):
                        q["stage"], q["flash"] = "handover", None
                        set_bot(q, "think", "Расскажи своими словами, каким методом ты шёл.")
                        sfx("handover")
                        st.rerun()

                msg = st.chat_input("Ответ или объяснение — в любой форме…")
                if msg:
                    q["chat"].append({"role": "student", "text": msg})
                    g = guard_inspect(msg)
                    if g["verdict"] != "ok":
                        q["chat"].append({"role": "guard", "text": g["redirect"], "hint": None})
                        set_bot(q, "guard", g["redirect"])
                        q["flash"] = {"kind": "warn", "text": g["label"]}
                        gs.log(state, "cheat", q["skill"], q["hint"], g["label"])
                        sfx("blocked")
                        st.rerun()
                    if all(q["steps_ok"]):
                        accept_handover(q, msg)
                        st.rerun()
                    intent = tutor.intent(msg)
                    res = evaluate(msg, task, q["idx"])
                    if intent in ("help", "question", "frustration") and res["kind"] == "none":
                        res["kind"] = "frustration" if intent == "frustration" else "help"
                        q["hint"] = min(4, q["hint"] + 1)
                        q["stuck"] += 1
                        sfx("hint")
                    elif res["kind"] in ("step", "later", "restatement"):
                        credit_step(q, res["index"], steps[res["index"]]["t"], q["fails"] >= 2)
                        res["after_fails"] = q["fails"] >= 2
                        q["fails"] = 0
                    elif res["kind"] == "final":
                        q["steps_ok"] = [True] * len(steps)
                        q["idx"] = len(steps)
                        q["flash"] = {"kind": "ok", "text": praise.line("step", hist(q))}
                        sfx("handover")
                    else:
                        q["stuck"] += 1
                        q["fails"] += 1
                        if q["stuck"] in (2, 4):
                            q["hint"] = min(4, q["hint"] + 1)
                        q["flash"] = {"kind": "warn", "text": praise.line("wrong", hist(q))}
                        sfx("miss")
                    idxr = min(q["idx"], len(steps) - 1)
                    nxt = steps[q["idx"]]["t"] if q["idx"] < len(steps) else None
                    with st.spinner("Дельта думает…"):
                        r = tutor.reply(task, idxr, q["hint"], q["chat"], msg, res, nxt,
                                        intent=intent, choice=is_choice)
                    q["chat"].append({"role": "tutor", "text": r["reply"], "hint": q["hint"]})
                    set_bot(q, "happy" if res["kind"] in ("step", "later", "restatement", "final")
                            else "think" if res["kind"] in ("help", "frustration") else "oops", r["reply"])
                    st.rerun()

            elif q["stage"] == "handover":
                components.html(render_robot(mood=q.get("mood", "think"),
                                             message=q.get("bot_line") or "Расскажи, что ты делал. Любая формулировка подойдёт.",
                                             done=done, total=len(steps), hint=q["hint"],
                                             facts=bot_facts(task, tb_id), pokes=S.pokes), height=272, scrolling=False)
                st.markdown('<div class="card"><h4>🏁 Приёмка объекта</h4><p>Достаточно «сначала разложил, '
                            'потом сократил». Детектор слов услышит ход мысли.</p></div>', unsafe_allow_html=True)
                with st.form("handover"):
                    txt = st.text_area("Твоё объяснение", height=120)
                    sent = st.form_submit_button("Сдать объект", use_container_width=True)
                if sent:
                    accept_handover(q, txt)
                    st.rerun()
                if q["grade"] and q["grade"].get("markers"):
                    st.markdown("".join(f'<span class="mk">{html.escape(m)}</span>'
                                        for m in q["grade"]["markers"][:8]), unsafe_allow_html=True)
                with st.expander("🔎 Что засчитывает детектор слов"):
                    st.write(", ".join(topic_words(q["skill"])) or "метод, способ, сначала, потом, потому что")
                c1, c2 = st.columns(2)
                with c1:
                    if st.button("← Вернуться к шагам", use_container_width=True):
                        q["stage"], q["idx"] = "solve", next_undone(q)
                        st.rerun()
                with c2:
                    if st.button("⏭ Сдать без объяснения", use_container_width=True, disabled=q["ho_tries"] < 2):
                        if q.get("expedition"):
                            finish_quest(q)
                        else:
                            q["twin"] = methodist.twin(task, task.get("difficulty", 2))
                            q["stage"] = "twin"
                            q["choices"].pop("twin", None)
                        st.rerun()

            elif q["stage"] == "twin":
                tw = q["twin"]
                components.html(render_robot(mood="ask", message=q.get("bot_line") or
                                             "Контрольная: тот же метод, другие числа.", done=len(steps),
                                             total=len(steps), hint=q["hint"], facts=bot_facts(task, tb_id),
                                             pokes=S.pokes), height=272, scrolling=False)
                st.markdown(f'<div class="card exp"><h4>🎯 Контрольная задача-близнец</h4>'
                            f'<div class="task">{html.escape(tw.get("prompt", ""))}</div></div>', unsafe_allow_html=True)
                if tw.get("figure"):
                    components.html(FG.render_figure(tw["figure"]), height=FG.figure_height(tw["figure"]), scrolling=False)
                tch = ensure_choices(q, tw, "twin") if tw.get("answer_mode") == "choice" else None
                if tch:
                    grid = st.columns(2)
                    for oi in range(4):
                        with grid[oi % 2]:
                            st.markdown('<div class="opt">', unsafe_allow_html=True)
                            if st.button(f"{CH.LETTERS[oi]} · {tch['options'][oi]}", key=f"tw_{oi}",
                                         use_container_width=True):
                                st.markdown('</div>', unsafe_allow_html=True)
                                if oi == tch["correct"]:
                                    finish_quest(q)
                                else:
                                    q["flash"] = {"kind": "warn", "text": praise.line("choice_wrong", hist(q))}
                                    set_bot(q, "oops", "Не он. Пересчитай последнее действие.")
                                    sfx("miss")
                                st.rerun()
                            st.markdown('</div>', unsafe_allow_html=True)
                else:
                    with st.form("twin"):
                        ans = st.text_input("Твой ответ")
                        sent = st.form_submit_button("Проверить и достроить", use_container_width=True)
                    if sent:
                        ok, _ = check_answer(ans, tw.get("check", {}))
                        if ok:
                            finish_quest(q)
                        else:
                            q["flash"] = {"kind": "warn", "text": praise.line("wrong", hist(q))}
                            sfx("miss")
                        st.rerun()
                c1, c2 = st.columns(2)
                with c1:
                    if st.button("🎲 Другой близнец", use_container_width=True):
                        with st.spinner("Генерируем вариант…"):
                            q["twin"] = methodist.twin(task, max(1, task.get("difficulty", 2) - 1))
                        q["choices"].pop("twin", None)
                        st.rerun()
                with c2:
                    if st.button("← В город", use_container_width=True, key="back_twin"):
                        exit_quest("выход на контрольной")

            else:
                components.html(render_robot(mood="celebrate", message=q.get("bot_line") or praise.line("complete"),
                                             done=len(steps), total=len(steps), hint=q["hint"],
                                             facts=bot_facts(task, tb_id), pokes=S.pokes), height=272, scrolling=False)
                head = ("🧭 Экспедиция пройдена" if q.get("expedition")
                        else f"🏛 Объект сдан: {html.escape(node['building'])}")
                sub = ("Тема закрыта, XP начислены." if q.get("expedition")
                       else "Навык освоен. Инспекция знания через 3 и 7 дней.")
                st.markdown(f"""<div class="card built"><h4>{head}</h4><p>{sub}</p></div>
                  <div class="tiles"><div class="tile g"><span>XP</span><b>+{gs.XP['complete'] + (0 if q.get('expedition') else gs.XP['twin'])}</b></div>
                  <div class="tile"><span>Уровень</span><b>{gs.level_of(profile['xp'])[0]}</b></div>
                  <div class="tile a"><span>Задач решено</span><b>{len(S.used_tasks)}</b></div></div>""",
                            unsafe_allow_html=True)
                c1, c2 = st.columns(2)
                with c1:
                    if st.button("🏙 Вернуться в город", use_container_width=True):
                        S.quest = None
                        st.rerun()
                with c2:
                    if st.button("🧱 Следующий заказ", use_container_width=True):
                        prog = city_progress()
                        cands = [n for n in NODES if prog.get(n["id"], 0) < 1
                                 and all(prog.get(p, 0) >= 1 for p in prereqs(n["id"]))]
                        cands.sort(key=lambda n: book_seq(n["id"], 99))
                        S.quest = None
                        if cands:
                            with st.spinner("Берём задачу из учебника…"):
                                start_quest(cands[0]["id"], tb_id, 2)
                        st.rerun()

# ─────────────────────────── МОЙ КАБИНЕТ ───────────────────────────
elif role.startswith("🏆"):
    a = gs.analytics(profile)
    ach = ACH.compute(state, profile)
    lb = ACH.leaderboard(state)
    days = ACH.days_active(profile)
    got = sum(1 for x in ach if x["earned"])
    initials = "".join(w[0] for w in profile.get("name", "Ты").split())[:2].upper()
    pct = 0 if nxt <= floor else max(0, min(100, round(100 * (profile["xp"] - floor) / (nxt - floor))))
    me_rank = next((r["rank"] for r in lb if r["self"]), 1)

    st.markdown(f"""<div class="pcard">
      <div class="ava">{html.escape(initials)}</div>
      <div style="flex:1">
        <h3>{html.escape(profile.get('name', 'Ученик'))} · 8 класс</h3>
        <p>Уровень <b style="color:var(--lime)">{lvl}</b> · {profile['xp']} XP до {nxt} ·
           место в классе <b style="color:var(--lime)">#{me_rank}</b> из {len(lb)} ·
           дней активности {days} · ачивок {got}/{len(ach)}</p>
        <div class="xpbar"><i style="width:{pct}%"></i></div>
      </div>
      {sber_mark(30, .55)}
    </div>""", unsafe_allow_html=True)

    st.markdown(f"""<div class="tiles">
      <div class="tile g"><span>Объектов сдано</span><b>{a['built']}/{len(NODES)}</b></div>
      <div class="tile"><span>Мастерство</span><b>{a['mastery']}%</b></div>
      <div class="tile a"><span>Без подсказок</span><b>{a['independent']}%</b></div>
      <div class="tile m"><span>Перехвачено списываний</span><b>{a['cheats']}</b></div></div>""",
                unsafe_allow_html=True)

    t1, t2 = st.columns([1.25, 1])
    with t1:
        st.subheader("🏅 Ачивки")
        cols = st.columns(2)
        for i, x in enumerate(ach):
            with cols[i % 2]:
                st.markdown(f'<div class="ach {"on" if x["earned"] else "off"}">'
                            f'<div class="ic">{x["icon"]}</div><div><b>{html.escape(x["title"])}</b>'
                            f'<p>{html.escape(x["desc"])}</p>'
                            f'<span class="pr">{"ПОЛУЧЕНО" if x["earned"] else html.escape(x["progress"])}</span>'
                            f'</div></div>', unsafe_allow_html=True)
    with t2:
        st.subheader("🏆 Рейтинг класса")
        st.caption("По XP и мастерству. Ты подсвечен.")
        rows = "".join(
            f'<tr class="{"self" if r["self"] else ""}"><td>{r["rank"]}</td>'
            f'<td>{html.escape(r["name"])}{" · ты" if r["self"] else ""}</td>'
            f'<td style="text-align:right;color:var(--lime)">{r["xp"]} XP</td>'
            f'<td style="text-align:right">{r["mastery"]}%</td>'
            f'<td style="text-align:right">{r["built"]} обък.</td></tr>' for r in lb)
        st.markdown(f'<div class="lb"><table>{rows}</table></div>', unsafe_allow_html=True)
        st.caption("Рейтинг демо-класса: имена соседей синтетические, твои показатели — реальные.")
        st.subheader("ℹ️ Информация ученика")
        st.markdown(f"""<div class="card"><p>
          Профиль: <b>{html.escape(profile.get('name','—'))}</b> (обезличен, 152-ФЗ)<br>
          Учебник: <b>{html.escape(SCHOOL_TB['title']) if SCHOOL_TB else 'базовый корпус'}</b><br>
          Лимит смены: <b>{state['settings']['screen_limit']} мин</b> ·
          Экспедиции: <b>{'разрешены' if state['settings']['expeditions'] else 'выключены'}</b><br>
          Инспекций в очереди: <b>{len([i for i in state['inspections'] if not i['done']])}</b></p></div>""",
                    unsafe_allow_html=True)

# ─────────────────────────── УЧИТЕЛЬ ───────────────────────────
elif role.startswith("👩"):
    st.markdown("""<div class="hero"><h2>КАБИНЕТ УЧИТЕЛЯ</h2>
      <p>Загрузите свой учебник — класс пойдёт по нему, а не по чужой программе.</p></div>""",
                unsafe_allow_html=True)

    st.subheader("📘 Учебник школы")
    st.markdown('<div class="bookhead"><h4>Как это работает</h4><p>Файл → агент делит его на блоки и темы → '
                'вытаскивает задачи дословно → SymPy проверяет ответы → темы ложатся на граф знаний. '
                'Большие PDF разбираются до пары минут. Скан без текстового слоя не читается — нужен PDF с текстом или TXT.</p></div>',
                unsafe_allow_html=True)
    b1, b2 = st.columns([1.2, 1])
    with b1:
        bup = st.file_uploader("Файл учебника: PDF / TXT / JSON", type=["pdf", "txt", "json"], key="book_up")
        if bup is not None and st.button("🤖 Разобрать на блоки, темы и задачи", use_container_width=True):
            try:
                info = save_upload(bup.name, bup.getvalue())
                if info["parsed"]:
                    reindex()
                    state["settings"]["school_book"] = info["id"]
                    gs.save(state)
                    st.toast("Готовый учебник принят")
                    st.rerun()
                raw = info["raw"] or raw_text(info["id"])
                bar, label = st.progress(0.0), st.empty()

                def cb(frac, msg):
                    bar.progress(min(1.0, frac))
                    label.caption(msg)

                tb = PS.parse_textbook(raw, info["title"], client, cb)
                save_parsed(tb)
                reindex()
                state["settings"]["school_book"] = tb["id"]
                gs.save(state)
                S.parse_msg = tb["coverage"]
                st.toast("Учебник разобран и назначен классу")
                st.rerun()
            except Exception as e:
                st.error(str(e))
        if S.parse_msg:
            c = S.parse_msg
            st.markdown(f"""<div class="tiles">
              <div class="tile"><span>Блоков</span><b>{c['blocks']}</b></div>
              <div class="tile g"><span>Тем</span><b>{c['topics']}</b></div>
              <div class="tile a"><span>Задач проверено</span><b>{c['verified']}</b></div>
              <div class="tile m"><span>На проверку</span><b>{c['review']}</b></div></div>""", unsafe_allow_html=True)
    with b2:
        opts = [None] + [b["id"] for b in BOOKS]
        cur = state["settings"].get("school_book")
        pick = st.selectbox("Учебник, по которому идёт класс", opts,
                            index=opts.index(cur) if cur in opts else 0,
                            format_func=lambda i: "— базовый корпус —" if i is None else
                            next(b["title"] for b in BOOKS if b["id"] == i))
        follow = st.toggle("Идти в порядке учебника", state["settings"]["follow_book"])
        if pick != cur or follow != state["settings"]["follow_book"]:
            state["settings"].update({"school_book": pick, "follow_book": follow})
            gs.save(state)
            st.rerun()
        if SCHOOL_TB and st.button("🗑 Удалить этот учебник", use_container_width=True):
            delete_textbook(SCHOOL_TB["id"])
            state["settings"]["school_book"] = None
            gs.save(state)
            reindex()
            st.rerun()

    if SCHOOL_TB:
        st.subheader("Разбор учебника: блоки → темы → задачи")
        st.dataframe(pd.DataFrame(PS.rows(SCHOOL_TB)), use_container_width=True, hide_index=True)
        topics = [(ch["title"], sk) for ch in SCHOOL_TB.get("chapters", []) for sk in ch.get("skills", [])]
        if topics:
            ti = st.selectbox("Тема учебника", list(range(len(topics))),
                              format_func=lambda i: f"{topics[i][0]} · {topics[i][1].get('book_title', topics[i][1]['title'])}")
            tasks = topics[ti][1].get("tasks", [])
            if tasks:
                st.dataframe(pd.DataFrame([{
                    "№": t.get("book_number", "—"), "Условие": t["prompt"][:110],
                    "Ответ (скрыт от ученика)": t.get("answer", "—"),
                    "Статус": "🔎 на проверку" if t.get("needs_review") else "✅ проверено SymPy",
                    "Шагов": len(t.get("steps", []))} for t in tasks]),
                    use_container_width=True, hide_index=True)
            else:
                st.caption("В этой теме задач не найдено — методист сгенерирует их по правилу темы.")
        st.subheader("Программа класса")
        st.dataframe(pd.DataFrame(methodist.program(SCHOOL_TB["id"], state["settings"]["follow_book"]))
                     .drop(columns=["skill_id", "seq"], errors="ignore"), use_container_width=True, hide_index=True)

    st.subheader("📤 Назначения классу")
    st.caption("Назначение закрепляет тему за классом: у учеников она поднимается наверх бюро заказов "
               "с меткой «назначено учителем» и твоим комментарием, а рекомендация Дельты начинается с неё. "
               "Назначение можно снять в любой момент.")
    c1, c2, c3 = st.columns([2, 2, 1])
    with c1:
        skill = st.selectbox("Тема для назначения", [n["id"] for n in NODES], format_func=lambda i: BY_ID[i]["title"])
    with c2:
        note = st.text_input("Комментарий для класса", "Контрольная в пятницу")
    with c3:
        st.write("")
        if st.button("📤 Назначить", use_container_width=True):
            ASSIGN.append({"skill": skill, "ts": time.time(), "note": note})
            gs.save(state)
            st.toast(f"Назначено: {BY_ID[skill]['title']}. Ученики увидят тему первой в бюро заказов.")
            st.rerun()
    if ASSIGN:
        for i, x in enumerate(reversed(ASSIGN)):
            idx = len(ASSIGN) - 1 - i
            node = BY_ID.get(x["skill"], {})
            cA, cB = st.columns([6, 1])
            with cA:
                st.markdown(f'<div class="assignrow"><b>{html.escape(node.get("title", x["skill"]))}</b>'
                            f'<span>· {html.escape(x.get("note") or "без комментария")}</span>'
                            f'<span style="margin-left:auto">{time.strftime("%d.%m %H:%M", time.localtime(x["ts"]))}</span></div>',
                            unsafe_allow_html=True)
            with cB:
                if st.button("Снять", key=f"un_{idx}", use_container_width=True):
                    ASSIGN.pop(idx)
                    gs.save(state)
                    st.toast("Назначение снято")
                    st.rerun()
    else:
        st.caption("Активных назначений нет.")

    rows = gs.class_matrix(state)
    avg = round(sum(gs.analytics(s)["mastery"] for s in state["students"]) / len(state["students"]))
    indep = round(sum(gs.analytics(s)["independent"] for s in state["students"]) / len(state["students"]))
    st.subheader("Класс")
    st.markdown(f"""<div class="tiles"><div class="tile"><span>Учеников</span><b>{len(rows)}</b></div>
      <div class="tile g"><span>Мастерство</span><b>{avg}%</b></div>
      <div class="tile a"><span>Самостоятельность</span><b>{indep}%</b></div>
      <div class="tile m"><span>Перехвачено обходов</span><b>{sum(gs.analytics(s)['cheats'] for s in state['students'])}</b></div></div>""",
                unsafe_allow_html=True)

    def cell(v):
        if v >= 1: return "#3FE07A", "■"
        if v >= .7: return "#A4E22F", "▩"
        if v >= .4: return "#FFB020", "▧"
        if v > 0: return "#B87333", "▨"
        return "#1E4A36", "·"

    head = "".join(f'<th>{html.escape(n["building"])}</th>' for n in NODES)
    body = ""
    for r in rows:
        tds = ""
        for n in NODES:
            v = float(r[n["id"]])
            col, gl = cell(v)
            tds += (f'<td style="background:{col}" title="{html.escape(r["name"])} · '
                    f'{html.escape(n["title"])} · {round(v * 100)}%">{gl}</td>')
        body += f'<tr><td class="name">{html.escape(r["name"])}</td>{tds}</tr>'
    st.markdown(f'<div class="heat"><table><tr><th></th>{head}</tr>{body}</table></div>', unsafe_allow_html=True)

    st.subheader("Когнитивный след ученика")
    pick_s = st.selectbox("Ученик", [s["id"] for s in state["students"]],
                          format_func=lambda i: next(s["name"] for s in state["students"] if s["id"] == i))
    stu = next(s for s in state["students"] if s["id"] == pick_s)
    labels = {"step": "шаг подтверждён", "miss": "шаг не сошёлся", "hint": "подсказка Дельты",
              "cheat": "обход перехвачен", "complete": "объект сдан", "handover": "приёмка",
              "twin": "близнец решён", "start": "заказ взят", "abandon": "выход в город",
              "inspect": "инспекция", "assist": "шаг с помощью"}
    st.dataframe(pd.DataFrame([{
        "Время": time.strftime("%d.%m %H:%M", time.localtime(e["ts"])),
        "Навык": skill_title(e["skill"]),
        "Событие": labels.get(e["type"], e["type"]), "Глубина": f'H{e["hint"]}', "Деталь": e["detail"]}
        for e in sorted(stu["events"], key=lambda x: -x["ts"])[:25]]), use_container_width=True, hide_index=True)
    st.download_button("⬇️ CSV класса", pd.DataFrame(rows).to_csv(index=False).encode("utf-8-sig"),
                       "polis_class.csv", "text/csv", use_container_width=True)

    st.subheader("🔬 RAG-инспектор")
    query = st.text_input("Запрос к корпусу", "свойство углов при одной стороне параллелограмма")
    if query:
        st.dataframe(pd.DataFrame([{"score": f["score"], "учебник": f["textbook_id"], "тип": f["kind"],
                                    "глава": f["chapter"], "текст": f["text"][:140]}
                                   for f in store.search(query, k=6, textbook_id=SCHOOL or tb_id)]),
                     use_container_width=True, hide_index=True)
    with st.expander("📋 Чек-лист соответствия"):
        st.dataframe(as_dataframe(), use_container_width=True, hide_index=True)
        st.markdown(f"""
- ✅ **Свой учебник**: PDF/TXT разбирается на блоки и темы, задачи берутся дословно, ответы проверяет SymPy.
- ✅ **Назначения**: тема с комментарием поднимается у учеников наверх и видна в рекомендации.
- ✅ **Экспедиции**: четыре тематических банка, задача всегда соответствует названию темы.
- ✅ **Поддержка и приёмка**: тёплые реплики, детектор слов, варианты 1 из 4, чертежи, 5+ подсказок.
- ✅ **152-ФЗ / экранное время**: лимит {state['settings']['screen_limit']} мин, обезличенные профили.
- ⚠️ **Скан-PDF**: без текстового слоя не читается — нужен PDF с текстом, TXT или OCR.""")

# ─────────────────────────── РОДИТЕЛЬ ───────────────────────────
else:
    a = gs.analytics(profile)
    due = [i for i in state["inspections"] if not i["done"]]
    st.markdown(f"""<div class="hero"><h2>КАБИНЕТ РОДИТЕЛЯ</h2>
      <p>Измеримый результат и безопасность вместо «провёл 40 минут».</p></div>
      <div class="tiles"><div class="tile g"><span>Навыков освоено</span><b>{a['built']}</b></div>
      <div class="tile"><span>Без подсказок</span><b>{a['independent']}%</b></div>
      <div class="tile a"><span>Средняя глубина</span><b>H{a['avg_hint']}</b></div>
      <div class="tile m"><span>Инспекций</span><b>{len(due)}</b></div></div>""", unsafe_allow_html=True)
    if SCHOOL_TB:
        st.markdown(f'<div class="bookhead"><h4>📘 Ребёнок занимается по школьному учебнику</h4>'
                    f'<p>{html.escape(SCHOOL_TB["title"])} — тому же, по которому идёт класс.</p></div>',
                    unsafe_allow_html=True)
    c1, c2 = st.columns([1.2, 1])
    with c1:
        st.subheader("Инспекция знания")
        if due:
            item = due[0]
            skill = item["skill"]
            when = "просрочена" if item["due"] < time.time() else time.strftime("%d.%m", time.localtime(item["due"]))
            st.markdown(f'<div class="card"><h4>{html.escape(skill_title(skill))}</h4>'
                        f'<p>Плановая проверка: {when}</p></div>', unsafe_allow_html=True)
            if st.button("🔍 Пройти инспекцию", use_container_width=True):
                with st.spinner("Дельта готовит проверочную задачу…"):
                    S.inspect_task = methodist.generate_task(skill, resolve_book(skill, tb_id), 2)
                st.rerun()
            if S.inspect_task and not S.inspect_task.get("unavailable"):
                st.markdown(f'<div class="card exp"><div class="task">'
                            f'{html.escape(S.inspect_task["prompt"])}</div></div>', unsafe_allow_html=True)
                if S.inspect_task.get("figure"):
                    components.html(FG.render_figure(S.inspect_task["figure"]),
                                    height=FG.figure_height(S.inspect_task["figure"]), scrolling=False)
                with st.form("inspect"):
                    ans = st.text_input("Ответ ребёнка")
                    ok = st.form_submit_button("Проверить", use_container_width=True)
                if ok:
                    good, _ = check_answer(ans, S.inspect_task.get("check", {}))
                    if good:
                        item["done"] = True
                        gs.log(state, "inspect", skill, 0, "инспекция пройдена")
                        S.inspect_task = None
                        sfx("step")
                        st.toast("Навык удержан")
                    else:
                        sfx("miss")
                        st.toast("Пока не сошлось — вернитесь к заказу в городе.")
                    st.rerun()
        else:
            st.markdown('<div class="card built"><h4>Все инспекции пройдены</h4></div>', unsafe_allow_html=True)
        report = (f"ПОЛИС · отчёт «{profile['name']}»\nУчебник: {SCHOOL_TB['title'] if SCHOOL_TB else 'базовый корпус'}\n"
                  f"Навыков: {a['built']}/{len(NODES)}\nМастерство: {a['mastery']}%\n"
                  f"Самостоятельность: {a['independent']}%\nСредняя глубина подсказки: H{a['avg_hint']}\n"
                  f"Шагов подтверждено: {a['steps']}\nПерехвачено списываний: {a['cheats']}\n"
                  f"Экранное время: {a['minutes']} мин\n")
        st.code(report, language="text")
        st.download_button("⬇️ Скачать отчёт", report.encode("utf-8"), "polis_report.txt", "text/plain",
                           use_container_width=True)
    with c2:
        st.subheader("Безопасность и режим")
        lim = st.slider("Лимит смены, минут", 10, 40, state["settings"]["screen_limit"], 5)
        exp = st.toggle("Разрешить «Экспедиции»", state["settings"]["expeditions"])
        snd = st.toggle("Звуковые события", state["settings"]["sound"])
        if (lim, exp, snd) != (state["settings"]["screen_limit"], state["settings"]["expeditions"],
                               state["settings"]["sound"]):
            state["settings"].update({"screen_limit": lim, "expeditions": exp, "sound": snd})
            S.sound = snd
            gs.save(state)
            st.rerun()
        st.markdown("""
<div class="card built"><h4>🔒 Данные ребёнка</h4><p>152-ФЗ: обезличенный профиль, локальное хранилище,
запрет дообучения публичных моделей на детских диалогах.</p></div>
<div class="card"><h4>🏅 Мотивация без давления</h4><p>Ачивки и рейтинг отмечают усилие и прогресс,
а не наказывают за пропуск: серий-«огоньков» и сгорающих наград нет.</p></div>
<div class="card exp"><h4>🧭 Ребёнок не застрянет</h4><p>Объяснение принимается в любой форме, есть варианты
ответа, чертежи, 5+ разных подсказок и выход в город с любого экрана.</p></div>""", unsafe_allow_html=True)

st.markdown(f'<div class="sberfoot">{sber_mark(18, .6)}<span>{FOOT}</span></div>', unsafe_allow_html=True)