"""Per-pixel features from the elevation grid."""
from __future__ import annotations

import numpy as np


def slope_deg(z: np.ndarray, res: float) -> np.ndarray:
    """Slope in degrees by central differences (Horn's method is for later)."""
    gy, gx = np.gradient(z, res)
    return np.degrees(np.arctan(np.hypot(gx, gy))).astype(np.float32)


# Feature name -> function(z, res). Step 2 adds the rest.
FEATURES = {"slope": slope_deg}
