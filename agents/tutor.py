"""Дельта: тёплая поддержка, непохожие подсказки, приём объяснений в любой форме."""
from __future__ import annotations

import json
import re
from difflib import SequenceMatcher

from agents.prompts import HINT_LEVELS, TUTOR_SYSTEM
from core import hints as H
from core import praise
from core.gigachat_client import GigaChatClient, GigaChatError
from core.lexicon import score_explanation
from core.mathcheck import norm_words, target_tokens
from rag.store import VectorStore

HELP_WORDS = ["не понимаю", "не знаю", "не понял", "не поняла", "помоги", "подскажи", "подсказк",
              "как это", "что такое", "почему", "объясни", "застрял", "застряла", "сложно",
              "не получается", "не могу", "поясни", "что делать", "с чего начать", "не понимаешь"]
FRUSTRATION = ["не понимаешь", "бесит", "достало", "не могу больше", "туплю", "надоело",
               "не получается", "сдаюсь", "не знаю"]
QUESTION_WORDS = ["как", "почему", "зачем", "что такое", "какое правило", "какая формула", "где"]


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


def _leaks(reply: str, forbidden: set[str]) -> bool:
    tokens = {t.replace(",", ".") for t in re.findall(r"\d+(?:[.,]\d+)?", reply)}
    return any(f.replace(",", ".") in tokens for f in forbidden)


def _too_similar(text: str, history: list[dict]) -> bool:
    n = norm_words(text)
    for m in history[-5:]:
        if m.get("role") not in ("tutor", "system"):
            continue
        prev = norm_words(m.get("text", ""))
        if not prev:
            continue
        if n == prev or SequenceMatcher(None, n, prev).ratio() >= 0.84:
            return True
    return False


