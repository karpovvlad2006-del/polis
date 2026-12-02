"""Агент разбора учебника: блоки → темы → задачи. Ответы проверяет SymPy, не модель."""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import sympy as sp
from sympy.parsing.sympy_parser import (convert_xor, implicit_multiplication_application,
                                       parse_expr, standard_transformations)

from agents.prompts import PARSER_SYSTEM
from core.gigachat_client import GigaChatClient, GigaChatError
from core.knowledge_graph import BY_ID, NODES
from core.mathcheck import norm_words
from rag.textbooks import decorate

TR = standard_transformations + (implicit_multiplication_application, convert_xor)
CACHE = Path("data/index/parsed")
VERSION = "parser-1"
WINDOW = 6000
MAX_WINDOWS = 12

HEAD = re.compile(r"^\s*(?:глава|раздел|часть|§+\s*\d*|параграф|тема|unit|chapter)\b[^\n]{0,90}$",
                  re.I | re.M)
SUB = re.compile(r"^\s*(?:\d{1,2}[.)]\s+[А-ЯA-Z«]|[А-Я][а-яё]+(?:\s+[а-яё]+){1,5})\s*$", re.M)
EX = re.compile(r"(?:№\s*\d{1,4}[.)]?|Упражнение\s+\d{1,4}|Задача\s+\d{1,4}|^\s*\d{1,4}[.)]\s+)", re.M)

SKILL_KEYS = {
    "rat_frac": ["рациональн", "дроб", "одз", "сокращ"],
    "frac_ops": ["действ", "дроб", "знаменател", "сложен", "умножен"],
    "quad_roots": ["квадратн", "корн", "корни", "радикал"],
    "quad_eq": ["квадратн", "уравнен"],
    "discriminant": ["дискриминант"],
    "vieta": ["виет"],
    "ineq": ["неравенств"],
    "int_pow": ["степен", "показател"],
    "quad_fig": ["параллелограмм", "четырёхугольник", "четырехугольник", "ромб", "прямоугольник", "трапеци"],
    "area": ["площад"],
    "pythagoras": ["пифагор"],
    "similar": ["подоб"],
    "circle": ["окружност", "вписан", "касательн"],
}


def map_skill(title: str, theory: list[str]) -> str:
    t = norm_words(title + " " + " ".join(theory or []))
    best, score = "custom", 0
    for sid, keys in SKILL_KEYS.items():
        hits = sum(1 for k in keys if k in t)
        if hits > score:
            best, score = sid, hits
    return best if score else "custom"


def _windows(raw: str) -> list[str]:
    text = re.sub(r"-\n(\w)", r"\1", raw)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    marks = [m.start() for m in HEAD.finditer(text)]
    if not marks:
        marks = list(range(0, len(text), WINDOW))
    out, buf = [], ""
    for i, pos in enumerate(marks):
        piece = text[pos:(marks[i + 1] if i + 1 < len(marks) else len(text))]
        if len(buf) + len(piece) <= WINDOW:
            buf += piece
        else:
            if buf:
                out.append(buf)
            while len(piece) > WINDOW:
                out.append(piece[:WINDOW])
                piece = piece[WINDOW - 300:]
            buf = piece
    if buf:
        out.append(buf)
    return out[:MAX_WINDOWS]


def _json(text: str) -> dict | None:
    t = re.sub(r"```(?:json)?", "", text).strip()
    a, b = t.find("{"), t.rfind("}")
    if a == -1 or b <= a:
        return None
    try:
        d = json.loads(t[a:b + 1])
        return d if isinstance(d, dict) else None
    except json.JSONDecodeError:
        return None


def verify_task(t: dict) -> tuple[bool, bool, str]:
    """(годна, проверена, заметка). Непроверенное не попадает к ученику."""
    chk = t.get("check") or {}
    kind = chk.get("type")
    try:
        if kind == "numeric":
            val = float(sp.N(parse_expr(str(chk["expression"]), transformations=TR)))
            exp = float(chk["expected"])
            ok = abs(val - exp) < 1e-6
            return ok, ok, f"SymPy: {val:g}"
        if kind == "equation":
            x = sp.symbols("x")
            expr = parse_expr(str(chk["equation"]), transformations=TR, local_dict={"x": x})
            roots = sp.solve(sp.Eq(expr, 0), x)
            decl = [sp.sympify(str(r)) for r in chk.get("roots", [])]
            ok = len(roots) == len(decl) and all(any(sp.simplify(a - b) == 0 for b in decl) for a in roots)
            return ok, ok, f"корни {[str(r) for r in roots]}"
    except Exception as e:
        return False, False, f"проверка не выполнена: {e}"
    if t.get("kind") == "proof" or kind == "text":
        keys = chk.get("keys") or [t.get("answer", "")[:40] or "метод|теорема|признак"]
        t["check"] = {"type": "text", "keys": keys}
        t["needs_review"] = True
        return True, False, "доказательство — на проверку учителю"
    return False, False, "нет машинной проверки"


