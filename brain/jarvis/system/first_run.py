"""Check and pull missing Ollama/Whisper models on first run.

Selects models based on the machine's hardware tier (RAM, VRAM, CPU).
Supports a manual tier override via config/settings.toml.
"""

from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
from typing import Optional

from .model_select import ModelTier, select_tier
from .profile import SystemProfile, get_profile


VOICE_MODELS_DIR_NAME = "models"


def _ollama_available() -> bool:
    return shutil.which("ollama") is not None


def _installed_models() -> set[str]:
    """Return the set of model names already present in Ollama."""
    if not _ollama_available():
        return set()
    try:
        result = subprocess.run(
            ["ollama", "list"],
            capture_output=True,
            text=True,
            timeout=30,
        )
        if result.returncode != 0:
            return set()
        models: set[str] = set()
        for line in result.stdout.strip().splitlines()[1:]:  # skip header
            parts = line.split()
            if parts:
                models.add(parts[0])
        return models
    except (subprocess.TimeoutExpired, OSError):
        return set()


def _pull_model(name: str) -> bool:
    """Pull a model with visible progress. Returns True on success."""
    print(f"Pulling {name} ...")
    try:
        proc = subprocess.Popen(
            ["ollama", "pull", name],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        assert proc.stdout is not None
        for line in proc.stdout:
            print(line, end="")
        proc.wait()
        return proc.returncode == 0
    except (OSError, subprocess.SubprocessError) as exc:
        print(f"Failed to pull {name}: {exc}")
        return False


def _check_free_disk_space(path: str, required_mb: int) -> bool:
    """Check if there is at least required_mb free on the filesystem at path."""
    try:
        stat = shutil.disk_usage(path)
        free_mb = stat.free / (1024 * 1024)
        return free_mb >= required_mb
    except OSError:
        return False


def _download_whisper(size: str) -> None:
    """Download the faster-whisper model (downloaded on first transcription)."""
    print(f"Whisper model size selected: {size} (downloaded on first transcription)")


def _ensure_models_dir() -> str:
    """Return the path to the models directory, creating it if needed."""
    models_dir = str(Path.home() / ".jarvis" / VOICE_MODELS_DIR_NAME)
    Path(models_dir).mkdir(parents=True, exist_ok=True)
    return models_dir


def _download_piper_voice(language: str = "en") -> str:
    """Download a Piper voice file for the given language.

    Returns the path to the voice file (or a placeholder if download is
    deferred to first use).
    """
    models_dir = _ensure_models_dir()
    voice_filename = f"{language}-voice.onnx"
    voice_path = Path(models_dir) / voice_filename

    if voice_path.exists():
        print(f"Piper voice already present: {voice_path}")
        return str(voice_path)

    print(f"Piper voice for '{language}' will be downloaded on first TTS use.")
    print(f"  Expected location: {voice_path}")
    return str(voice_path)


def _read_tier_override() -> Optional[str]:
    """Read optional tier override from config/settings.toml.

    Returns the tier name string, or None if not set or invalid.
    """
    config_path = Path(__file__).resolve().parent.parent.parent.parent / "config" / "settings.toml"
    if not config_path.exists():
        return None
    try:
        import tomllib
        with config_path.open("rb") as f:
            data = tomllib.load(f)
        tier = data.get("tier", "auto")
        if tier and tier != "auto":
            return tier
    except Exception:  # noqa: BLE001
        pass
    return None


def _tier_fits_machine(tier: ModelTier, profile: SystemProfile) -> bool:
    """Check if the machine has enough resources for the given tier."""
    ram_ok = profile.total_ram_gb >= tier.min_ram_gb
    vram_ok = True
    if profile.gpu_vram_gb is not None:
        effective_vram = profile.gpu_vram_gb * 0.85
        vram_ok = effective_vram >= tier.min_vram_gb
    return ram_ok and vram_ok


def first_run(profile: Optional[SystemProfile] = None) -> ModelTier:
    """Ensure the models for this machine's tier are present in Ollama.

    Works offline when models already exist. Also prepares voice models
    (Whisper + Piper) for the voice pipeline. Returns the selected tier.

    The tier is selected based on hardware profile, with an optional override
    from config/settings.toml. If the override exceeds machine capabilities,
    a warning is printed and the tier is downgraded.
    """
    if profile is None:
        profile = get_profile()

    # Determine tier: override from config, or auto-select
    override = _read_tier_override()
    tiers = _load_all_tiers()

    if override and override != "auto":
        if override in tiers:
            selected = tiers[override]
            if not _tier_fits_machine(selected, profile):
                print(
                    f"WARNING: Requested tier '{override}' exceeds machine "
                    f"capabilities (RAM: {profile.total_ram_gb}GB, "
                    f"VRAM: {profile.gpu_vram_gb}GB). Falling back to "
                    f"best-fit tier."
                )
                selected = select_tier(profile)
        else:
            print(f"WARNING: Unknown tier '{override}' in config. Auto-selecting.")
            selected = select_tier(profile)
    else:
        selected = select_tier(profile)

    tier = selected
    print(f"Selected tier: {tier.name}")
    print(f"  LLM: {tier.llm}")
    print(f"  Embedding: {tier.embedding}")
    print(f"  Whisper: {tier.whisper_size}")
    print(f"  Max parallel tasks: {tier.max_parallel_tasks}")
    print(f"  Max parallel model requests: {tier.max_parallel_model_requests}")

    # Check free disk space before downloading
    models_dir = _ensure_models_dir()
    # Estimate: LLM (~4GB) + embedding (~100MB) + whisper (~100MB) = ~4.2GB
    required_mb = 4200
    if not _check_free_disk_space(models_dir, required_mb):
        print(
            f"WARNING: Insufficient disk space (need ~{required_mb}MB). "
            f"Model download may fail."
        )

    if not _ollama_available():
        print("Ollama not installed; skipping model pulls.")
    else:
        installed = _installed_models()
        needed = {tier.llm, tier.embedding}

        missing = needed - installed
        if missing:
            print(f"Missing models: {sorted(missing)}")
            for model in sorted(missing):
                if not _pull_model(model):
                    print(f"WARNING: Failed to pull {model}.")
        else:
            print("All required Ollama models already present.")

    _download_whisper(tier.whisper_size)

    # Prepare voice models
    print("Preparing voice models...")
    _download_whisper(tier.whisper_size)
    _download_piper_voice(language="en")
    _download_piper_voice(language="ta")  # Tamil support

    return tier


def _load_all_tiers() -> dict[str, ModelTier]:
    """Load all hardware tiers from installer/models_manifest.toml."""
    manifest_path = (
        Path(__file__).resolve().parent.parent.parent.parent
        / "installer"
        / "models_manifest.toml"
    )
    try:
        import tomllib
        with manifest_path.open("rb") as f:
            data = tomllib.load(f)
    except Exception:  # noqa: BLE001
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


def main() -> None:
    """Run first_run on the current machine and print the result."""
    tier = first_run()
    print(f"Done. Tier: {tier.name}")


if __name__ == "__main__":
    main()
