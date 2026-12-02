"""Фирменный знак Сбера (ненавязчиво) и подвал продукта."""
from __future__ import annotations

GRAD = ("#21A038", "#A4E22F")


def sber_mark(size: int = 24, opacity: float = 0.8) -> str:
    gid = f"sbg{size}"
    return (f'<span class="sbermark" style="opacity:{opacity}" title="Экосистема Сбер">'
            f'<svg viewBox="0 0 40 40" width="{size}" height="{size}" aria-hidden="true">'
            f'<defs><linearGradient id="{gid}" x1="0" y1="0" x2="1" y2="1">'
            f'<stop offset="0" stop-color="{GRAD[0]}"/><stop offset="1" stop-color="{GRAD[1]}"/>'
            f'</linearGradient></defs>'
            f'<circle cx="20" cy="20" r="18.5" fill="url(#{gid})"/>'
            f'<path d="M11.5 20.6 l6.2 6.2 L28.6 13.6" stroke="#F7FFF4" stroke-width="4.2" '
            f'fill="none" stroke-linecap="round" stroke-linejoin="round"/></svg></span>')


FOOT = ("ПОЛИС · учебный прототип экосистемы Сбер · GigaChat + RAG · "
        "помогает учиться без готовых ответов")