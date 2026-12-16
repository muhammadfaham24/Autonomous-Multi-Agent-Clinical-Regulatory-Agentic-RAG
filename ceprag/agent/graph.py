"""Minimal deterministic state-graph controller.

A graph is a mapping ``node_name -> callable(state) -> next_node_name``.  Conditional
edges are ordinary Python returns, which keeps the control flow explicit and testable
without a framework dependency.  A hard ``max_steps`` guard makes runaway loops
impossible even if a node misbehaves.
"""
from __future__ import annotations

from typing import Any, Callable

NodeFn = Callable[[Any], str]


class StateGraph:
    def __init__(self, max_steps: int = 24) -> None:
        self.nodes: dict[str, NodeFn] = {}
        self.max_steps = max_steps

    def add_node(self, name: str, fn: NodeFn) -> "StateGraph":
        if name in self.nodes:
            raise ValueError(f"duplicate node {name!r}")
        self.nodes[name] = fn
        return self

    def run(self, state: Any, entry: str) -> Any:
        current = entry
        path: list[str] = []
        steps = 0
        while current != "END":
            if steps >= self.max_steps:
                raise RuntimeError(f"state graph exceeded max_steps={self.max_steps}: {' -> '.join(path)}")
            if current not in self.nodes:
                raise KeyError(f"unknown node {current!r}")
            path.append(current)
            current = self.nodes[current](state)
            steps += 1
        state.node_path = path
        return state
