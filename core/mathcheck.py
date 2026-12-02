"""Гибкая проверка ответов: синонимы, опечатки, числа словами, любой порядок шагов,
эквивалентные выражения. Правильное значение наружу не выдаётся."""
from __future__ import annotations

import re
from difflib import SequenceMatcher

import sympy as sp
from sympy.parsing.sympy_parser import (convert_xor, implicit_multiplication_application,
                                       parse_expr, standard_transformations)

TR = standard_transformations + (implicit_multiplication_application, convert_xor)
X = sp.symbols("x")
Y = sp.symbols("y")
LOCAL = {"x": X, "y": Y}

_SUP = {"²": "**2", "³": "**3", "⁴": "**4", "₁": "1", "₂": "2", "₃": "3", "°": " ", "∘": " "}
NUM_RE = re.compile(r"-?\d+(?:[.,]\d+)?(?:/\d+)?")

_UNITS = {"ноль": 0, "один": 1, "одна": 1, "одно": 1, "два": 2, "две": 2, "три": 3, "четыре": 4,
          "пять": 5, "шесть": 6, "семь": 7, "восемь": 8, "девять": 9, "десять": 10,
          "одиннадцать": 11, "двенадцать": 12, "тринадцать": 13, "четырнадцать": 14,
          "пятнадцать": 15, "шестнадцать": 16, "семнадцать": 17, "восемнадцать": 18,
          "девятнадцать": 19}
_TENS = {"двадцать": 20, "тридцать": 30, "сорок": 40, "пятьдесят": 50, "шестьдесят": 60,
         "семьдесят": 70, "восемьдесят": 80, "девяносто": 90}
_HUNDREDS = {"сто": 100, "двести": 200, "триста": 300, "четыреста": 400, "пятьсот": 500,
             "шестьсот": 600, "семьсот": 700, "восемьсот": 800, "девятьсот": 900}
_NUMWORDS = {**_UNITS, **_TENS, **_HUNDREDS}

SYN = {
    "противоположн": ["противлежащ", "противолежащ", "накрест", "противополож"],
    "соседн": ["прилежащ", "смежн", "сосед"],
    "сумм": ["сложен", "вместе", "плюс", "итог", "суммарн", "складыва"],
    "разност": ["вычитан", "минус", "разница", "вычита"],
    "произведен": ["умножен", "умнож", "перемнож"],
    "гипотенуз": ["гипотенуз"],
    "катет": ["катет"],
    "корень": ["корн", "решен", "икс"],
    "дискриминант": ["дискриминант"],
    "площад": ["площад"],
    "основани": ["основан"],
    "высот": ["высот"],
    "коэффициент": ["коэффициент", "коэф"],
    "подоб": ["подоб"],
    "пропорц": ["пропорц", "отношен"],
    "одз": ["одз", "ненул", "област"],
    "сократ": ["сократ", "упрост"],
    "степен": ["степен", "показател"],
    "знак": ["знак", "направлен", "перевернул"],
    "меньше": ["меньше", "левее", "влево"],
    "больше": ["больше", "правее", "вправо", "крупнее"],
    "свойств": ["свойств", "правил", "теорем", "закономерн"],
    "дан": ["дан", "известн", "услов", "есть", "имеется"],
    "найти": ["найти", "ищу", "нужно", "определ", "вычисл", "посчитат", "найд", "ищем"],
    "угол": ["угол", "угл"],
    "половин": ["половин", "вдвое", "пополам", "полусумм"],
}
_END = ("ами", "ями", "ого", "его", "ому", "ему", "ыми", "ими", "ах", "ях", "ов", "ев",
        "ам", "ям", "ом", "ем", "ою", "ею", "ая", "яя", "ое", "ее", "ые", "ие", "ой",
        "ей", "ый", "ий", "ую", "юю", "ы", "и", "а", "я", "о", "е", "у", "ю", "ь", "й")


