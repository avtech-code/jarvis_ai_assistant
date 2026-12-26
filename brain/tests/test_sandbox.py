"""Tests for the workspace sandbox, including real path-traversal attacks."""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

from jarvis.safety.sandbox import Sandbox, SandboxError, SandboxLimits


@pytest.fixture
def sandbox():
    with tempfile.TemporaryDirectory() as tmp:
        yield Sandbox(tmp)


def test_write_and_read_within_workspace(sandbox):
    """Normal write and read inside a project works."""
    sandbox.write("proj1", "hello.txt", b"hello world")
    assert sandbox.read("proj1", "hello.txt") == b"hello world"


def test_create_project_on_demand(sandbox):
    """ensure_project creates the project directory."""
    project_dir = sandbox.ensure_project("newproj")
    assert project_dir.is_dir()
    assert project_dir.name == "newproj"


def test_list_files(sandbox):
    """list() returns files inside a project."""
    sandbox.write("proj2", "a.txt", b"a")
    sandbox.write("proj2", "b.txt", b"b")
    names = sandbox.list("proj2")
    assert "a.txt" in names
    assert "b.txt" in names


def test_delete_file(sandbox):
    """delete() removes a file inside a project."""
    sandbox.write("proj3", "temp.txt", b"temp")
    assert sandbox.read("proj3", "temp.txt") == b"temp"
    sandbox.delete("proj3", "temp.txt")
    with pytest.raises(FileNotFoundError):
        sandbox.read("proj3", "temp.txt")


# ---- Attack tests ----


def test_attack_dotdot_etc_passwd(sandbox):
    """../../etc/passwd must be rejected."""
    with pytest.raises(SandboxError):
        sandbox.write("proj", "../../etc/passwd", b"evil")


def test_attack_absolute_path(sandbox):
    """An absolute path outside the workspace must be rejected."""
    with pytest.raises(SandboxError):
        sandbox.write("proj", "/etc/passwd", b"evil")


def test_attack_symlink_inside_workspace_points_outside(sandbox):
    """A symlink inside the workspace pointing outside must be rejected."""
    with tempfile.TemporaryDirectory() as tmp:
        sb = Sandbox(tmp)
        sb.write("proj", "real.txt", b"real content")
        # Create a symlink inside the project pointing outside
        link_path = Path(sb.workspace_root) / "proj" / "escape.txt"
        outside = Path("/etc/passwd")
        link_path.symlink_to(outside)
        with pytest.raises(SandboxError):
            sb.read("proj", "escape.txt")


def test_attack_symlink_swapped_after_creation(sandbox):
    """A symlink swapped after directory creation must be rejected on read."""
    with tempfile.TemporaryDirectory() as tmp:
        sb = Sandbox(tmp)
        sb.write("proj", "safe.txt", b"safe")
        # After ensuring the project, swap in a symlink to outside
        project_dir = sb.workspace_root / "proj"
        target = project_dir / "safe.txt"
        target.unlink()
        target.symlink_to("/etc/passwd")
        with pytest.raises(SandboxError):
            sb.read("proj", "safe.txt")


def test_attack_null_byte(sandbox):
    """A null byte in the path must be rejected."""
    with pytest.raises((SandboxError, ValueError)):
        sandbox.write("proj", "hello\x00.txt", b"evil")


def test_attack_very_long_path(sandbox):
    """A very long path must be rejected."""
    long_name = "a" * 5000 + ".txt"
    with pytest.raises((SandboxError, OSError)):
        sandbox.write("proj", long_name, b"evil")


def test_attack_project_name_with_separator(sandbox):
    """Project names with path separators must be rejected."""
    with pytest.raises(SandboxError):
        sandbox.write("../outside", "x.txt", b"evil")


def test_attack_file_size_cap(sandbox):
    """Files over the size cap must be rejected."""
    with tempfile.TemporaryDirectory() as tmp:
        sb = Sandbox(tmp, limits=SandboxLimits(max_file_size_mb=0))  # 0 MB cap
        with pytest.raises(SandboxError):
            sb.write("proj", "big.txt", b"x")


def test_attack_file_count_cap(sandbox):
    """Too many files must be rejected."""
    with tempfile.TemporaryDirectory() as tmp:
        sb = Sandbox(tmp, limits=SandboxLimits(max_file_count=2))
        sb.write("proj", "a.txt", b"a")
        sb.write("proj", "b.txt", b"b")
        with pytest.raises(SandboxError):
            sb.write("proj", "c.txt", b"c")


def test_read_nonexistent_file_raises(sandbox):
    """Reading a nonexistent file raises FileNotFoundError."""
    with pytest.raises(FileNotFoundError):
        sandbox.read("proj", "nope.txt")
