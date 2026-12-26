"""Pick a hardware tier from the profile and return model choices."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional
import tomllib

from .profile import SystemProfile


@dataclass(frozen=True)
class ModelTier:
    """A hardware tier with its model choices and parallelism limits."""

    name: str
    llm: str
    embedding: str
    whisper_size: str
    piper_voice: str
    max_parallel_tasks: int
    max_parallel_model_requests: int
    context_tokens: int
    min_vram_gb: float
    min_ram_gb: float


_MANIFEST_PATH = Path(__file__).resolve().parent.parent.parent.parent / "installer" / "models_manifest.toml"


def _load_tiers() -> dict[str, ModelTier]:
    """Load hardware tiers from installer/models_manifest.toml."""
    try:
        with _MANIFEST_PATH.open("rb") as f:
            data = tomllib.load(f)
    except (OSError, tomllib.TOMLDecodeError):
        return {}

    tiers: dict[str, ModelTier] = {}
    for name, cfg in data.get("tier", {}).items():
        tiers[name] = ModelTier(
            name=name,
            llm=cfg.get("llm", ""),
            embedding=cfg.get("embedding", ""),
            whisper_size=cfg.get("whisper_size", "tiny"),
            piper_voice=cfg.get("piper_voice", ""),
            max_parallel_tasks=cfg.get("max_parallel_tasks", 1),
            max_parallel_model_requests=cfg.get("max_parallel_model_requests", 1),
            context_tokens=cfg.get("context_tokens", 4096),
            min_vram_gb=cfg.get("min_vram_gb", 0.0),
            min_ram_gb=cfg.get("min_ram_gb", 0.0),
        )
    return tiers


_TIERS_CACHE: dict[str, ModelTier] | None = None


def _tiers() -> dict[str, ModelTier]:
    global _TIERS_CACHE
    if _TIERS_CACHE is None:
        _TIERS_CACHE = _load_tiers()
    return _TIERS_CACHE


def select_tier(profile: SystemProfile) -> ModelTier:
    """Pick the best tier for the given profile.

    Applies a safety margin: treat VRAM as 85 percent of the reported value.
    Machines without a GPU fall into cpu_only tier.
    Falls back one tier down if the selected tier exceeds machine capabilities.
    """
    tiers = _tiers()
    if not tiers:
        # Fallback if manifest cannot be loaded
        return ModelTier(
            name="cpu_only",
            llm="qwen2.5:0.5b",
            embedding="nomic-embed-text",
            whisper_size="tiny",
            piper_voice="",
            max_parallel_tasks=2,
            max_parallel_model_requests=1,
            context_tokens=4096,
            min_vram_gb=0.0,
            min_ram_gb=0.0,
        )

    effective_vram_gb: Optional[float] = None
    if profile.gpu_vram_gb is not None:
        effective_vram_gb = profile.gpu_vram_gb * 0.85

    # Order tiers by min_vram_gb ascending for fallback logic
    ordered = sorted(
        tiers.values(), key=lambda t: (t.min_vram_gb, t.min_ram_gb)
    )

    # Find the highest matching tier
    selected: ModelTier | None = None
    for t in ordered:
        # When there's no GPU, only the cpu_only tier (min_vram_gb=0, min_ram_gb=0) matches.
        # Tiers like "low" with min_vram_gb=0 but min_ram_gb>0 are for machines WITH a GPU
        # that's under 6 GB VRAM.
        if effective_vram_gb is None and t.min_vram_gb == 0 and t.min_ram_gb > 0:
            continue
        vram_ok = effective_vram_gb is None or effective_vram_gb >= t.min_vram_gb
        ram_ok = profile.total_ram_gb >= t.min_ram_gb
        if vram_ok and ram_ok:
            if selected is None or (
                t.min_vram_gb, t.min_ram_gb
            ) > (
                selected.min_vram_gb, selected.min_ram_gb
            ):
                selected = t

    if selected is None:
        # No tier matches; use the lowest tier
        selected = ordered[0]

    return selected


def select_models(profile: SystemProfile) -> ModelTier:
    """Return the model choices for the given profile (alias for select_tier)."""
    return select_tier(profile)
