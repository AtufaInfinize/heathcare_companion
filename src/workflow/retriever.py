"""Wellbeing content retriever — keyword + tag matching over the JSON knowledge base.

Design choice: a lightweight in-memory retriever rather than a full vector store.
For a ~30-item dataset, TF-IDF / keyword overlap is fast and transparent.  Swap in
a FAISS or Chroma index for larger catalogues without changing the interface.
"""

from __future__ import annotations

import json
import logging
import math
import re
from collections import Counter
from pathlib import Path

from src.config import settings
from src.models import WellbeingContent

logger = logging.getLogger(__name__)

_STOPWORDS = frozenset(
    "a an the is are was were be been being have has had do does did will would "
    "shall should may might can could of in to for on with at by from as into "
    "through during before after above below between out off over under again "
    "further then once i me my we our you your he him his she her it its they "
    "them their this that these those am and but or nor not so very".split()
)


def _tokenise(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in _STOPWORDS]


class WellbeingRetriever:
    """Retrieves relevant wellbeing content items given themes / keywords."""

    def __init__(self, data_path: str | None = None) -> None:
        path = Path(data_path or settings.wellbeing_content_path)
        with open(path) as f:
            raw = json.load(f)

        self._items: list[WellbeingContent] = []
        self._item_tokens: list[Counter[str]] = []
        self._idf: dict[str, float] = {}
        self._safety = raw.get("safety_guidelines", {})

        for cat_name, cat_data in raw.get("categories", {}).items():
            for item in cat_data.get("items", []):
                wc = WellbeingContent(category=cat_name, **item)
                self._items.append(wc)
                tokens = _tokenise(
                    f"{wc.title} {wc.description} {' '.join(wc.tags)} {wc.category}"
                )
                self._item_tokens.append(Counter(tokens))

        # Pre-compute IDF
        n = len(self._items) or 1
        doc_freq: Counter[str] = Counter()
        for bag in self._item_tokens:
            doc_freq.update(bag.keys())
        self._idf = {t: math.log(n / (1 + df)) for t, df in doc_freq.items()}

        logger.info("Loaded %d wellbeing content items from %s", len(self._items), path)

    @property
    def safety_guidelines(self) -> dict:
        return self._safety

    def retrieve(
        self,
        themes: list[str],
        *,
        categories: list[str] | None = None,
        max_duration: int | None = None,
        top_k: int = 5,
    ) -> list[WellbeingContent]:
        """Return the top-k content items most relevant to *themes*.

        Optional filters:
        - categories: restrict to these category names
        - max_duration: exclude items longer than N minutes
        """
        query_tokens = Counter(_tokenise(" ".join(themes)))

        scored: list[tuple[float, WellbeingContent]] = []
        for idx, item in enumerate(self._items):
            if categories and item.category not in categories:
                continue
            if max_duration is not None and item.duration_minutes > max_duration:
                continue

            bag = self._item_tokens[idx]
            score = sum(
                query_tokens[t] * bag[t] * self._idf.get(t, 0.0)
                for t in query_tokens
                if t in bag
            )
            if score > 0:
                scored.append((score, item))

        scored.sort(key=lambda x: x[0], reverse=True)
        results = [item for _, item in scored[:top_k]]
        logger.debug(
            "Retrieved %d items for themes=%s (categories=%s, max_dur=%s)",
            len(results),
            themes,
            categories,
            max_duration,
        )
        return results
