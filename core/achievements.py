"""Ачивки и рейтинг класса: считаются из реальных событий профиля."""
from __future__ import annotations

import time

from core import game_state as gs


def _ev(profile: dict, *types: str) -> list[dict]:
    return [e for e in profile.get("events", []) if e["type"] in types]


def days_active(profile: dict) -> int:
    return len({time.strftime("%Y-%m-%d", time.localtime(e["ts"]))
                for e in profile.get("events", [])})


def compute(state: dict, profile: dict) -> list[dict]:
    a = gs.analytics(profile)
    built = a["built"]
    xp = profile.get("xp", 0)
    hands = _ev(profile, "handover")
    best_hand = 0
    for e in hands:
        d = e.get("detail", "")
        if "/3" in d:
            try:
                best_hand = max(best_hand, int(d.split("·")[-1].strip().split("/")[0]))
            except Exception:
                pass
    misses = {e["skill"] for e in _ev(profile, "miss")}
    comeback = any(e["skill"] in misses for e in _ev(profile, "step"))
    exps = [e for e in _ev(profile, "start") if "экспедиция" in e.get("detail", "")]
    insps = _ev(profile, "inspect")
    days = days_active(profile)

    def ach(aid, icon, title, desc, earned, progress=""):
        return {"id": aid, "icon": icon, "title": title, "desc": desc,
                "earned": bool(earned), "progress": progress}

    return [
        ach("first", "🏗", "Первый объект", "Сдать первый квартал города", built >= 1, f"{min(built,1)}/1"),
        ach("three", "🧱", "Строитель", "Сдать три объекта", built >= 3, f"{min(built,3)}/3"),
        ach("half", "🏛", "Архитектор квартала", "Сдать семь объектов", built >= 7, f"{min(built,7)}/7"),
        ach("solo", "🧠", "Сам додумал", "Доля решений без подсказок ≥ 60%", a["independent"] >= 60 and built >= 1,
            f"{a['independent']}%"),
        ach("comeback", "🔥", "Камбэк", "Закрыть шаг после серии ошибок", comeback),
        ach("teacher", "🗣", "Объяснил как учитель", "Приёмка с оценкой 3/3", best_hand >= 3,
            f"{best_hand}/3"),
        ach("honest", "🛡", "Честная игра", "Ни одного перехвата списывания при 5+ шагах",
            a["cheats"] == 0 and a["steps"] >= 5, f"{a['steps']} шагов"),
        ach("inspect", "🔍", "Инспектор", "Пройти инспекцию знания", len(insps) >= 1, f"{len(insps)}/1"),
        ach("exped", "🧭", "Экспедиционер", "Взять внепрограммную экспедицию", len(exps) >= 1, f"{len(exps)}/1"),
        ach("xp100", "💯", "Сотня XP", "Набрать 100 XP", xp >= 100, f"{xp}/100"),
        ach("week", "📅", "Неделя с нами", "7 дней активности", days >= 7, f"{days}/7"),
        ach("school", "📘", "По школьному учебнику", "Учиться по учебнику, который загрузил учитель",
            bool(state.get("settings", {}).get("school_book")) and built >= 1),
    ]


def leaderboard(state: dict) -> list[dict]:
    rows = []
    for s in state.get("students", []):
        an = gs.analytics(s)
        rows.append({"name": s.get("name", "—"), "xp": s.get("xp", 0),
                     "mastery": an["mastery"], "built": an["built"],
                     "independent": an["independent"], "self": bool(s.get("self"))})
    rows.sort(key=lambda r: (-r["xp"], -r["mastery"]))
    for i, r in enumerate(rows, 1):
        r["rank"] = i
    return rows
