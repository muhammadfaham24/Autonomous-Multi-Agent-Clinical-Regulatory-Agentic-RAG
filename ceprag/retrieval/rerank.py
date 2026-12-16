"""Cross-encoder reranker (query-passage pair scoring).

Default model: ``cross-encoder/ms-marco-MiniLM-L-6-v2``.  Differs from the bi-encoder in
that query and passage are concatenated and attend to each other, giving much sharper
top-k precision for numeric / tabular passages.
"""
from __future__ import annotations

import os
from typing import Sequence


class CrossEncoderReranker:
    def __init__(self, model_name: str, device: str = "cpu", max_length: int = 512) -> None:
        self.model_name = model_name
        self.device = device
        self.max_length = max_length
        self._model = None

    @property
    def model(self):
        if self._model is None:
            os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
            os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
            import torch
            torch.set_num_threads(min(8, os.cpu_count() or 4))
            from sentence_transformers import CrossEncoder
            self._model = CrossEncoder(self.model_name, device=self.device, max_length=self.max_length)
        return self._model

    def score(self, query: str, passages: Sequence[str]) -> list[float]:
        if not passages:
            return []
        pairs = [(query, p) for p in passages]
        out = self.model.predict(pairs, show_progress_bar=False, convert_to_numpy=True)
        return [float(x) for x in out]
