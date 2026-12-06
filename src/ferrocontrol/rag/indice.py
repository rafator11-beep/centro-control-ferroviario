"""RAG sobre los protocolos de actuacion.

Recuperacion lexica BM25 implementada a mano: no necesita descargar modelos de embeddings ni
red, es determinista y se puede probar. Cada fragmento conserva su origen (documento y seccion)
para que las respuestas puedan citar la fuente. La interfaz (`search`) es la misma que usaria un
indice vectorial (Chroma, ver Tema 3), de modo que se puede sustituir sin tocar a los agentes.
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

STOPWORDS = set(
    "a al algo ante con como cual cuando de del e el en entre es esta este esto la las lo los "
    "me mi muy no o para pero por que se si sin sobre su sus te tu un una uno y ya hay son ser "
    "estan esta estoy cuales donde quien".split()
)


def tokenize(text: str) -> list[str]:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return [t for t in re.findall(r"[a-z0-9]+", text) if len(t) > 1 and t not in STOPWORDS]


@dataclass
class Chunk:
    doc: str
    title: str
    section: str
    text: str
    score: float = 0.0

    def cite(self) -> str:
        return f"{self.title} › {self.section} ({self.doc})"

    def to_dict(self) -> dict:
        return {"fuente": self.cite(), "texto": self.text, "relevancia": round(self.score, 3)}


def _split_markdown(path: Path, max_words: int = 140) -> list[Chunk]:
    lines = path.read_text(encoding="utf-8").splitlines()
    title = next((ln[2:].strip() for ln in lines if ln.startswith("# ")), path.stem)
    chunks: list[Chunk] = []
    section, buf = "Introducción", []

    def flush() -> None:
        paragraphs = [p.strip() for p in "\n".join(buf).split("\n\n") if p.strip()]
        current: list[str] = []
        words = 0
        for p in paragraphs:
            n = len(p.split())
            if current and words + n > max_words:
                chunks.append(Chunk(path.name, title, section, "\n\n".join(current)))
                current, words = current[-1:], len(current[-1].split())  # solape de un parrafo
            current.append(p)
            words += n
        if current:
            chunks.append(Chunk(path.name, title, section, "\n\n".join(current)))

    for ln in lines:
        if ln.startswith("# "):
            continue
        if ln.startswith("## "):
            flush()
            section, buf = ln[3:].strip(), []
        else:
            buf.append(ln)
    flush()
    return chunks


class ProtocolIndex:
    def __init__(self, chunks: list[Chunk], k1: float = 1.5, b: float = 0.75):
        self.chunks = chunks
        self.k1, self.b = k1, b
        self._tokens = [tokenize(f"{c.section} {c.text}") for c in chunks]
        self._tf = [Counter(t) for t in self._tokens]
        self._avg_len = (sum(len(t) for t in self._tokens) / len(self._tokens)) if chunks else 0.0
        df: Counter = Counter()
        for toks in self._tokens:
            df.update(set(toks))
        n = len(chunks)
        self._idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    @classmethod
    def from_directory(cls, directory: Path | str) -> ProtocolIndex:
        chunks: list[Chunk] = []
        for path in sorted(Path(directory).glob("*.md")):
            chunks.extend(_split_markdown(path))
        return cls(chunks)

    def search(self, query: str, k: int = 3, min_score: float = 1.0) -> list[Chunk]:
        q = tokenize(query)
        if not q or not self.chunks:
            return []
        scored: list[Chunk] = []
        for chunk, tf, toks in zip(self.chunks, self._tf, self._tokens):
            score = 0.0
            for term in set(q):
                f = tf.get(term, 0)
                if not f:
                    continue
                denom = f + self.k1 * (1 - self.b + self.b * len(toks) / (self._avg_len or 1))
                score += self._idf.get(term, 0.0) * f * (self.k1 + 1) / denom
            if score >= min_score:
                scored.append(Chunk(chunk.doc, chunk.title, chunk.section, chunk.text, score))
        return sorted(scored, key=lambda c: c.score, reverse=True)[:k]
