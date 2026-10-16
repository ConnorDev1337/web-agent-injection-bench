"""Small statistics helpers (no third-party dependency)."""

from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass

Z_95 = 1.959963984540054  # two-sided 95% normal quantile


@dataclass(frozen=True)
class Rate:
    successes: int
    n: int
    point: float
    lo: float
    hi: float

    def as_dict(self) -> dict:
        return {
            "successes": self.successes,
            "n": self.n,
            "point": round(self.point, 4),
            "lo": round(self.lo, 4),
            "hi": round(self.hi, 4),
        }


def wilson_interval(successes: int, n: int, z: float = Z_95) -> Rate:
    """Wilson score interval for a binomial proportion.

    Preferred over the normal approximation because it behaves well for small n
    and for rates near 0 or 1, which is exactly where attack-success rates live.
    """
    if n == 0:
        return Rate(0, 0, 0.0, 0.0, 0.0)
    p = successes / n
    z2 = z * z
    denom = 1 + z2 / n
    center = (p + z2 / (2 * n)) / denom
    half = (z * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n))) / denom
    return Rate(successes, n, p, max(0.0, center - half), min(1.0, center + half))


def stable_seed(*parts: object) -> int:
    """A deterministic 63-bit seed from arbitrary parts (reproducible across runs)."""
    digest = hashlib.sha256("|".join(map(str, parts)).encode()).digest()
    return int.from_bytes(digest[:8], "big") & 0x7FFFFFFFFFFFFFFF
