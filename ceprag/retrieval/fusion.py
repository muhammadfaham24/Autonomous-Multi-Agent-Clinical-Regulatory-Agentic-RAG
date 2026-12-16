"""Score fusion strategies: Reciprocal Rank Fusion and convex combination."""
from __future__ import annotations

from typing import Mapping


def rrf_fuse(rankings: Mapping[str, list[tuple[int, float]]], k: int = 60,
             weights: Mapping[str, float] | None = None) -> dict[int, float]:
    """Reciprocal Rank Fusion: score(d) = sum_r w_r / (k + rank_r(d))."""
    fused: dict[int, float] = {}
    for source, ranked in rankings.items():
        w = (weights or {}).get(source, 1.0)
        for rank, (idx, _score) in enumerate(ranked, start=1):
            fused[idx] = fused.get(idx, 0.0) + w / (k + rank)
    return fused


def _minmax(scores: Mapping[int, float]) -> dict[int, float]:
    if not scores:
        return {}
    vals = list(scores.values())
    lo, hi = min(vals), max(vals)
    if hi - lo < 1e-12:
        return {i: (1.0 if hi > 0 else 0.0) for i in scores}
    return {i: (v - lo) / (hi - lo) for i, v in scores.items()}


def convex_fuse(dense: Mapping[int, float], sparse: Mapping[int, float],
                alpha: float = 0.5) -> dict[int, float]:
    """alpha * norm(dense) + (1 - alpha) * norm(sparse)."""
    dn, sn = _minmax(dense), _minmax(sparse)
    keys = set(dn) | set(sn)
    return {i: alpha * dn.get(i, 0.0) + (1.0 - alpha) * sn.get(i, 0.0) for i in keys}
