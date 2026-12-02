"""Методист: программа, задачи из учебника, экспедиции из тематического банка, проверка SymPy."""
from __future__ import annotations

import json
import re

from agents.prompts import EXPEDITION_SYSTEM, METHODIST_SYSTEM
from core import expeditions, figures, hints
from core.choices import is_choice_task
from core.gigachat_client import GigaChatClient, GigaChatError
from core.knowledge_graph import BY_ID, topo_order
from core.mathcheck import ensure_step_fields, verify_check, verify_steps
from rag.store import VectorStore


def extract_json(text: str) -> dict | None:
    t = re.sub(r"```(?:json)?", "", text).strip()
    a, b = t.find("{"), t.rfind("}")
    if a == -1 or b <= a:
        return None
    try:
        d = json.loads(t[a:b + 1])
        return d if isinstance(d, dict) else None
    except json.JSONDecodeError:
        return None


class Methodist:
    def __init__(self, client: GigaChatClient, store: VectorStore):
        self.client, self.store = client, store

    # ---------- программа ----------
    def program(self, textbook_id: str, order_by_book: bool = False) -> list[dict]:
        rows = []
        for i, sid in enumerate(topo_order(), 1):
            node = BY_ID[sid]
            th = self.store.search(node["title"], k=1, textbook_id=textbook_id, skill_id=sid, kinds=["theory"])
            if not th:
                continue
            tasks = self.store.search(node["title"], k=50, textbook_id=textbook_id, skill_id=sid, kinds=["task"])
            meta = th[0].get("meta", {})
            rows.append({"№": i, "seq": meta.get("seq", i), "skill_id": sid,
                         "Тема учебника": meta.get("book_title") or node["title"],
                         "Навык": node["title"], "Объект города": node["building"],
                         "Глава": th[0]["chapter"], "Задач в учебнике": len(tasks)})
        if order_by_book:
            rows.sort(key=lambda r: r["seq"])
            for i, r in enumerate(rows, 1):
                r["№"] = i
        return rows

    def book_tasks(self, textbook_id: str, skill_id: str) -> list[dict]:
        out = []
        for c in self.store.search("задача условие", k=60, textbook_id=textbook_id,
                                   skill_id=skill_id, kinds=["task"]):
            t = c["meta"].get("task")
            if t:
                out.append({**t, "chapter": c["chapter"], "chunk": c["id"],
                            "seq": c["meta"].get("seq", 0)})
        return sorted(out, key=lambda t: (t["seq"], str(t.get("book_number", ""))))

    def pick_book_task(self, textbook_id: str, skill_id: str, used: list[str] | None = None):
        pool = self.book_tasks(textbook_id, skill_id)
        if not pool:
            return None
        used = set(used or [])
        task = next((t for t in pool if t["chunk"] not in used), pool[0])
        task = dict(task)
        task.update({"skill_id": skill_id, "textbook_id": textbook_id, "off_program": False,
                     "sources": [task["chunk"]], "generated_by": "учебник школы",
                     "verification": "📘 задача из школьного учебника" +
                                     (" · на проверку учителю" if task.get("needs_review") else "")})
        return self._decorate(task)

    # ---------- оформление ----------
    def _decorate(self, task: dict) -> dict:
        task = ensure_step_fields(task)
        task["hints"] = hints.augment_task(task)
        task["figure"] = figures.infer_figure(task)
        task["answer_mode"] = "choice" if is_choice_task(task) else "text"
        return task

    # ---------- экспедиции ----------
    def _expedition(self, theme: str, difficulty: int, used: list[str] | None) -> dict | None:
        key = expeditions.key_of(theme)
        bank = expeditions.pick(key, difficulty, used)
        if bank:
            bank.update({"skill_id": "expedition", "textbook_id": None, "off_program": True,
                         "theme_key": key, "theme_label": expeditions.THEMES[key]["label"],
                         "sources": [bank["id"]], "generated_by": "банк экспедиций",
                         "source_note": expeditions.THEMES[key]["source"],
                         "verification": "✅ банк: ответ проверен SymPy", "analogue": False})
            bank = self._decorate(bank)
            bank["answer_mode"] = "text"
            return bank
        return None

    def _expedition_llm(self, key: str, difficulty: int) -> dict | None:
        meta = expeditions.THEMES[key]
        user = (f"Тема СТРОГО: {meta['label']}. Сюжет: {meta['desc']} "
                f"Сложность {difficulty} из 3. Условие обязано содержать слова темы "
                f"({', '.join(meta['keys'][:5])}) и все числовые допущения для точного ответа. "
                f"2–3 шага с машиночитаемыми целями, 5+ подсказок, check numeric. Верни JSON.")
        data = self._ask_json(EXPEDITION_SYSTEM, user)
        if not data or not data.get("prompt"):
            return None
        if not expeditions.matches(key, data["prompt"]):
            return None
        data = ensure_step_fields(data)
        ok_c, note_c = verify_check(data.get("check", {}))
        ok_s, note_s = verify_steps(data.get("steps", []))
        if not (ok_c and ok_s):
            return None
        data.update({"skill_id": "expedition", "textbook_id": None, "off_program": True,
                     "theme_key": key, "theme_label": meta["label"], "sources": [],
                     "generated_by": self.client.model if not self.client.mock else "MOCK",
                     "source_note": "сгенерировано по теме", "verification": f"✅ {note_c}",
                     "analogue": False})
        data = self._decorate(data)
        data["answer_mode"] = "text"
        return data

    # ---------- генерация ----------
    def generate_task(self, skill_id: str, textbook_id: str | None, difficulty: int = 2,
                      off_program: bool = False, theme: str | None = None,
                      analogue: bool = False, avoid: str | None = None,
                      prefer_book: bool = False, used: list[str] | None = None) -> dict:
        if off_program:
            key = expeditions.key_of(theme or "finance")
            exp = self._expedition(key, difficulty, used)
            if exp:
                return exp
            exp = self._expedition_llm(key, difficulty)
            if exp:
                return exp
            exp = self._expedition(key, difficulty, None)   # банк без учёта использованных
            if exp:
                return exp
            return {"unavailable": True, "skill_id": "expedition",
                    "prompt": "В этой теме банк временно пуст.", "verification": "⚠️ нет задачи"}

        if prefer_book and not analogue:
            book = self.pick_book_task(textbook_id, skill_id, used)
            if book:
                return book
        sources: list[str] = []
        node = BY_ID.get(skill_id, {"title": skill_id})
        ctx = self.store.search(f"{node['title']} правило алгоритм решение", k=5,
                                textbook_id=textbook_id, skill_id=skill_id)
        if not ctx:
            ctx = self.store.search(f"{node['title']} правило алгоритм", k=5, skill_id=skill_id)
        sources = [c["id"] for c in ctx]
        context = "\n\n".join(f"[{c['kind']}] {c['text']}" for c in ctx) or "Контекст пуст."
        extra = " Это РАЗБОРНЫЙ АНАЛОГ: тот же метод, другие числа и сюжет." if analogue else ""
        if avoid:
            extra += f" Не используй числа из условия: {avoid[:200]}"
        user = (f"Контекст учебника:\n{context}\n\nТема: {node['title']}. "
                f"Сложность {difficulty} из 3.{extra} Составь одну новую задачу, верни JSON.")

        data = self._ask_json(METHODIST_SYSTEM, user)
        if not data or not data.get("prompt"):
            return self._fallback(skill_id, textbook_id, "модель не вернула валидный JSON")
        data = ensure_step_fields(data)
        ok_c, note_c = verify_check(data.get("check", {}))
        ok_s, note_s = verify_steps(data.get("steps", []))
        if not (ok_c and ok_s):
            fb = self._fallback(skill_id, textbook_id, f"{note_c}; {note_s}")
            if fb.get("unavailable"):
                return fb
            fb["rejected"] = str(data.get("prompt", ""))[:160]
            return fb
        data.update({"skill_id": skill_id, "textbook_id": textbook_id, "off_program": False,
                     "sources": sources, "verification": f"✅ {note_c} · {note_s}",
                     "generated_by": self.client.model if not self.client.mock else "MOCK",
                     "analogue": analogue})
        return self._decorate(data)

    def twin(self, task: dict, difficulty: int = 2) -> dict:
        t = self.generate_task(task.get("skill_id", "quad_eq"), task.get("textbook_id"),
                               difficulty, avoid=task.get("prompt"))
        t["twin"] = True
        return t

    def worked_solution(self, task: dict) -> str:
        lines = [f"**{task['prompt']}**", ""]
        for i, s in enumerate(task.get("steps", []), 1):
            lines.append(f"{i}. {s['t']} → `{s['v']}`")
        lines.append(f"\nОтвет: **{task.get('answer', '—')}**")
        return "\n".join(lines)

    def _ask_json(self, system: str, user: str) -> dict | None:
        if self.client.mock:
            return None
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        for _ in (1, 2):
            try:
                raw = self.client.chat(messages, temperature=0.7, max_tokens=1400)
            except GigaChatError:
                return None
            data = extract_json(raw)
            if data:
                return data
            messages = [{"role": "system", "content": system},
                        {"role": "user", "content": user + "\nВерни ТОЛЬКО JSON по схеме."}]
        return None

    def _fallback(self, skill_id: str, textbook_id: str | None, reason: str) -> dict:
        for kwargs in ({"textbook_id": textbook_id, "skill_id": skill_id}, {"skill_id": skill_id}):
            found = self.store.search("задача условие", k=1, kinds=["task"], **kwargs)
            if found and found[0]["meta"].get("task"):
                task = dict(found[0]["meta"]["task"])
                task.update({"skill_id": skill_id, "textbook_id": found[0]["textbook_id"],
                             "off_program": False, "sources": [found[0]["id"]],
                             "generated_by": "корпус", "verification": "🛟 эталон из корпуса: " + reason})
                return self._decorate(task)
        return {"unavailable": True, "skill_id": skill_id,
                "prompt": "По этой теме пока нет проверенной задачи.", "verification": "⚠️ " + reason}