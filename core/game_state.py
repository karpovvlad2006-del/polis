"""Состояние игры, когнитивный след и посев демо-класса."""
from __future__ import annotations

import json
import random
import time
from pathlib import Path

from core.knowledge_graph import BY_ID, NODES, topo_order

STATE_PATH = Path("data/polis_state.json")
ORDER = topo_order()
LEVELS = [(0, "Подмастерье"), (120, "Инженер"), (320, "Архитектор"), (700, "Магистр")]
XP = {"step": 8, "handover": 25, "twin": 40, "complete": 60, "inspect": 15, "hint": -3}
NAMES = ["Артём К.", "Соня М.", "Тимур А.", "Лера П.", "Никита С.", "Даша В.", "Марк Т."]


def level_of(xp: int) -> tuple[str, int, int]:
    name, floor = LEVELS[0]
    for i, (thr, nm) in enumerate(LEVELS):
        if xp >= thr:
            name, floor = nm, thr
            nxt = LEVELS[i + 1][0] if i + 1 < len(LEVELS) else thr + 300
    return name, floor, nxt


def _student(sid: str, name: str, rng: random.Random, self_profile: bool = False) -> dict:
    mastery, skill_bias = {}, rng.uniform(0.35, 0.95)
    for i, s in enumerate(ORDER):
        p = max(0.0, skill_bias - i * 0.07 + rng.uniform(-0.18, 0.18))
        mastery[s] = 1.0 if p > 0.62 else (round(p, 2) if p > 0.12 else 0.0)
    if self_profile:
        mastery = {s: (1.0 if i < 4 else 0.0) for i, s in enumerate(ORDER)}
    xp = int(sum(mastery.values()) * 68) + rng.randint(0, 40)
    events = []
    now = time.time()
    for s, m in mastery.items():
        if m >= 1.0:
            hints = rng.choice([0, 1, 1, 2, 3])
            for k in range(rng.randint(2, 4)):
                events.append({"ts": now - rng.randint(3600, 6 * 86400), "student": sid, "skill": s,
                               "type": "step", "hint": hints, "detail": BY_ID[s]["title"]})
            events.append({"ts": now - rng.randint(1800, 5 * 86400), "student": sid, "skill": s,
                           "type": "complete", "hint": hints, "detail": "объект сдан"})
    events.sort(key=lambda e: e["ts"])
    return {"id": sid, "name": name, "self": self_profile, "xp": xp,
            "mastery": mastery, "events": events[-40:], "seconds": rng.randint(900, 5400)}


def default_state() -> dict:
    rng = random.Random(7)
    students = [_student("me", "Ты", rng, True)]
    students += [_student(f"s{i + 1}", n, rng) for i, n in enumerate(NAMES)]
    return {"students": students, "assignments": [{"skill": "quad_eq", "ts": time.time() - 7200,
                                                  "note": "Контрольная в пятницу"}],
            "inspections": [{"skill": "quad_roots", "due": time.time() - 60, "done": False}],
            "settings": {"sound": True, "screen_limit": 20, "expeditions": True},
            "created": time.time()}


def load() -> dict:
    if STATE_PATH.exists():
        try:
            return json.loads(STATE_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    st = default_state()
    save(st)
    return st


def save(state: dict) -> None:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")


def me(state: dict) -> dict:
    return next(s for s in state["students"] if s["self"])


def log(state: dict, kind: str, skill: str, hint: int = 0, detail: str = "",
        student: str = "me") -> None:
    st = next(s for s in state["students"] if s["id"] == student)
    st["events"].append({"ts": time.time(), "student": student, "skill": skill,
                         "type": kind, "hint": hint, "detail": detail})
    st["events"] = st["events"][-300:]
    st["xp"] = max(0, st["xp"] + XP.get(kind, 0))
    save(state)


def award(state: dict, kind: str) -> int:
    st = me(state)
    delta = XP.get(kind, 0)
    st["xp"] = max(0, st["xp"] + delta)
    save(state)
    return delta


def complete_skill(state: dict, skill: str, hint: int) -> None:
    st = me(state)
    st["mastery"][skill] = 1.0
    for days in (3, 7):
        state["inspections"].append({"skill": skill, "due": time.time() + days * 86400, "done": False})
    log(state, "complete", skill, hint, "объект сдан")


def analytics(student: dict) -> dict:
    ev = student["events"]
    done = [e for e in ev if e["type"] == "complete"]
    indep = [e for e in done if e["hint"] <= 1]
    steps = [e for e in ev if e["type"] == "step"]
    return {"built": sum(1 for v in student["mastery"].values() if v >= 1.0),
            "mastery": round(100 * sum(student["mastery"].values()) / len(ORDER)),
            "independent": round(100 * len(indep) / len(done)) if done else 0,
            "avg_hint": round(sum(e["hint"] for e in done) / len(done), 2) if done else 0.0,
            "steps": len(steps), "completions": len(done),
            "minutes": round(student.get("seconds", 0) / 60),
            "cheats": sum(1 for e in ev if e["type"] == "cheat")}


def class_matrix(state: dict) -> list[dict]:
    return [{"name": s["name"], "id": s["id"], **{n["id"]: s["mastery"].get(n["id"], 0.0) for n in NODES}}
            for s in state["students"]]


def reset_me(state: dict) -> None:
    rng = random.Random(int(time.time()))
    fresh = _student("me", "Ты", rng, True)
    fresh["mastery"] = {s: 0.0 for s in ORDER}
    fresh["xp"], fresh["events"], fresh["seconds"] = 0, [], 0
    state["students"] = [fresh if s["self"] else s for s in state["students"]]
    state["inspections"] = []
    save(state)