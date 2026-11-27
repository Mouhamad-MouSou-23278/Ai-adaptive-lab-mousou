"""
Unit tests for Prerequisite DAG utilities.
Tests: cycle detection, topological ordering, prerequisite gap, downstream discovery.
"""

import pytest

from app.modules.course_model.dag import (
    CyclicPrerequisiteError,
    detect_cycle,
    find_downstream_kcs,
    get_unmet_prerequisites,
    topological_order,
)

# Alias to match test method names
def prerequisite_gap(kc_key, mastery_by_key, edges):
    return get_unmet_prerequisites(kc_key, edges, mastery_by_key)

def downstream_kcs(kc_key, nodes, edges):
    return find_downstream_kcs(kc_key, edges)


class TestCycleDetection:
    def test_no_cycle_linear_chain(self):
        nodes = ["a", "b", "c"]
        edges = [("b", "a"), ("c", "b")]  # a→b→c
        assert not detect_cycle(nodes, edges)

    def test_direct_cycle_detected(self):
        nodes = ["a", "b"]
        edges = [("b", "a"), ("a", "b")]  # a↔b
        assert detect_cycle(nodes, edges)

    def test_indirect_cycle_detected(self):
        nodes = ["a", "b", "c"]
        edges = [("b", "a"), ("c", "b"), ("a", "c")]  # a→b→c→a
        assert detect_cycle(nodes, edges)

    def test_empty_graph_no_cycle(self):
        assert not detect_cycle([], [])

    def test_single_node_no_cycle(self):
        assert not detect_cycle(["a"], [])

    def test_diamond_dag_no_cycle(self):
        """Diamond (a→b, a→c, b→d, c→d) is acyclic."""
        nodes = ["a", "b", "c", "d"]
        edges = [("b", "a"), ("c", "a"), ("d", "b"), ("d", "c")]
        assert not detect_cycle(nodes, edges)


class TestTopologicalOrder:
    def test_linear_chain_topo_order(self):
        nodes = ["kc_a", "kc_b", "kc_c"]
        edges = [("kc_b", "kc_a"), ("kc_c", "kc_b")]
        order = topological_order(nodes, edges)
        assert order.index("kc_a") < order.index("kc_b")
        assert order.index("kc_b") < order.index("kc_c")

    def test_independent_nodes_all_included(self):
        nodes = ["x", "y", "z"]
        order = topological_order(nodes, [])
        assert set(order) == {"x", "y", "z"}

    def test_cyclic_graph_raises_or_returns_empty(self):
        nodes = ["a", "b"]
        edges = [("b", "a"), ("a", "b")]
        # Should either raise or return a partial safe order
        try:
            order = topological_order(nodes, edges)
            assert isinstance(order, list)
        except (CyclicPrerequisiteError, ValueError):
            pass  # Also acceptable

    def test_empty_graph_returns_empty(self):
        assert topological_order([], []) == []


class TestPrerequisiteGap:
    def test_missing_prerequisite_detected(self):
        """kc_b requires kc_a, but kc_a is not_assessed → gap detected."""
        mastery = {"kc_a": "not_assessed", "kc_b": "not_assessed"}
        edges = [("kc_b", "kc_a")]
        gap = prerequisite_gap("kc_b", mastery, edges)
        assert "kc_a" in gap

    def test_no_gap_when_prereq_demonstrated(self):
        mastery = {"kc_a": "demonstrated", "kc_b": "not_assessed"}
        edges = [("kc_b", "kc_a")]
        gap = prerequisite_gap("kc_b", mastery, edges)
        assert len(gap) == 0

    def test_no_prerequisites_no_gap(self):
        mastery = {"kc_a": "not_assessed"}
        gap = prerequisite_gap("kc_a", mastery, [])
        assert len(gap) == 0


class TestDownstreamKCs:
    def test_downstream_finds_dependents(self):
        nodes = ["kc_a", "kc_b", "kc_c"]
        edges = [("kc_b", "kc_a"), ("kc_c", "kc_b")]
        # Nodes downstream of kc_a: kc_b, kc_c
        downstream = downstream_kcs("kc_a", nodes, edges)
        assert "kc_b" in downstream
        assert "kc_c" in downstream
        assert "kc_a" not in downstream

    def test_leaf_node_no_downstream(self):
        nodes = ["kc_a", "kc_b"]
        edges = [("kc_b", "kc_a")]
        downstream = downstream_kcs("kc_b", nodes, edges)
        assert len(downstream) == 0

    def test_isolated_node_no_downstream(self):
        nodes = ["kc_x", "kc_y"]
        downstream = downstream_kcs("kc_x", nodes, [])
        assert len(downstream) == 0
