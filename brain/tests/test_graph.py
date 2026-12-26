"""Tests for the task graph."""

from jarvis.tasks.graph import ready_parts, execution_order


def test_ready_parts_no_dependencies():
    """All parts with no dependencies are ready."""
    deps = {"a": [], "b": [], "c": []}
    ready = ready_parts(deps, completed=set(), running=set(), failed=set())
    assert set(ready) == {"a", "b", "c"}


def test_ready_parts_respects_dependencies():
    """A part is ready only when all deps are completed."""
    deps = {"a": [], "b": ["a"], "c": ["a", "b"]}
    ready = ready_parts(deps, completed=set(), running=set(), failed=set())
    assert ready == ["a"]

    ready = ready_parts(deps, completed={"a"}, running=set(), failed=set())
    assert ready == ["b"]

    ready = ready_parts(deps, completed={"a", "b"}, running=set(), failed=set())
    assert ready == ["c"]


def test_ready_parts_excludes_running():
    """Parts already running are not returned as ready."""
    deps = {"a": [], "b": []}
    ready = ready_parts(deps, completed=set(), running={"a"}, failed=set())
    assert ready == ["b"]


def test_ready_parts_blocks_on_failed_dependency():
    """A part whose dependency failed is not ready."""
    deps = {"a": [], "b": ["a"]}
    ready = ready_parts(deps, completed=set(), running=set(), failed={"a"})
    assert ready == []


def test_execution_order_waves():
    """execution_order returns waves of parallel parts."""
    deps = {"a": [], "b": [], "c": ["a"], "d": ["a", "b"], "e": ["c", "d"]}
    waves = execution_order(deps)
    assert len(waves) >= 1
    assert set(waves[0]) == {"a", "b"}


def test_execution_order_single_part():
    """A single part with no deps is one wave."""
    deps = {"a": []}
    waves = execution_order(deps)
    assert waves == [["a"]]
