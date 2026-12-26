"""Safe read, write, list, and delete helpers confined to workspace/<project>/."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import os
import threading


class SandboxError(Exception):
    """Raised when a path escapes the workspace sandbox."""


@dataclass(frozen=True)
class SandboxLimits:
    max_file_size_mb: int = 10
    max_file_count: int = 1000


class Sandbox:
    """Confines file operations to workspace/<project>/.

    Rejects absolute paths outside the workspace, `..`, symlink escapes,
    project names with path separators, oversize files, and too many files.
    """

    def __init__(self, workspace_root: str | Path, limits: SandboxLimits | None = None) -> None:
        self.workspace_root = Path(workspace_root).resolve()
        self.limits = limits or SandboxLimits()
        self._write_locks: dict[str, threading.Lock] = {}
        self._locks_guard = threading.Lock()

    def _resolve_project(self, project: str) -> Path:
        """Resolve workspace/<project>/ and reject invalid project names."""
        if "/" in project or "\\" in project or project in (".", "..", ""):
            raise SandboxError(f"Invalid project name: {project!r}")
        project_dir = (self.workspace_root / project).resolve()
        if not self._is_within_workspace(project_dir):
            raise SandboxError(f"Project path escapes workspace: {project!r}")
        return project_dir

    def _is_within_workspace(self, path: Path) -> bool:
        """Check that path is inside the workspace root."""
        try:
            path.relative_to(self.workspace_root)
            return True
        except ValueError:
            return False

    def _check_path(self, project_dir: Path, rel_path: str) -> Path:
        """Resolve a relative path within a project and reject escapes."""
        if "/" in rel_path or "\\" in rel_path:
            # Allow subdirectories but reject .. and absolute paths
            if ".." in rel_path.split("/") or ".." in rel_path.split("\\"):
                raise SandboxError(f"Path traversal in: {rel_path!r}")
        target = (project_dir / rel_path).resolve()
        if target != project_dir and project_dir not in target.parents:
            raise SandboxError(f"Path escapes workspace: {rel_path!r}")
        # Reject symlink escapes: if the resolved target's parent chain
        # passes through a symlink that points outside, realpath already
        # resolves it, so the relative_to check above catches it.
        return target

    def _count_files(self, project_dir: Path) -> int:
        if not project_dir.exists():
            return 0
        return sum(1 for _ in project_dir.rglob("*") if _.is_file())

    def ensure_project(self, project: str) -> Path:
        """Create workspace/<project>/ on demand and return its path."""
        project_dir = self._resolve_project(project)
        project_dir.mkdir(parents=True, exist_ok=True)
        return project_dir

    def exists(self, project: str, rel_path: str) -> bool:
        """True if the path is an existing file inside the project."""
        try:
            return self._check_path(self._resolve_project(project), rel_path).is_file()
        except (SandboxError, OSError, ValueError):
            return False

    def read(self, project: str, rel_path: str) -> bytes:
        """Read a file inside workspace/<project>/."""
        project_dir = self._resolve_project(project)
        target = self._check_path(project_dir, rel_path)
        if not target.is_file():
            raise FileNotFoundError(f"Not a file: {rel_path}")
        if target.stat().st_size > self.limits.max_file_size_mb * 1024 * 1024:
            raise SandboxError(f"File exceeds size cap: {rel_path}")
        return target.read_bytes()

    def write(self, project: str, rel_path: str, content: bytes) -> None:
        """Write a file inside workspace/<project>/ with per-file locking.

        Per-file lock: two workers cannot write the same file concurrently.
        """
        project_dir = self.ensure_project(project)
        target = self._check_path(project_dir, rel_path)
        if len(content) > self.limits.max_file_size_mb * 1024 * 1024:
            raise SandboxError(f"Content exceeds size cap: {rel_path}")
        if not target.exists() and self._count_files(project_dir) >= self.limits.max_file_count:
            raise SandboxError(f"File count cap reached for project: {project}")

        lock_key = str(target)
        with self._locks_guard:
            if lock_key not in self._write_locks:
                self._write_locks[lock_key] = threading.Lock()
        with self._write_locks[lock_key]:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)

    def list(self, project: str, rel_path: str = "") -> list[str]:
        """List entries inside workspace/<project>/[rel_path]."""
        project_dir = self._resolve_project(project)
        target = self._check_path(project_dir, rel_path) if rel_path else project_dir
        if not target.is_dir():
            raise NotADirectoryError(f"Not a directory: {rel_path or '.'}")
        return sorted(p.name for p in target.iterdir())

    def delete(self, project: str, rel_path: str) -> None:
        """Delete a file inside workspace/<project>/."""
        project_dir = self._resolve_project(project)
        target = self._check_path(project_dir, rel_path)
        if not target.is_file():
            raise FileNotFoundError(f"Not a file: {rel_path}")
        target.unlink()