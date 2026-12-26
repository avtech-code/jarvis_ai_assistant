"""Verify results with real checks first, model as fallback."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import json


@dataclass
class VerificationResult:
    ok: bool
    message: str
    details: dict | None = None


class Verifier:
    """Checks tool results using real verification before asking the model."""

    def verify_file_exists(self, path: str | Path) -> VerificationResult:
        p = Path(path)
        if p.exists():
            return VerificationResult(
                ok=True, message=f"File exists: {p}", details={"path": str(p)}
            )
        return VerificationResult(
            ok=False, message=f"File does not exist: {p}", details={"path": str(p)}
        )

    def verify_file_not_empty(self, path: str | Path) -> VerificationResult:
        p = Path(path)
        if not p.exists():
            return VerificationResult(
                ok=False, message=f"File does not exist: {p}", details={"path": str(p)}
            )
        size = p.stat().st_size
        if size > 0:
            return VerificationResult(
                ok=True,
                message=f"File is not empty: {p} ({size} bytes)",
                details={"path": str(p), "size": size},
            )
        return VerificationResult(
            ok=False,
            message=f"File is empty: {p}",
            details={"path": str(p), "size": 0},
        )

    def verify_json_parses(self, text: str) -> VerificationResult:
        try:
            parsed = json.loads(text)
            return VerificationResult(
                ok=True, message="Valid JSON", details={"parsed": parsed}
            )
        except json.JSONDecodeError as exc:
            return VerificationResult(
                ok=False, message=f"Invalid JSON: {exc}", details=None
            )

    def verify_python_parses(self, text: str) -> VerificationResult:
        try:
            compile(text, "<string>", "exec")
            return VerificationResult(ok=True, message="Valid Python")
        except SyntaxError as exc:
            return VerificationResult(
                ok=False, message=f"Python syntax error: {exc}", details=None
            )

    def verify_output_files(self, output_files: list[str]) -> VerificationResult:
        """Verify that all expected output files exist and are not empty."""
        missing = []
        empty = []
        for f in output_files:
            p = Path(f)
            if not p.exists():
                missing.append(f)
            elif p.stat().st_size == 0:
                empty.append(f)
        if missing:
            return VerificationResult(
                ok=False,
                message=f"Missing output files: {', '.join(missing)}",
                details={"missing": missing, "empty": empty},
            )
        if empty:
            return VerificationResult(
                ok=False,
                message=f"Empty output files: {', '.join(empty)}",
                details={"missing": missing, "empty": empty},
            )
        return VerificationResult(
            ok=True,
            message=f"All {len(output_files)} output files exist and are non-empty",
            details={"files": output_files},
        )

    def verify(self, result_text: str, expected_type: str = "text") -> VerificationResult:
        """Run the appropriate real check based on expected type."""
        if expected_type == "json":
            return self.verify_json_parses(result_text)
        if expected_type == "python":
            return self.verify_python_parses(result_text)
        # Default: non-empty text is acceptable
        if result_text and result_text.strip():
            return VerificationResult(
                ok=True, message="Non-empty text result", details={"length": len(result_text)}
            )
        return VerificationResult(ok=False, message="Empty result", details=None)
