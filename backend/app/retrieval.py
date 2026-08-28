"""Retrieval over policy documents, call transcripts and prior case notes.

Three deliberate choices, each of which exists because of a failure mode we
see in production servicing agents:

1. **Section-aware chunking.** Policies are argued in sections. Splitting on
   a fixed token window cuts the authority limit away from the thing it
   limits, and the agent then cites half a rule.

2. **Authority ranking.** A policy outranks a case note, which outranks a
   call transcript. Transcripts are the largest and most fluent corpus in
   every servicing estate, which means naive similarity search will happily
   ground a policy answer in something an agent said on a call in 2024.

3. **Effective dating.** Superseded documents stay in the corpus for audit.
   An archived policy is retrievable but never citable. The seeded corpus
   contains a live v4 billing policy and an archived v3 that contradicts it
   on late-fee and credit limits, so this is demonstrable rather than
   asserted.

BM25 is implemented here rather than pulled in as a dependency so the demo
runs with no vector store, no API key and no network. In production this
layer is a hybrid: the vector index for recall, BM25 for exact policy
language, and the same authority/effective-date rerank on top.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

KNOWLEDGE_DIR = Path(__file__).parent / "knowledge"
TODAY = date(2026, 8, 25)

AUTHORITY_LABEL = {1: "governing policy", 2: "prior case note", 3: "call transcript"}
STOPWORDS = set(
    "a an the and or of to in for on is are was were be been it its this that "
    "with as at by from my i you we they me your our their do does did not no "
    "can will would should if then than there here what when how why".split()
)


@dataclass
class Chunk:
    chunk_id: str
    doc_id: str
    doc_title: str
    doc_type: str
    authority: int
    effective_date: str
    status: str
    heading: str
    text: str
    tokens: list[str] = field(default_factory=list)

    @property
    def citable(self) -> bool:
        return self.status != "archived"

    def brief(self, limit: int = 320) -> str:
        """Readable excerpt for the trace panel.

        Policy tables are the most quotable part of a policy and the ugliest
        raw. Markdown rule rows are dropped and cells are joined with a middot
        so an authority matrix still reads as one sentence in the rail.
        """
        # Drop the markdown heading line; the heading is carried separately.
        lines = self.text.split("\n")[1:]
        kept = []
        for line in lines:
            stripped = line.strip()
            if not stripped:
                continue
            if set(stripped) <= set("|-: "):      # markdown table rule row
                continue
            if stripped.startswith("|"):
                cells = [c.strip() for c in stripped.strip("|").split("|") if c.strip()]
                kept.append(" \u00b7 ".join(cells) + ".")
            else:
                kept.append(stripped)
        body = " ".join(" ".join(kept).split())
        return body if len(body) <= limit else body[: limit - 1] + "\u2026"


def _stem(token: str) -> str:
    """Crude suffix stripping. Enough to tie returned/returns/returning to a
    single term, which is most of what a policy corpus needs."""
    for suffix in ("ing", "ed", "es", "s"):
        if len(token) > 4 + len(suffix) - 2 and token.endswith(suffix):
            return token[: -len(suffix)]
    return token


def _tokenize(text: str) -> list[str]:
    return [_stem(t) for t in re.findall(r"[a-z0-9$%.]+", text.lower())
            if t not in STOPWORDS]


def _parse_front_matter(raw: str) -> tuple[dict[str, str], str]:
    if not raw.startswith("---"):
        return {}, raw
    _, fm, body = raw.split("---", 2)
    meta: dict[str, str] = {}
    for line in fm.strip().splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip()
    return meta, body


def load_corpus(directory: Path = KNOWLEDGE_DIR) -> list[Chunk]:
    chunks: list[Chunk] = []
    for path in sorted(directory.glob("*.md")):
        meta, body = _parse_front_matter(path.read_text())
        doc_id = meta.get("doc_id", path.stem)
        # Split on markdown headings so each chunk is a whole rule.
        parts = re.split(r"\n(?=#{1,3} )", body.strip())
        for idx, part in enumerate(parts):
            text = part.strip()
            if len(text) < 40:
                continue
            heading = text.splitlines()[0].lstrip("# ").strip()
            chunks.append(
                Chunk(
                    chunk_id=f"{doc_id}#{idx}",
                    doc_id=doc_id,
                    doc_title=meta.get("title", path.stem),
                    doc_type=meta.get("doc_type", "unknown"),
                    authority=int(meta.get("authority", 3)),
                    effective_date=meta.get("effective_date", "1970-01-01"),
                    status=meta.get("status", "active"),
                    heading=heading,
                    text=text,
                    tokens=_tokenize(text),
                )
            )
    return chunks


@dataclass
class Hit:
    chunk: Chunk
    lexical_score: float
    final_score: float
    excluded_reason: str | None = None

    def as_dict(self) -> dict:
        c = self.chunk
        return {
            "chunk_id": c.chunk_id,
            "doc_id": c.doc_id,
            "doc_title": c.doc_title,
            "doc_type": c.doc_type,
            "authority": c.authority,
            "authority_label": AUTHORITY_LABEL.get(c.authority, "unrated"),
            "effective_date": c.effective_date,
            "status": c.status,
            "heading": c.heading,
            "excerpt": c.brief(),
            "lexical_score": round(self.lexical_score, 3),
            "score": round(self.final_score, 3),
            "citable": c.citable,
            "excluded_reason": self.excluded_reason,
        }


class KnowledgeIndex:
    """Okapi BM25 with an authority/recency rerank and an effective-date gate."""

    K1 = 1.5
    B = 0.75

    def __init__(self, chunks: list[Chunk] | None = None) -> None:
        self.chunks = chunks if chunks is not None else load_corpus()
        self.N = len(self.chunks)
        self.avgdl = sum(len(c.tokens) for c in self.chunks) / max(self.N, 1)
        df: Counter[str] = Counter()
        for c in self.chunks:
            df.update(set(c.tokens))
        self.idf = {
            term: math.log(1 + (self.N - n + 0.5) / (n + 0.5)) for term, n in df.items()
        }

    def _bm25(self, query_tokens: list[str], chunk: Chunk) -> float:
        tf = Counter(chunk.tokens)
        dl = len(chunk.tokens) or 1
        score = 0.0
        for term in query_tokens:
            if term not in tf:
                continue
            f = tf[term]
            denom = f + self.K1 * (1 - self.B + self.B * dl / self.avgdl)
            score += self.idf.get(term, 0.0) * f * (self.K1 + 1) / denom
        return score

    def search(
        self,
        query: str,
        top_k: int = 4,
        doc_types: list[str] | None = None,
        include_archived: bool = False,
    ) -> list[Hit]:
        tokens = _tokenize(query)
        hits: list[Hit] = []
        for chunk in self.chunks:
            if doc_types and chunk.doc_type not in doc_types:
                continue
            lex = self._bm25(tokens, chunk)
            if lex <= 0:
                continue
            # Authority multiplier: policy 1.0, case note 0.80, transcript 0.62.
            authority_weight = {1: 1.0, 2: 0.80, 3: 0.62}.get(chunk.authority, 0.5)
            # Recency: gentle decay, half a percent per month of age.
            age_days = (TODAY - date.fromisoformat(chunk.effective_date)).days
            recency_weight = max(0.75, 1.0 - (age_days / 365) * 0.06)
            # Heading match bonus. In a policy corpus the section title is the
            # single best signal of what a section is actually about, and pure
            # body-term frequency routinely lands one section off.
            heading_tokens = set(_tokenize(chunk.heading))
            overlap = (len(heading_tokens & set(tokens)) / len(heading_tokens)
                       if heading_tokens else 0.0)
            final = lex * authority_weight * recency_weight * (1 + 1.0 * overlap)
            reason = None
            if chunk.status == "archived":
                reason = (f"archived: effective {chunk.effective_date}, no longer in force; "
                          "retained for audit, never citable")
                final *= 0.05
            hits.append(Hit(chunk, lex, final, reason))

        hits.sort(key=lambda h: h.final_score, reverse=True)
        citable = [h for h in hits if h.chunk.citable][:top_k]
        if not include_archived:
            return citable
        # Keep the best superseded match visible in the trace. Showing what was
        # found and rejected is more convincing than showing only what was used.
        archived = [h for h in hits if not h.chunk.citable][:1]
        return citable + archived


_INDEX: KnowledgeIndex | None = None


def index() -> KnowledgeIndex:
    global _INDEX
    if _INDEX is None:
        _INDEX = KnowledgeIndex()
    return _INDEX


if __name__ == "__main__":
    ix = index()
    print(f"{len(ix.chunks)} chunks indexed")
    for h in ix.search("late fee waiver limit", include_archived=True):
        print(f"{h.final_score:6.2f}  {h.chunk.doc_id:<16} {h.chunk.heading}")
