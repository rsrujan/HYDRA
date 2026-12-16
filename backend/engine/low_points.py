"""Local minima along a sampled profile. No inference about water or drainage."""

from math import isfinite


def find_low_points(samples):
    """Group consecutive equal heights and require a higher sample on each side.

    Compare original heights because rounding a grade can hide a small change.
    Distances delimit the lowest samples only, not a physical basin boundary.
    """
    points = []
    for i, sample in enumerate(samples, 1):
        if not isinstance(sample, dict):
            raise ValueError(f"Invalid sample {i}.")
        d, h = sample.get("distance_m"), sample.get("elevation_m")
        if any(type(x) not in (float, int) or not isfinite(x) for x in (d, h)):
            raise ValueError(f"Missing or invalid distance or elevation at sample {i}.")
        if d < 0 or (points and d <= points[-1][0]):
            raise ValueError("Distances must be nonnegative and strictly increasing.")
        points.append((d, h))
    if len(points) < 3:
        raise ValueError("At least three samples are required to check both sides.")

    candidates = []
    first = 0
    while first < len(points):
        height = points[first][1]
        after = first + 1
        while after < len(points) and points[after][1] == height:
            after += 1
        if (first > 0 and after < len(points)
                and points[first - 1][1] > height and points[after][1] > height):
            # For a flat bottom, use the first higher sample on each side.
            previous = points[first - 1][1]
            following = points[after][1]
            depth = min(previous, following) - height
            if not isfinite(depth):
                raise ValueError("Relative depth exceeds the numeric range.")
            candidates.append({
                "start_m": points[first][0],
                "end_m": points[after - 1][0],
                "elevation_m": height,
                "bottom_samples": after - first,
                "previous_elevation_m": previous,
                "next_elevation_m": following,
                "relative_depth_m": depth,
            })
        first = after
    return {
        "affects_routing": False,
        "interpretation": "Relative depth measures terrain below the lower adjacent sample. Water depth is unknown.",
        "candidate_count": len(candidates),
        "candidates": candidates,
    }
