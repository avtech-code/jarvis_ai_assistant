"""From dependencies, find which parts can run together."""

from __future__ import annotations

from typing import Dict, List, Set


def ready_parts(
    dependencies: Dict[str, List[str]],
    completed: Set[str],
    running: Set[str],
    failed: Set[str],
) -> List[str]:
    """Return part ids whose dependencies are all completed and not yet running/failed.

    A part is ready when:
    - All its dependencies are in `completed`
    - It is not already in `running`
    - It is not in `failed`
    - None of its dependencies are in `failed` (failed deps block dependents)
    """
    ready: List[str] = []
    for part_id, deps in dependencies.items():
        if part_id in completed or part_id in running or part_id in failed:
            continue
        if any(dep in failed for dep in deps):
            continue  # dependency failed, so this part is blocked
        if all(dep in completed for dep in deps):
            ready.append(part_id)
    return ready


def execution_order(dependencies: Dict[str, List[str]]) -> List[List[str]]:
    """Return parts grouped into waves of parallel execution.

    Each wave is a list of part ids that can run together.
    """
    waves: List[List[str]] = []
    completed: Set[str] = set()
    remaining = set(dependencies.keys())

    while remaining:
        wave = ready_parts(dependencies, completed, set(), set())
        wave = [p for p in wave if p in remaining]
        if not wave:
            # Remaining parts are blocked (circular or failed deps); break to avoid infinite loop
            break
        waves.append(wave)
        completed.update(wave)
        remaining.difference_update(wave)

    return waves