def _fallback(raw: str, title: str) -> list[dict]:
    """Без ключа: структура и условия из учебника, задачи помечены для учителя."""
    blocks, cur = [], None
    for line in raw.splitlines():
        s = line.strip()
        if not s:
            continue
        if HEAD.match(s):
            cur = {"title": s[:90], "topics": [{"title": s[:90], "theory": [], "tasks": []}]}
            blocks.append(cur)
            continue
        if cur is None:
            cur = {"title": title, "topics": [{"title": title, "theory": [], "tasks": []}]}
            blocks.append(cur)
        topic = cur["topics"][-1]
        if EX.match(s):
            topic["tasks"].append({"source": s[:400], "kind": "proof", "answer": "",
                                   "check": {"type": "text", "keys": ["метод|теорема|правило"]},
                                   "steps": [], "hints": []})
        elif len(topic["theory"]) < 8:
            topic["theory"].append(s[:300])
    return blocks[:20]


def parse_textbook(raw: str, title: str, client: GigaChatClient, progress=None,
                   max_windows: int = MAX_WINDOWS) -> dict:
    CACHE.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha1((VERSION + title + raw).encode("utf-8")).hexdigest()[:16]
    cache = CACHE / f"{key}.json"
    if cache.exists():
        if progress:
            progress(1.0, "Разбор взят из кэша — токены не потрачены")
        return json.loads(cache.read_text(encoding="utf-8"))

    wins = _windows(raw)[:max_windows]
    blocks: list[dict] = []
    used_llm = False
    for i, w in enumerate(wins, 1):
        if progress:
            progress((i - 1) / max(1, len(wins)), f"Фрагмент {i} из {len(wins)}: ищу темы и задачи")
        data = None
        if not client.mock:
            try:
                raw_out = client.chat(
                    [{"role": "system", "content": PARSER_SYSTEM},
                     {"role": "user", "content": f"Учебник: {title}\nФрагмент {i}/{len(wins)}:\n{w}"}],
                    temperature=0.2, max_tokens=2200)
                data = _json(raw_out)
            except GigaChatError:
                data = None
        if data and data.get("blocks"):
            used_llm = True
            blocks += data["blocks"]
        elif client.mock:
            blocks += _fallback(w, title)
    if not blocks:
        blocks = _fallback(raw, title)

    chapters: list[dict] = []
    seen_tasks: set[str] = set()
    verified = review = 0
    for b in blocks:
        ch = {"title": str(b.get("title", "Раздел"))[:90], "skills": []}
        for tp in b.get("topics", [])[:8]:
            theory = [str(x)[:400] for x in (tp.get("theory") or [])][:3]
            name = str(tp.get("title", "Тема"))[:90]
            sid = map_skill(name, theory)
            tasks = []
            for j, t in enumerate((tp.get("tasks") or [])[:6], 1):
                src = str(t.get("source") or t.get("prompt") or "").strip()
                if len(src) < 8:
                    continue
                norm = norm_words(src)[:160]
                if norm in seen_tasks:
                    continue
                ok, good, note = verify_task(t)
                if not ok:
                    continue
                seen_tasks.add(norm)
                verified += int(good)
                review += int(not good)
                tasks.append({
                    "id": f"{sid}-{len(seen_tasks)}", "prompt": src[:500],
                    "answer": str(t.get("answer", ""))[:120], "difficulty": int(t.get("difficulty", 2) or 2),
                    "steps": t.get("steps") or [], "hints": t.get("hints") or [],
                    "check": t["check"], "kind": t.get("kind", "numeric"),
                    "book_number": str(t.get("number", ""))[:20], "from_book": True,
                    "needs_review": bool(t.get("needs_review")), "verification": note})
            if not theory and not tasks:
                continue
            ch["skills"].append({"skill_id": sid, "title": name, "book_title": name,
                                 "theory": theory, "method": [str(x)[:200] for x in (tp.get("method") or [])][:5],
                                 "tasks": tasks})
        if ch["skills"]:
            chapters.append(ch)

    tb = decorate({"id": re.sub(r"[^0-9A-Za-zА-Яа-яЁё_-]+", "_", title)[:40].strip("_") or "school",
                   "title": title, "subject": "Школьный", "grade": 8, "parsed": True,
                   "parser": VERSION, "engine": "GigaChat" if used_llm else "структурный разбор",
                   "chapters": chapters})
    tb["coverage"] = coverage(tb)
    cache.write_text(json.dumps(tb, ensure_ascii=False), encoding="utf-8")
    if progress:
        progress(1.0, f"Готово: {tb['coverage']['topics']} тем, {tb['coverage']['tasks']} задач")
    return tb


def coverage(tb: dict) -> dict:
    chapters = tb.get("chapters", [])
    skills = [s for c in chapters for s in c.get("skills", [])]
    tasks = [t for s in skills for t in s.get("tasks", [])]
    return {"blocks": len(chapters), "topics": len(skills), "tasks": len(tasks),
            "verified": sum(1 for t in tasks if not t.get("needs_review")),
            "review": sum(1 for t in tasks if t.get("needs_review")),
            "mapped": sum(1 for s in skills if s.get("skill_id") in BY_ID)}


def rows(tb: dict) -> list[dict]:
    out = []
    for ch in tb.get("chapters", []):
        for sk in ch.get("skills", []):
            tasks = sk.get("tasks", [])
            out.append({"Блок": ch["title"], "Тема учебника": sk.get("book_title", sk["title"]),
                        "Навык графа": BY_ID.get(sk.get("skill_id"), {}).get("title", "вне графа"),
                        "Задач": len(tasks),
                        "Проверено": sum(1 for t in tasks if not t.get("needs_review")),
                        "На проверку": sum(1 for t in tasks if t.get("needs_review"))})
    return out