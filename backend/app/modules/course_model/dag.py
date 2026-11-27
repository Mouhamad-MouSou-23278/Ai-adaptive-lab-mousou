"""
Pure domain algorithms for the Knowledge Component Prerequisite DAG.
Handles cycle detection, topological readiness ordering, prerequisite gap
lookup, and downstream impact discovery without infrastructure coupling.
"""

from __future__ import annotations

from collections import defaultdict, deque
from typing import Dict, Iterable, List, Set, Tuple


class CyclicPrerequisiteError(ValueError):
    """Raised when adding prerequisite edges creates a dependency cycle."""


def detect_cycle(nodes: Iterable[str], edges: Iterable[Tuple[str, str]]) -> bool:
    """
    edges represent `(kc_key, prerequisite_kc_key)` meaning `prerequisite_kc_key -> kc_key`.
    Returns True if a cycle exists.
    """
    node_set = set(nodes)
    adj: Dict[str, List[str]] = defaultdict(list)
    indegree: Dict[str, int] = {n: 0 for n in node_set}

    for kc, prereq in edges:
        if kc not in node_set or prereq not in node_set:
            continue
        if kc == prereq:
            return True
        adj[prereq].append(kc)
        indegree[kc] = indegree.get(kc, 0) + 1

    q = deque([n for n, deg in indegree.items() if deg == 0])
    visited = 0
    while q:
        cur = q.popleft()
        visited += 1
        for nxt in adj[cur]:
            indegree[nxt] -= 1
            if indegree[nxt] == 0:
                q.append(nxt)

    return visited != len(node_set)


def topological_order(nodes: Iterable[str], edges: Iterable[Tuple[str, str]]) -> List[str]:
    """Return prerequisite-first topological ordering of KC keys."""
    node_list = list(dict.fromkeys(nodes))
    node_set = set(node_list)
    adj: Dict[str, List[str]] = defaultdict(list)
    indegree: Dict[str, int] = {n: 0 for n in node_list}

    for kc, prereq in edges:
        if kc in node_set and prereq in node_set and kc != prereq:
            adj[prereq].append(kc)
            indegree[kc] += 1

    # Preserve input order deterministically via sorted/indexed queue
    rank = {n: idx for idx, n in enumerate(node_list)}
    ready = sorted([n for n in node_list if indegree[n] == 0], key=lambda x: rank[x])
    order: List[str] = []

    while ready:
        cur = ready.pop(0)
        order.append(cur)
        for nxt in adj[cur]:
            indegree[nxt] -= 1
            if indegree[nxt] == 0:
                ready.append(nxt)
                ready.sort(key=lambda x: rank[x])

    if len(order) != len(node_list):
        raise CyclicPrerequisiteError("Prerequisite graph contains a cycle.")
    return order


def get_unmet_prerequisites(
    kc_key: str,
    edges: Iterable[Tuple[str, str]],
    mastery_by_kc: Dict[str, str],
    mastered_statuses: Set[str] = frozenset({"demonstrated"}),
) -> List[str]:
    """Return immediate unmet prerequisites for `kc_key`."""
    prereqs = [pre for target, pre in edges if target == kc_key]
    return [p for p in prereqs if mastery_by_kc.get(p, "not_assessed") not in mastered_statuses]


def find_downstream_kcs(
    kc_key: str,
    edges: Iterable[Tuple[str, str]],
) -> List[str]:
    """BFS downstream KCs unlocked after `kc_key`."""
    adj: Dict[str, List[str]] = defaultdict(list)
    for target, pre in edges:
        adj[pre].append(target)

    visited: List[str] = []
    seen = {kc_key}
    q = deque([kc_key])
    while q:
        cur = q.popleft()
        for nxt in adj.get(cur, []):
            if nxt not in seen:
                seen.add(nxt)
                visited.append(nxt)
                q.append(nxt)
    return visited