class Tutor:
    def __init__(self, client: GigaChatClient, store: VectorStore):
        self.client, self.store = client, store

    # ---------- контекст ----------
    def theory(self, task: dict) -> str:
        found = self.store.search(str(task.get("skill_id", "")) + " правило свойство теорема", k=4,
                                  skill_id=task.get("skill_id"))
        for c in found:
            if c["kind"] == "theory":
                return c["text"].split(". ", 1)[-1].strip()[:230]
        return ""

    _theory = theory

    def _context(self, task: dict) -> str:
        found = self.store.search(str(task.get("skill_id", "")) + " правило алгоритм", k=4,
                                  skill_id=task.get("skill_id"))
        return "\n".join(f"[{c['kind']}] {c['text']}" for c in found) or "Контекст недоступен."

    @staticmethod
    def intent(msg: str) -> str:
        t = norm_words(msg)
        if any(w in t for w in FRUSTRATION):
            return "frustration"
        if any(w in t for w in HELP_WORDS):
            return "help"
        if t.endswith("?") or any(t.startswith(w) for w in QUESTION_WORDS):
            return "question"
        return "answer"

    # ---------- подсказки ----------
    def hint(self, task: dict, idx: int, level: int, history: list[dict] | None = None,
             choice: bool = False) -> str:
        used = [m["text"] for m in (history or []) if m.get("role") == "tutor"]
        item = H.next_hint(task, idx, level, used, self.theory(task), task.get("figure"), choice)
        text = item["text"]
        if _leaks(text, target_tokens(task, idx)):
            steps = task.get("steps") or []
            label = steps[idx]["t"] if idx < len(steps) else "текущий шаг"
            text = f"Сфокусируйся только на действии «{label}». Что получится, если сделать лишь его?"
        return text

    def hint_count(self, task: dict, idx: int, choice: bool = False) -> int:
        return H.available(task, idx, self.theory(task), task.get("figure"), choice)

    # ---------- мгновенные реплики (без LLM) ----------
    def quick(self, task: dict, idx: int, kind: str, history: list[dict],
              steps: list | None = None, extra: str = "") -> dict:
        steps = steps or task.get("steps") or []
        hist_txt = [m["text"] for m in history if m.get("role") == "tutor"]
        if kind == "step":
            lead = praise.line("comeback" if extra == "comeback" else "step", hist_txt)
            nxt = steps[idx] if idx < len(steps) else None
            tail = (nxt.get("start") if nxt else
                    "Все шаги собраны. Расскажи своими словами, каким методом ты шёл — и сдадим объект.")
            return {"reply": f"{lead} {tail}", "source": "Дельта"}
        if kind == "choice_wrong":
            lead = praise.line("choice_wrong", hist_txt)
            return {"reply": f"{lead} {self.hint(task, idx, 2, history, choice=True)}",
                    "source": "Дельта"}
        if kind == "handover":
            return {"reply": praise.line("handover", hist_txt), "source": "Дельта"}
        if kind == "complete":
            return {"reply": praise.line("complete", hist_txt), "source": "Дельта"}
        lead = praise.line("effort", hist_txt)
        return {"reply": f"{lead} {self.hint(task, idx, 1, history)}", "source": "Дельта"}

    def opening(self, task: dict, history: list[dict] | None = None) -> str:
        h = history or []
        first = (task.get("steps") or [{}])[0]
        lead = praise.line("start", [m["text"] for m in h])
        return f"{lead}\n\n{task['prompt']}\n\n{first.get('start', 'С чего начнём?')}"

    # ---------- основной ответ ----------
    def _base(self, task: dict, idx: int, level: int, history: list[dict], res: dict,
              choice: bool) -> str:
        steps = task.get("steps") or []
        cur = steps[idx] if idx < len(steps) else {}
        nxt = steps[idx + 1] if idx + 1 < len(steps) else None
        kind = res.get("kind", "none")
        rec = res.get("recognized", "")
        hist_txt = [m["text"] for m in history if m.get("role") == "tutor"]

        if kind == "step":
            lead = praise.line("comeback" if res.get("after_fails") else "step", hist_txt)
            tail = nxt.get("start") if nxt else (
                "Все шаги собраны. Расскажи своими словами, каким методом ты шёл — и сдадим объект.")
            return f"{lead} Шаг «{cur.get('t', '')}» твой. {tail}"
        if kind == "later":
            return (f"{praise.line('step', hist_txt)} Ты уже закрыл «{rec}» — засчитал. "
                    f"Остался шаг «{cur.get('t', '')}». {cur.get('start', 'Что здесь нужно?')}")
        if kind == "restatement":
            tail = nxt.get("start") if nxt else "Какое правило здесь работает?"
            return f"{praise.line('effort', hist_txt)} Условие ты разобрал верно. {tail}"
        if kind == "final":
            return (f"{praise.line('step', hist_txt)} Ответ верный — принимаю в любой форме. "
                    f"Осталось объяснить метод своими словами, и объект достроим.")
        if kind in ("help", "question", "frustration"):
            lead = praise.line("soothe" if kind == "frustration" else "effort", hist_txt)
            theory = self.theory(task)
            hint = self.hint(task, idx, max(1, level), history, choice)
            head = f"{lead} {theory}" if theory else lead
            return f"{head}\n\n{hint}"
        lead = praise.line("wrong", hist_txt)
        hint = self.hint(task, idx, max(1, level), history, choice)
        if rec:
            return f"{lead} Про «{rec}» мысль верная, но шаг «{cur.get('t', '')}» про другое. {hint}"
        return f"{lead} {hint}"

    def reply(self, task: dict, idx: int, level: int, history: list[dict], student_msg: str,
              res: dict, next_label: str | None = None, intent: str = "answer",
              choice: bool = False) -> dict:
        res = dict(res)
        if intent in ("help", "question", "frustration") and res.get("kind") == "none":
            res["kind"] = "frustration" if intent == "frustration" else "help"
        base = self._base(task, idx, level, history, res, choice)
        reply, source = base, "Дельта"
        if not self.client.mock:
            steps = task.get("steps") or [{}]
            payload = (
                f"Контекст учебника:\n{self._context(task)}\n\nУсловие: {task['prompt']}\n"
                f"Текущий шаг: {steps[min(idx, len(steps) - 1)].get('t', '—')}\n"
                f"Распознано в ответе: {res.get('recognized') or 'ничего конкретного'}\n"
                f"Вердикт модуля: {res.get('kind')}\nСледующий шаг: {next_label or 'сдача объекта'}\n"
                f"Уровень подсказки: {HINT_LEVELS.get(level, HINT_LEVELS[1])}\n"
                f"Формат ответа ученика: {'варианты 1 из 4' if choice else 'свободный текст'}\n"
                f"Последние реплики:\n" +
                "\n".join(f"{m['role']}: {m['text']}" for m in history[-6:]) +
                f"\nНовое сообщение: {student_msg}\n\nЧерновик: {base}"
            )
            try:
                raw = self.client.chat([{"role": "system", "content": TUTOR_SYSTEM},
                                        {"role": "user", "content": payload}],
                                       temperature=0.75, max_tokens=400)
                data = _json(raw)
                if data and data.get("reply"):
                    cand = str(data["reply"]).strip()
                    if cand and not _too_similar(cand, history):
                        reply, source = cand, self.client.model
            except GigaChatError:
                pass
        if _too_similar(reply, history):
            reply = base if not _too_similar(base, history) else (
                praise.line("effort", [m["text"] for m in history]) + " " +
                self.hint(task, idx, min(4, level + 1), history, choice))
        blocked = _leaks(reply, target_tokens(task, idx))
        if blocked:
            reply = self.hint(task, idx, min(level, 3), history, choice)
            blocked = _leaks(reply, target_tokens(task, idx))
            if blocked:
                reply = base
        return {"reply": reply[:800], "source": source, "leak_blocked": blocked}

    # ---------- приёмка объяснения ----------
    def grade_handover(self, task: dict, explanation: str, attempts: int = 0) -> dict:
        return score_explanation(task, explanation, attempts)