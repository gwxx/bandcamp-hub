"""Shared waveform fixture helpers for tests (single source of truth for current version)."""

CURRENT_WAVEFORM_VERSION = 3


def make_sample_waveform(
    low: list[int] | None = None,
    mid: list[int] | None = None,
    high: list[int] | None = None,
    *,
    version: int = CURRENT_WAVEFORM_VERSION,
) -> dict:
    """Return a valid integer (0..255) 3-band waveform dict at the current schema version."""
    return {
        "v": version,
        "low": list(low) if low is not None else [90, 120, 100, 130],
        "mid": list(mid) if mid is not None else [50, 70, 60, 65],
        "high": list(high) if high is not None else [30, 40, 35, 45],
    }
