"""Dense semantic index backed by a sentence-transformers bi-encoder.

Default model: ``sentence-transformers/all-MiniLM-L6-v2`` (384-d, CPU friendly,
open weights).  Embeddings are L2-normalised so cosine similarity is a dot product.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Sequence

import numpy as np

from ..text import normalize


class DenseIndex:
    def __init__(self, model_name: str, device: str = "cpu") -> None:
        self.model_name = model_name
        self.device = device
        self._model = None
        self.embeddings: np.ndarray | None = None

    @property
    def model(self):
        if self._model is None:
            # keep HF hub noise low; models are cached locally after the first download
            os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
            os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
            import torch
            torch.set_num_threads(min(8, os.cpu_count() or 4))
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer(self.model_name, device=self.device)
        return self._model

    def encode(self, texts: Sequence[str], batch_size: int = 64) -> np.ndarray:
        arr = self.model.encode([normalize(t) for t in texts], batch_size=batch_size,
                                normalize_embeddings=True, show_progress_bar=False,
                                convert_to_numpy=True)
        return np.asarray(arr, dtype=np.float32)

    def fit(self, texts: Sequence[str], cache_path: str | Path | None = None,
            force: bool = False) -> np.ndarray:
        if cache_path and Path(cache_path).exists() and not force:
            emb = np.load(cache_path)
            if emb.shape[0] == len(texts):
                self.embeddings = emb.astype(np.float32)
                return self.embeddings
        self.embeddings = self.encode(texts)
        if cache_path:
            Path(cache_path).parent.mkdir(parents=True, exist_ok=True)
            np.save(cache_path, self.embeddings)
        return self.embeddings

    def embed_query(self, query: str) -> np.ndarray:
        return self.encode([query])[0]

    def scores(self, query: str) -> np.ndarray:
        assert self.embeddings is not None, "DenseIndex must be fitted first"
        q = self.embed_query(query)
        return self.embeddings @ q

    def similarity(self, a: str, b: str) -> float:
        ea, eb = self.encode([a, b])
        return float(ea @ eb)
