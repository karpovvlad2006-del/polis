"""Учебники: приём файлов учителя. PDF читаем тремя бэкендами, скан определяем честно."""
from __future__ import annotations

import json
import re
from pathlib import Path

TB_DIR = Path("data/textbooks")
RAW_DIR = TB_DIR / "raw"
MIN_CHARS = 200


def ensure_dirs() -> None:
    TB_DIR.mkdir(parents=True, exist_ok=True)
    RAW_DIR.mkdir(parents=True, exist_ok=True)


def ensure_settings(state: dict) -> None:
    s = state.setdefault("settings", {})
    s.setdefault("school_book", None)
    s.setdefault("follow_book", True)
    s.setdefault("sound", True)
    s.setdefault("screen_limit", 20)
    s.setdefault("expeditions", True)


def _slug(name: str) -> str:
    return re.sub(r"[^0-9A-Za-zА-Яа-яЁё_-]+", "_", Path(name).stem)[:40].strip("_") or "upload"


def decorate(tb: dict) -> dict:
    tb.setdefault("id", _slug(tb.get("title", "book")))
    seq = 0
    for ci, ch in enumerate(tb.get("chapters", []), 1):
        ch.setdefault("order", ci)
        for ti, sk in enumerate(ch.get("skills", []), 1):
            seq += 1
            sk.setdefault("topic_idx", ti)
            sk["sequence"] = seq
            sk.setdefault("skill_id", "custom")
            sk.setdefault("theory", [])
            sk.setdefault("method", [])
            sk.setdefault("tasks", [])
    return tb


def list_textbooks() -> list[dict]:
    ensure_dirs()
    items = []
    for p in sorted(TB_DIR.glob("*.json")):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        tasks = sum(len(s.get("tasks", [])) for c in d.get("chapters", []) for s in c.get("skills", []))
        items.append({"id": d.get("id", p.stem), "title": d.get("title", p.stem),
                      "subject": d.get("subject", "—"), "path": str(p),
                      "origin": d.get("origin", "корпус"), "parsed": bool(d.get("parsed")),
                      "chapters": len(d.get("chapters", [])), "tasks": tasks})
    return items


def load_textbook(path: str | Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def get(book_id: str) -> dict | None:
    p = TB_DIR / f"{book_id}.json"
    return load_textbook(p) if p.exists() else None


def chunk_text(text: str, size: int = 700, overlap: int = 100) -> list[str]:
    text = re.sub(r"[ \t]+", " ", text).strip()
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks, buf = [], ""
    for p in paras:
        if len(buf) + len(p) + 1 <= size:
            buf = f"{buf}\n{p}".strip()
            continue
        if buf:
            chunks.append(buf)
        if len(p) <= size:
            buf = p
        else:
            start = 0
            while start < len(p):
                chunks.append(p[start:start + size])
                start += size - overlap
            buf = ""
    if buf:
        chunks.append(buf)
    return chunks


# ---------- извлечение текста из PDF ----------
def _pdf_pymupdf(data: bytes):
    import fitz
    doc = fitz.open(stream=data, filetype="pdf")
    out = []
    for pg in doc:
        try:
            out.append(pg.get_text("text"))
        except Exception:
            out.append("")
    return "\n\n".join(out), len(doc)


def _pdf_pdfminer(data: bytes):
    import io
    from pdfminer.high_level import extract_text
    return extract_text(io.BytesIO(data)), None


def _pdf_pypdf(data: bytes):
    import io
    from pypdf import PdfReader
    r = PdfReader(io.BytesIO(data))
    if r.is_encrypted:
        try:
            r.decrypt("")
        except Exception:
            pass
    out = []
    for pg in r.pages:
        try:
            out.append(pg.extract_text() or "")
        except Exception:
            out.append("")
    text = "\n\n".join(out)
    if len(text.strip()) < MIN_CHARS:
        out = []
        for pg in r.pages[:80]:
            try:
                out.append(pg.extract_text(extraction_mode="layout") or "")
            except Exception:
                out.append("")
        text = "\n\n".join(out)
    return text, len(r.pages)


def pdf_probe(data: bytes) -> tuple[str, int | None, str]:
    last_pages = None
    for name, fn in (("PyMuPDF", _pdf_pymupdf), ("pdfminer", _pdf_pdfminer), ("pypdf", _pdf_pypdf)):
        try:
            text, pages = fn(data)
            last_pages = pages or last_pages
            if len((text or "").strip()) >= MIN_CHARS:
                return text, last_pages, name
        except Exception:
            continue
    return "", last_pages, ""


def extract_text(name: str, data: bytes) -> str:
    if Path(name).suffix.lower() == ".pdf":
        text, _, _ = pdf_probe(data)
        return text
    return data.decode("utf-8", errors="ignore")


def save_upload(name: str, data: bytes) -> dict:
    ensure_dirs()
    suffix = Path(name).suffix.lower()
    if suffix == ".json":
        tb = decorate(json.loads(data.decode("utf-8")))
        tb.setdefault("origin", "загружен учителем")
        (TB_DIR / f"{tb['id']}.json").write_text(json.dumps(tb, ensure_ascii=False, indent=2), encoding="utf-8")
        return {"id": tb["id"], "title": tb["title"], "raw": "", "parsed": True}

    raw = extract_text(name, data)
    if not raw.strip():
        if suffix == ".pdf":
            raise ValueError("В PDF не нашлось текстового слоя: скорее всего это скан страниц. "
                             "Варианты: загрузить .txt того же учебника, взять PDF с текстовым слоем "
                             "или прогнать файл через OCR и загрузить результат.")
        raise ValueError("Не удалось извлечь текст из файла.")
    slug = _slug(name)
    (RAW_DIR / f"{slug}.txt").write_text(raw, encoding="utf-8")
    tb = decorate({"id": slug, "title": Path(name).stem, "subject": "Школьный", "grade": 8,
                   "origin": "загружен учителем", "parsed": False,
                   "source_note": "Сырой материал. Запусти «Разобрать учебник» в кабинете учителя.",
                   "chapters": [{"title": "Материал учебника (до разбора)",
                                 "skills": [{"skill_id": "custom", "title": Path(name).stem,
                                             "theory": chunk_text(raw)[:120]}]}]})
    (TB_DIR / f"{slug}.json").write_text(json.dumps(tb, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"id": slug, "title": tb["title"], "raw": raw, "parsed": False}


def save_parsed(tb: dict) -> dict:
    ensure_dirs()
    tb = decorate(tb)
    tb["parsed"] = True
    tb["origin"] = "школьный учебник (разобран ИИ)"
    tb.setdefault("source_note", "Разобрано агентом из файла учителя; условия задач — из учебника.")
    path = TB_DIR / f"{tb['id']}.json"
    path.write_text(json.dumps(tb, ensure_ascii=False, indent=2), encoding="utf-8")
    raw = RAW_DIR / f"{tb['id']}.txt"
    if raw.exists():
        raw.unlink()
    return {"id": tb["id"], "title": tb["title"], "path": str(path)}


def raw_text(book_id: str) -> str:
    p = RAW_DIR / f"{book_id}.txt"
    return p.read_text(encoding="utf-8") if p.exists() else ""


def delete_textbook(book_id: str) -> None:
    for p in (TB_DIR / f"{book_id}.json", RAW_DIR / f"{book_id}.txt"):
        if p.exists():
            p.unlink()