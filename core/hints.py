"""Лестница подсказок: минимум 5 разных по ФОРМЕ на шаг, без повторов."""
from __future__ import annotations

import re

from core.mathcheck import norm_words

ANALOGY = {
    "rat_frac": "Дробь — как рецепт: если умножить все ингредиенты на одно число, вкус не изменится. "
                "Что здесь можно «умножить» или «сократить»?",
    "frac_ops": "Дроби — как разные линейки: пока деления разные, складывать нельзя. "
                "Как привести их к одним делениям?",
    "quad_roots": "Корень — это вопрос «какое число возвели в квадрат?». Задай этот вопрос вслух.",
    "quad_eq": "Уравнение — как весы: что делаешь слева, делай и справа. Что мешает уравновесить?",
    "discriminant": "Дискриминант — как светофор: важен не размер, а цвет. Какой сейчас «цвет»?",
    "vieta": "Виета — как загадка «сумма и произведение двух чисел». Подбирай пару, а не решай заново.",
    "ineq": "Неравенство — как стрелка компаса: умножил на минус — стрелка развернулась. Куда смотрит?",
    "int_pow": "Степени — как этажи: при умножении этажи складываются. На каком этаже окажешься?",
    "quad_fig": "Параллелограмм — как перекошенная рама: соседние углы вместе дают прямую линию. "
                "Что это значит для их суммы?",
    "area": "Площадь — как плитка: сколько квадратов уложится. Какую формулу плитки берём?",
    "pythagoras": "Лестница у стены: пол и стена — катеты, лестница — гипотенуза. Что здесь чему соответствует?",
    "similar": "Подобие — как фотография в увеличении: все стороны растут в одно и то же число раз. "
               "Во сколько раз растёт эта?",
    "circle": "Вписанный угол — как взгляд со стороны: он видит дугу вдвое скромнее, чем взгляд из центра. "
              "Что делим пополам?",
}
META = [
    "Разбей этот шаг на два действия. Какое из них ты уже умеешь делать?",
    "Скажи одним словом, что именно ты ищешь на этом шаге.",
    "Что мешает больше: непонятное правило или само вычисление?",
]
STRUCTURE = [
    "Запиши только формулу, без чисел. Какая она?",
    "Опиши порядок действий словами: сначала…, потом…",
    "Назови правило темы — и я подскажу, куда его приложить.",
]


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", norm_words(s)).strip()


def augment_task(task: dict) -> list[str]:
    """Гарантирует ≥5 непохожих подсказок уровня задачи."""
    out = list(task.get("hints") or [])
    sid = task.get("skill_id", "")
    extras = [ANALOGY.get(sid, ANALOGY["quad_eq"]),
              "Посмотри на чертёж или карточку формулы: что дано, а что помечено знаком «?»?",
              STRUCTURE[0], META[0],
              "Отбрось то, что точно не подходит. Что осталось?"]
    for e in extras:
        if _norm(e) not in {_norm(x) for x in out}:
            out.append(e)
    return out[:8]


def pool(task: dict, idx: int, theory: str = "", figure: dict | None = None,
         choice: bool = False) -> list[dict]:
    steps = task.get("steps") or []
    idx = max(0, min(idx, len(steps) - 1)) if steps else 0
    step = steps[idx] if steps else {}
    authored = step.get("hints") or []
    items: list[dict] = []

    def add(text: str, form: str, level: int):
        if text and _norm(text) not in {_norm(i["text"]) for i in items}:
            items.append({"text": text, "form": form, "level": level})

    add(step.get("start") or "С чего начнём этот шаг?", "orient", 0)
    if len(authored) > 0:
        add(authored[0], "concept", 1)
    if len(authored) > 1:
        add(authored[1], "action", 2)
    if len(authored) > 2:
        add(authored[2], "structure", 3)
    for i, h in enumerate(task.get("hints") or []):
        add(h, ["concept", "action", "structure", "analogy", "meta"][i % 5], min(4, 1 + i // 2))
    if theory:
        add(f"В учебнике сказано: {theory[:200]} Как это применить здесь?", "concept", 1)
    if figure:
        given = ", ".join(f"{k} = {v}" for k, v in (figure.get("given") or {}).items())
        add(f"Посмотри на чертёж: {given or 'условие подписано'}. Что отмечено знаком «?» — "
            f"это и есть цель шага.", "visual", 3)
    else:
        add("Нарисуй ситуацию на бумаге: что известно, а что нужно найти?", "visual", 3)
    add(ANALOGY.get(task.get("skill_id", ""), ANALOGY["quad_eq"]), "analogy", 4)
    for m in META:
        add(m, "meta", 4)
    for s in STRUCTURE:
        add(s, "structure", 3)
    if choice:
        add("Отбрось варианты, которые нарушают правило темы. Сколько осталось?", "eliminate", 2)
    return items


def next_hint(task: dict, idx: int, level: int, used: list[str] | None = None,
              theory: str = "", figure: dict | None = None, choice: bool = False) -> dict:
    items = pool(task, idx, theory, figure, choice)
    seen = {_norm(u) for u in (used or [])}
    want = {0: ["orient"], 1: ["concept"], 2: ["action", "eliminate"],
            3: ["structure", "visual"], 4: ["analogy", "meta"]}.get(min(4, max(0, level)), ["concept"])
    for group in (want, None):
        for it in items:
            if group and it["form"] not in group:
                continue
            if _norm(it["text"]) not in seen:
                return it
    fresh = [i for i in items if _norm(i["text"]) not in seen]
    if fresh:
        return fresh[0]
    base = items[min(len(items) - 1, max(0, level))]
    return {"text": "Другими словами: " + base["text"], "form": base["form"], "level": level}


def available(task: dict, idx: int, theory: str = "", figure: dict | None = None,
              choice: bool = False) -> int:
    return len(pool(task, idx, theory, figure, choice))