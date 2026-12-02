"""Синтез коротких звуковых событий (stdlib, без внешних ассетов)."""
from __future__ import annotations

import io
import math
import struct
import wave
from functools import lru_cache

SR = 22050


def _tone(freqs: list[float], dur: float, decay: float = 8.0, gain: float = 0.24) -> bytes:
    n = int(SR * dur)
    frames = bytearray()
    for i in range(n):
        t = i / SR
        env = math.exp(-decay * t) * min(1.0, t * 120)
        s = sum(math.sin(2 * math.pi * f * t) for f in freqs) / len(freqs)
        v = int(max(-1.0, min(1.0, s * env * gain)) * 32767)
        frames += struct.pack("<h", v)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(bytes(frames))
    return buf.getvalue()


@lru_cache(maxsize=16)
def wav(kind: str) -> bytes:
    table = {
        "start": ([440.0, 554.37], 0.20, 10.0, 0.20),
        "step": ([659.25, 987.77], 0.24, 9.0, 0.22),
        "hint": ([392.0], 0.13, 14.0, 0.16),
        "miss": ([196.0, 233.08], 0.20, 12.0, 0.15),
        "blocked": ([146.83, 174.61], 0.24, 10.0, 0.15),
        "handover": ([587.33, 880.0], 0.32, 6.0, 0.20),
        "complete": ([523.25, 659.25, 783.99, 1046.5], 0.75, 3.2, 0.20),
    }
    return _tone(*table.get(kind, table["step"]))