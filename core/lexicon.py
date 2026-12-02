"""Детектор слов по разделам математики: засчитывает объяснение в любой форме,
если в нём есть маркеры хода мысли. Никогда не блокирует ученика."""
from __future__ import annotations

from core.mathcheck import _close, norm_words, stem

GENERIC_METHOD = ["метод", "способ", "формул", "правил", "теорем", "алгоритм", "шаг", "схем",
                  "порядок", "последовательн", "прием", "подход"]
GENERIC_ACTIONS = ["снача", "потом", "затем", "после", "подстав", "вычисл", "посчит", "умнож",
                   "раздел", "сложил", "слож", "вычел", "вычита", "разлож", "сократ", "упрост",
                   "перенес", "привел", "извлек", "возвел", "провер", "подобрал", "сравнил",
                   "выразил", "записал", "нашел", "решал", "шел", "использова", "примен",
                   "рассужда", "подумал", "понял", "делал", "сделал", "обычн"]
CONNECTIVES = ["потому", "так как", "значит", "поэтому", "чтобы", "если", "тогда", "следовательно",
               "отсюда", "так что", "ведь", "именно", "то есть"]

TOPIC = {
    "rat_frac": ["одз", "знаменател", "числител", "множител", "разность квадратов", "сократ",
                 "общий", "дроб", "ненул", "не равен нулю", "область", "допустим"],
    "frac_ops": ["общий знаменател", "привел", "домнож", "числител", "дроб", "сократ", "обратн",
                 "знаменател", "ноз", "нок"],
    "quad_roots": ["корень", "подкорен", "квадрат", "модул", "неотрицатель", "извлек", "множител",
                   "радикал"],
    "quad_eq": ["коэффициент", "дискриминант", "корн", "формул", "стандартн", "приведен",
                "подстав", "два а", "минус б", "уравнен"],
    "discriminant": ["дискриминант", "знак", "четыре а ц", "больше нуля", "меньше нуля",
                     "число корней", "два корня", "нет корней", "отрицательн", "положительн"],
    "vieta": ["виет", "сумм", "произведен", "подобрал", "приведен", "коэффициент", "делител"],
    "ineq": ["неравенств", "знак", "перевернул", "отрицательн", "промежут", "границ", "больше",
             "меньше", "перенес", "влево", "вправо"],
    "int_pow": ["степен", "показател", "основани", "сложил показател", "отрицательн показател",
                "обратн", "единиц"],
    "quad_fig": ["параллелограмм", "угол", "соседн", "прилежащ", "противоположн", "сумм",
                 "сторон", "диагонал", "свойств", "равны", "развернут", "прямая линия"],
    "area": ["площад", "основани", "высот", "полусумм", "трапеци", "треугольник", "формул",
             "половин", "среднее"],
    "pythagoras": ["пифагор", "гипотенуз", "катет", "квадрат", "прямой угол", "сумм квадратов",
                   "корень", "теорем", "против прямого"],
    "similar": ["подоб", "коэффициент", "пропорц", "сходствен", "углы", "отношен", "раза",
                "масштаб"],
    "circle": ["окружност", "вписан", "центральн", "дуг", "половин", "радиус", "касательн",
               "диаметр", "хорд"],
}
ALGEBRA = ["rat_frac", "frac_ops", "quad_roots", "quad_eq", "discriminant", "vieta", "ineq", "int_pow"]
GEOMETRY = ["quad_fig", "area", "pythagoras", "similar", "circle"]


def _hits(words: list[str], text: str, tokens: set[str]) -> list[str]:
    found = []
    for w in words:
        nw = norm_words(w)
        if not nw:
            continue
        if " " in nw:
            if nw in text or all(any(_close(stem(p), t) for t in tokens) for p in nw.split()):
                found.append(w)
            continue
        sw = stem(nw)
        if sw in text or any(_close(sw, t) for t in tokens):
            found.append(w)
    return found


def detect(text: str, skill_id: str) -> dict:
    raw = norm_words(text)
    tokens = {stem(w) for w in raw.split()} | set(raw.split())
    topic_words = TOPIC.get(skill_id, [])
    if skill_id in ALGEBRA:
        topic_words = topic_words + ["уравнен", "выражен", "коэффициент", "степен", "корн", "дроб"]
    elif skill_id in GEOMETRY:
        topic_words = topic_words + ["фигур", "угол", "сторон", "треугольник", "чертеж", "теорем"]
    topic = _hits(topic_words, raw, tokens)
    actions = _hits(GENERIC_ACTIONS, raw, tokens)
    methods = _hits(GENERIC_METHOD, raw, tokens)
    links = _hits(CONNECTIVES, raw, tokens)
    markers = list(dict.fromkeys(topic + methods + actions + links))
    points = 2 * len(topic) + len(methods) + len(actions) + len(links)
    if len(raw) >= 40:
        points += 1
    if len(raw) >= 120:
        points += 1
    return {"topic": topic, "actions": actions, "methods": methods, "links": links,
            "markers": markers, "points": points, "length": len(raw)}


def score_explanation(task: dict, text: str, attempts: int = 0) -> dict:
    """Приёмка в любой форме. Порог мягкий, после двух попыток — зачёт всегда."""
    skill = task.get("skill_id", "")
    d = detect(text or "", skill)
    has_any = bool(d["markers"])
    accept = (d["points"] >= 2) or (has_any and d["length"] >= 12) or attempts >= 2 or d["length"] >= 90
    score = 3 if d["points"] >= 6 else (2 if accept else (1 if has_any else 0))
    shown = ", ".join(d["markers"][:6]) if d["markers"] else "пока ничего конкретного"
    if accept:
        verdict = "Ход мысли засчитан" if score >= 2 else "Принято с оговоркой"
        feedback = (f"Я услышал: {shown}. Этого достаточно — ты показал именно рассуждение, "
                    f"а не заученную фразу.")
        if score >= 3:
            feedback = f"Сильное объяснение: {shown}. Видно и метод, и обоснование."
        if attempts >= 2 and score < 2:
            feedback = "Засчитываю. В следующий раз добавь одно «потому что» — и будет идеально."
    else:
        verdict = "Нужно чуть больше"
        feedback = ("Напиши хотя бы одно действие своими словами: «сначала разложил», "
                    "«потом сократил», «применил теорему». Любая формулировка подойдёт.")
    return {"score": score, "accept": accept, "verdict": verdict, "feedback": feedback,
            "markers": d["markers"], "points": d["points"]}


def topic_words(skill_id: str) -> list[str]:
    return TOPIC.get(skill_id, [])