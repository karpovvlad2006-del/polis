"""Варианты ответа 1 из 4 для формульных заданий: правдоподобные ловушки вместо случайных чисел."""
from __future__ import annotations

import random
import re

import sympy as sp

from core.mathcheck import equivalent

FORMULA_SKILLS = {"rat_frac", "frac_ops", "quad_roots", "quad_eq", "discriminant",
                  "vieta", "ineq", "int_pow"}
LETTERS = ["А", "Б", "В", "Г"]


def is_choice_task(task: dict) -> bool:
    return task.get("skill_id") in FORMULA_SKILLS


def _fmt(v) -> str:
    try:
        r = sp.Rational(str(v))
    except Exception:
        return str(v)
    if r.q == 1:
        return str(r.p)
    if r.q in (2, 4, 5, 8, 10, 20, 25, 50, 100, 1000):
        return f"{float(r):g}".replace(".", ",")
    return f"{r.p}/{r.q}"


def _num_variants(target: str, skill: str) -> list[str]:
    try:
        t = sp.Rational(str(target))
    except Exception:
        return []
    cand = [-t, t + 1, t - 1, t * 2, t / 2, t + 10, t - 10, abs(t)]
    if skill == "discriminant":
        cand = [-t, t + 8, t - 8, abs(t)] + cand
    if skill in ("quad_roots", "int_pow"):
        cand = [t * t, t * 2, t + 2, t / 2] + cand
    if skill == "area":
        cand = [t * 2, t / 2, t + 4] + cand
    out = []
    for c in cand:
        if c != t and _fmt(c) not in out:
            out.append(_fmt(c))
    return out


def _nums_variants(target: str) -> list[str]:
    parts = [p.strip() for p in str(target).split(",") if p.strip()]
    if len(parts) < 2:
        return _num_variants(parts[0] if parts else "0", "")
    try:
        a, b = sp.Rational(parts[0]), sp.Rational(parts[1])
    except Exception:
        return []
    pairs = [(-a, -b), (a, -b), (-a, b), (a * 2, b * 2), (a + b, a * b), (a, b + 1)]
    out = []
    for x, y in pairs:
        s = f"{_fmt(x)} и {_fmt(y)}"
        if s not in out:
            out.append(s)
    return out


def _expr_variants(target: str) -> list[str]:
    t = str(target)
    cand = [t.replace("-", "+"), t.replace("/", "*"), f"({t})*2", t + "+1",
            re.sub(r"\(([^)]+)\)", r"(\1+1)", t, count=1), t.replace("x", "x**2")]
    out = []
    for c in cand:
        if c == t or c in out:
            continue
        try:
            if equivalent(c, t):
                continue
        except Exception:
            continue
        out.append(c)
    return out


def _pack(correct: str, wrong: list[str], seed_key: str) -> dict:
    pool = [w for w in wrong if w and w != correct]
    picked = list(dict.fromkeys(pool))[:3]
    i = 1
    while len(picked) < 3:
        filler = f"{correct} · вариант {i}"
        if filler not in picked:
            picked.append(filler)
        i += 1
    opts = [correct] + picked
    rnd = random.Random(seed_key)
    order = list(range(4))
    rnd.shuffle(order)
    shuffled = [opts[i] for i in order]
    return {"options": shuffled, "correct": order.index(0), "seed": seed_key}


def step_choices(task: dict, idx: int) -> dict | None:
    if not is_choice_task(task):
        return None
    steps = task.get("steps") or []
    if idx >= len(steps):
        return None
    s = steps[idx]
    kind, target = s.get("k", "text"), str(s.get("v", ""))
    if kind == "text":
        return None
    skill = task.get("skill_id", "")
    if kind == "num":
        return _pack(_fmt(target), _num_variants(target, skill), f"{task.get('id', 't')}:s{idx}")
    if kind == "nums":
        correct = " и ".join(_fmt(p.strip()) for p in target.split(",") if p.strip())
        return _pack(correct, _nums_variants(target), f"{task.get('id', 't')}:s{idx}")
    if kind == "expr":
        return _pack(target, _expr_variants(target), f"{task.get('id', 't')}:s{idx}")
    return None


def final_choices(task: dict) -> dict | None:
    if not is_choice_task(task):
        return None
    chk = task.get("check") or {}
    skill = task.get("skill_id", "")
    if chk.get("type") == "equation":
        roots = chk.get("roots", [])
        correct = " и ".join(_fmt(r) for r in roots)
        return _pack(correct, _nums_variants(", ".join(str(r) for r in roots)),
                     f"{task.get('id', 't')}:final")
    if chk.get("type") == "numeric" and str(chk.get("expected")) != "0":
        tgt = str(chk["expected"])
        return _pack(_fmt(tgt), _num_variants(tgt, skill), f"{task.get('id', 't')}:final")
    steps = task.get("steps") or []
    return step_choices(task, len(steps) - 1) if steps else None