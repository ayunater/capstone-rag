"""BM25 and query coverage: the lexical half of hybrid ranking.

Why a second ranker
-------------------
Cosine over nomic vectors is good at meaning and bad at words. The process-state
question repeated "process" twice, yet the fourth source was a page about a
button circuit — it shares "state" and "diagram" but the word "process" does not
appear on it. Embeddings average that away; BM25 cannot, because a term that is
absent contributes zero.

Cosine scores on this corpus are also compressed: the top twelve chunks of that
query span 0.031. BM25 spans tens, which is why the two are fused by rank rather
than by score (see `src.search`).

The gate
--------
If a question repeats a content word, a page without it is not a candidate. That
is the search-engine behaviour people expect (an implicit AND) and it is what
removes the circuit page, rather than merely lowering it. It only fires when a
term is repeated (query frequency >= 2), so an ordinary one-off question is
ranked exactly as before.

Everything here is page-level: the prompt is built from pages, and chunking never
crosses a page, so a page's term counts are the sum of its chunks'.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass, field

import numpy as np

# Kept deliberately short: a long list starts removing words that carry topic
# ("state", "process", "system", "value"), which is the opposite of the point.
STOPWORDS = frozenset(
    """
    a an the and or of to in on at by for with from into over under again
    is are was were be been being am do does did doing have has had having
    i you he she it we they me him her us them my your his its our their
    this that these those there here what which who whom whose when where why how
    all any each every some no not only very just also too both either neither
    if then than so as such own same other another more most much many few
    can could should would may might must will shall
    about above after before below between during through out up down
    """.split()
)

# The question's packaging, not its topic. "draw an ascii diagram" must not
# outvote "process"; without this list it does. Instruction words are removed
# before term counts, coverage and the gate, so they can never gate a query.
INSTRUCTION_WORDS = frozenset(
    """
    list explain explanation detail detailed details describe description
    draw drawing show tell write make give please provide refer required
    requirement info information answer question example examples better
    """.split()
)

_TOKEN = re.compile(r"[a-z0-9]+")


def stem(word: str) -> str:
    """A minimal plural stemmer, not Porter.

    "states" -> "state" and "processes" -> "process" are the cases that matter.
    Porter would collapse "processor" into "process" as well, which this corpus
    cannot afford: "processor" is a different entity in OSTEP and the RP2040
    datasheet.
    """
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 4 and word.endswith("sses"):
        return word[:-2]
    if len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us", "is")):
        return word[:-1]
    return word


def tokens(text: str) -> list[str]:
    """Lowercase alphanumeric runs, without stop and instruction words.

    ``[a-z0-9]+`` keeps identifiers that matter on these documents: ``gpio4``,
    ``i2c0``, ``0x40014000``.
    """
    return [
        stem(word)
        for word in _TOKEN.findall(text.lower())
        if word not in STOPWORDS and word not in INSTRUCTION_WORDS
    ]


def term_counts(text: str) -> dict[str, int]:
    return dict(Counter(tokens(text)))


@dataclass(frozen=True)
class LexicalIndex:
    """Per-page term counts, document frequencies, and page keys."""

    tf: list[dict[str, int]]
    df: dict[str, int]
    lengths: np.ndarray
    keys: list[tuple[str, int]]  # (doc_id, page), the order `tf` uses
    row_of: dict[tuple[str, int], int] = field(repr=False)

    @classmethod
    def build(
        cls,
        records: list[dict],
        keys: list[tuple[str, int]] | None = None,
    ) -> "LexicalIndex":
        """Aggregate chunk records into pages.

        ``keys`` lets the caller pin the page order to the one it already uses,
        so a returned page index is meaningful on both sides.
        """
        if keys is None:
            keys = sorted({(r["doc_id"], int(r["page"])) for r in records})

        counts: dict[tuple[str, int], Counter] = {key: Counter() for key in keys}
        for record in records:
            key = (record["doc_id"], int(record["page"]))
            if key in counts:
                counts[key].update(tokens(record["text"]))

        tf = [dict(counts[key]) for key in keys]
        df: Counter = Counter()
        for counts_for_page in tf:
            df.update(counts_for_page.keys())
        lengths = np.asarray([sum(counts_for_page.values()) for counts_for_page in tf],
                             dtype=np.float64)

        return cls(
            tf=tf,
            df=dict(df),
            lengths=lengths,
            keys=keys,
            row_of={key: position for position, key in enumerate(keys)},
        )

    @property
    def n(self) -> int:
        return len(self.tf)

    @property
    def avgdl(self) -> float:
        return float(self.lengths.mean()) if self.n else 0.0

    def scores(self, question: str, *, k1: float = 1.2, b: float = 0.75,
               qtf_cap: int = 3) -> np.ndarray:
        """BM25 for every page, indexed by ``keys`` order.

        Query-term frequency is included (capped), unlike textbook BM25: a word
        the user typed twice is the topic, and ignoring that was half the bug.
        """
        query = Counter(tokens(question))
        terms = [term for term in query if self.df.get(term, 0) >= 3]
        bm25 = np.zeros(self.n, dtype=np.float64)
        if not terms:
            return bm25

        avgdl = self.avgdl or 1.0
        idf = {
            term: math.log(1 + (self.n - self.df[term] + 0.5) / (self.df[term] + 0.5))
            for term in terms
        }
        for position, counts in enumerate(self.tf):
            length = self.lengths[position]
            total = 0.0
            for term in terms:
                frequency = counts.get(term, 0)
                if not frequency:
                    continue
                total += (
                    min(query[term], qtf_cap)
                    * idf[term]
                    * frequency
                    * (k1 + 1)
                    / (frequency + k1 * (1 - b + b * length / avgdl))
                )
            bm25[position] = total

        return bm25

    def focus(self, question: str, *, minimum_df: int = 3) -> tuple[str, ...]:
        """Terms the query repeats: a page without all of them is not a candidate.

        Only terms that actually occur in the corpus (``df >= minimum_df``) can
        gate, so a typo cannot empty the result set. An instruction word never
        reaches here, because tokenisation already removed it.
        """
        query = Counter(tokens(question))
        repeated = [count for term, count in query.items()
                    if count >= 2 and self.df.get(term, 0) >= minimum_df]
        if not repeated:
            return ()
        highest = max(repeated)
        return tuple(
            sorted(
                term
                for term, count in query.items()
                if count == highest and self.df.get(term, 0) >= minimum_df
            )
        )

    def contains(self, term: str) -> np.ndarray:
        """Boolean mask of pages on which ``term`` appears at least once."""
        return np.asarray([counts.get(term, 0) > 0 for counts in self.tf], dtype=bool)