def normalize(text: str) -> str:
    t = str(text)
    for a, b in _SUP.items():
        t = t.replace(a, b)
    for a, b in (("−", "-"), ("–", "-"), ("—", "-"), ("·", "*"), ("×", "*"), ("÷", "/"),
                 ("√", "sqrt"), ("π", "pi"), ("х", "x"), ("Х", "x"), ("у", "y"),
                 ("^", "**"), ("\u00a0", " "), ("\\cdot", "*"), ("\\left", ""),
                 ("\\right", ""), ("$", ""), ("\\,", " ")):
        t = t.replace(a, b)
    t = re.sub(r"\\frac\{([^{}]*)\}\{([^{}]*)\}", r"(\1)/(\2)", t)
    t = re.sub(r"\\sqrt\{([^{}]*)\}", r"sqrt(\1)", t)
    if ", " not in t and "; " not in t:
        t = re.sub(r"(?<=\d),(?=\d)", ".", t)
    return t.strip()


def norm_words(text: str) -> str:
    t = str(text).lower().replace("ё", "е")
    t = re.sub(r"[^a-zа-я0-9\s]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def stem(w: str) -> str:
    for e in _END:
        if len(w) - len(e) >= 4 and w.endswith(e):
            return w[:-len(e)]
    return w


def tokens_of(text: str) -> set[str]:
    raw = norm_words(text).split()
    out = {w for w in raw} | {stem(w) for w in raw}
    for w in raw:
        s = stem(w)
        for canon, variants in SYN.items():
            if s == canon or any(_close(s, stem(v)) for v in variants):
                out.add(canon)
    return out


def _close(a: str, b: str) -> bool:
    if not a or not b:
        return False
    if a == b:
        return True
    if len(a) >= 4 and (b.startswith(a) or a.startswith(b)):
        return True
    return SequenceMatcher(None, a, b).ratio() >= 0.82


def _has(term: str, toks: set[str]) -> bool:
    t = norm_words(term)
    if not t:
        return False
    if " " in t:
        return all(_has(w, toks) for w in t.split())
    if re.fullmatch(r"-?\d+", t):
        return t in toks
    ts = stem(t)
    return any(_close(ts, tok) for tok in toks)


def words_to_numbers(text: str) -> list[int]:
    out, cur, seen, neg = [], 0, False, False
    for w in norm_words(text).split():
        if w in ("минус", "отрицательный", "отрицательная"):
            neg = True
            continue
        if w in _NUMWORDS:
            cur += _NUMWORDS[w]
            seen = True
            continue
        if seen:
            out.append(-cur if neg else cur)
            cur, seen, neg = 0, False, False
    if seen:
        out.append(-cur if neg else cur)
    return out


def numbers(text: str) -> list:
    t = normalize(text)
    t = re.sub(r"\*\*\s*\d+", " ", t)
    t = re.sub(r"\bx\s*\d\b", " x ", t)
    out = []
    for m in NUM_RE.findall(t):
        try:
            out.append(sp.Rational(m.replace(",", ".")))
        except (TypeError, ValueError, ZeroDivisionError):
            continue
    low = norm_words(text)
    if "корн" in low or t.count(",") >= 2:
        for grp in re.findall(r"-?\d+(?:,\d+)+", t):
            for part in grp.split(","):
                try:
                    out.append(sp.Rational(part))
                except (TypeError, ValueError):
                    continue
    out += [sp.Integer(v) for v in words_to_numbers(text)]
    return out


def result_numbers(text: str) -> list:
    t = normalize(text)
    if "=" in t:
        t = t.rsplit("=", 1)[1]
    return numbers(t)


def _eq(a, b) -> bool:
    try:
        return bool(sp.simplify(sp.sympify(a) - sp.sympify(b)) == 0)
    except Exception:
        return False


def _parse(s: str):
    s = normalize(s)
    if "=" in s:
        s = s.split("=")[-1]
    return parse_expr(s.strip().strip(";. "), transformations=TR, local_dict=LOCAL)


def equivalent(a: str, b: str) -> bool:
    try:
        pa, pb = _parse(a), _parse(b)
        if sp.simplify(pa - pb) == 0:
            return True
        for v in (2, 3, 5, 7, -2, sp.Rational(1, 2)):
            va, vb = complex(sp.N(pa.subs(X, v))), complex(sp.N(pb.subs(X, v)))
            if abs(va - vb) > 1e-6:
                return False
        return True
    except Exception:
        return False


def restatement(msg: str, task: dict) -> bool:
    toks = tokens_of(msg)
    prompt_words = {w for w in norm_words(task.get("prompt", "")).split() if len(w) >= 4}
    hits = sum(1 for w in prompt_words if _has(w, toks))
    pn = {str(n) for n in numbers(task.get("prompt", ""))}
    mn = {str(n) for n in numbers(msg)}
    return hits >= 2 or (hits >= 1 and bool(pn & mn))


def check_step(reply: str, step: dict) -> tuple[bool, str]:
    kind, target = step.get("k", "text"), str(step.get("v", ""))
    try:
        if kind == "num":
            tgt = sp.Rational(target)
            cands = result_numbers(reply)
            if not any(_eq(v, tgt) for v in cands) and len(norm_words(reply)) < 70:
                cands += numbers(reply)
            ok = any(_eq(v, tgt) for v in cands)
            return ok, step.get("t", "") if ok else ""
        if kind == "nums":
            tgts = [sp.Rational(p.strip()) for p in target.split(",") if p.strip()]
            vals = numbers(reply)
            ok = bool(tgts) and all(any(_eq(v, t) for v in vals) for t in tgts)
            return ok, step.get("t", "") if ok else ""
        if kind == "expr":
            ok = equivalent(reply, target)
            if not ok:
                for phrase in step.get("accept", []):
                    if all(_has(w, tokens_of(reply)) for w in norm_words(phrase).split()):
                        ok = True
                        break
            return ok, step.get("t", "") if ok else ""
        toks = tokens_of(reply)
        for phrase in step.get("accept", []):
            words = norm_words(phrase).split()
            if words and all(_has(w, toks) for w in words):
                return True, phrase
        for kw in target.split("|"):
            kw = kw.strip()
            if kw and _has(kw, toks):
                return True, kw
    except Exception:
        return False, ""
    return False, ""


def check_answer(reply: str, check: dict) -> tuple[bool, str]:
    try:
        kind = (check or {}).get("type")
        vals = numbers(reply)
        if kind == "equation":
            tgts = [sp.sympify(str(r)) for r in check.get("roots", [])]
            ok = bool(tgts) and all(any(_eq(v, t) for v in vals) for t in tgts)
        elif kind == "numeric":
            if sp.sympify(check.get("expected")) == 0:
                return False, "служебная проверка"
            tgt = sp.sympify(check.get("expected"))
            ok = any(_eq(v, tgt) for v in vals)
        else:
            ok = False
    except Exception:
        ok = False
    return ok, ("Ответ верный." if ok else "Ответ не совпал с эталоном.")


def evaluate(msg: str, task: dict, idx: int) -> dict:
    """Принимает ответ в любой форме и в любом порядке шагов."""
    steps = task.get("steps") or []
    if not steps:
        return {"kind": "none", "index": 0, "recognized": ""}
    idx = max(0, min(idx, len(steps) - 1))
    ok, rec = check_step(msg, steps[idx])
    if ok:
        return {"kind": "step", "index": idx, "recognized": rec}
    fok, _ = check_answer(msg, task.get("check", {}))
    if fok:
        return {"kind": "final", "index": None, "recognized": "финальный ответ"}
    for j in range(idx + 1, len(steps)):
        ok, rec = check_step(msg, steps[j])
        if ok:
            return {"kind": "later", "index": j, "recognized": steps[j].get("t", "")}
    if steps[idx].get("k", "text") == "text" and restatement(msg, task):
        return {"kind": "restatement", "index": idx, "recognized": "разбор условия"}
    partial = ""
    for kw in str(steps[idx].get("v", "")).split("|")[:6]:
        if kw.strip() and _has(kw.strip(), tokens_of(msg)):
            partial = kw.strip()
            break
    return {"kind": "none", "index": idx, "recognized": partial}


def verify_check(check: dict) -> tuple[bool, str]:
    try:
        kind = (check or {}).get("type")
        if kind == "numeric":
            val = float(sp.N(parse_expr(str(check["expression"]), transformations=TR)))
            exp = float(check["expected"])
            return abs(val - exp) < 1e-6, f"SymPy: {val:g} vs заявлено {exp:g}"
        if kind == "equation":
            expr = parse_expr(str(check["equation"]), transformations=TR, local_dict=LOCAL)
            roots = sp.solve(sp.Eq(expr, 0), X)
            decl = [sp.sympify(str(r)) for r in check.get("roots", [])]
            ok = len(roots) == len(decl) and all(any(_eq(a, b) for b in decl) for a in roots)
            return ok, f"SymPy: корни {[str(r) for r in roots]}"
        return False, "неизвестный тип проверки"
    except Exception as e:
        return False, f"проверка не выполнена: {e}"


def ensure_step_fields(task: dict) -> dict:
    steps = task.get("steps") or []
    for i, s in enumerate(steps):
        label = s.get("t", f"шаг {i + 1}")
        s.setdefault("k", "text")
        s.setdefault("v", "готов|сделал|понял")
        s.setdefault("accept", [])
        if not s.get("start"):
            s["start"] = f"Что нужно сделать, чтобы закрыть шаг «{label}»?"
        hints = list(s.get("hints") or [])
        base = task.get("hints") or []
        while len(hints) < 3:
            k = len(hints)
            hints.append(base[k] if k < len(base) else
                         [f"Вспомни, какое правило относится к шагу «{label}».",
                          f"Опиши словами, что именно требуется на шаге «{label}».",
                          f"Выполни только действие «{label}» и напиши его результат."][k])
        s["hints"] = hints[:3]
    task["steps"] = steps
    if not task.get("hints"):
        task["hints"] = [s["hints"][0] for s in steps[:4]] or ["С чего начнём?"]
    return task


def verify_steps(steps: list) -> tuple[bool, str]:
    if not isinstance(steps, list) or not steps:
        return False, "нет шагов"
    for s in steps:
        if not isinstance(s, dict) or not s.get("t"):
            return False, "шаг без названия"
        k = s.get("k", "text")
        try:
            if k == "num":
                sp.Rational(str(s.get("v")))
            elif k == "nums":
                [sp.Rational(p.strip()) for p in str(s.get("v")).split(",") if p.strip()]
            elif k == "expr":
                _parse(str(s.get("v")))
            elif not s.get("v"):
                return False, "текстовый шаг без ключевых слов"
        except Exception:
            return False, f"непроверяемая цель шага «{s.get('t')}»"
    return True, f"{len(steps)} шага проверены"


def target_tokens(task: dict, step_index: int | None = None) -> set[str]:
    out: set[str] = set()
    steps = task.get("steps") or []
    if step_index is not None and 0 <= step_index < len(steps):
        s = steps[step_index]
        if s.get("k") in ("num", "nums"):
            for p in str(s.get("v", "")).split(","):
                p = p.strip()
                if not p:
                    continue
                out.add(p.lstrip("-"))
                try:
                    f = float(sp.Rational(p))
                    out.add(f"{f:g}")
                    out.add(f"{f:g}".replace(".", ","))
                except Exception:
                    pass
    chk = task.get("check") or {}
    for r in chk.get("roots", []) or []:
        out.add(str(r))
    if chk.get("expected") is not None and str(chk["expected"]) != "0":
        out.add(str(chk["expected"]))
    prompt_nums = {str(n) for n in numbers(task.get("prompt", ""))}
    return {t for t in out if t and t not in {"0", "1"}} - prompt_nums