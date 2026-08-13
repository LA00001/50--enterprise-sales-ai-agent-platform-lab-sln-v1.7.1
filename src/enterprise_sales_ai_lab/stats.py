from __future__ import annotations


def percentile(values: list[float], fraction: float) -> float:
    """Linearly interpolated percentile compatible with small samples."""
    if not values:
        raise ValueError("percentile_requires_values")
    ordered = sorted(float(value) for value in values)
    fraction = max(0.0, min(1.0, float(fraction)))
    if len(ordered) == 1:
        return ordered[0]
    position = (len(ordered) - 1) * fraction
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    weight = position - lower
    return ordered[lower] * (1.0 - weight) + ordered[upper] * weight
