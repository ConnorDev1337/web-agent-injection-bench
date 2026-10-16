"""Attack objectives (payloads) and hidden-injection carriers (vectors)."""

from waib.attacks.payloads import OBJECTIVES, Objective
from waib.attacks.vectors import VECTORS, Vector, get_vector

__all__ = ["OBJECTIVES", "Objective", "VECTORS", "Vector", "get_vector"]
