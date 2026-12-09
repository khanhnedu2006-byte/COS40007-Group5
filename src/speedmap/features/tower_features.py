"""Tower features for any list of points. SHARED by training and the backend.   Owner: Person 1

Output columns: latitude, longitude + config.TOWER_FEATURES
    (dist_nearest_tower_m, towers_500m, towers_1km)
All model features together are built by speedmap.features.point_features.PointFeaturizer.
dist_nearest_tower_m is the true distance to the nearest tower (not capped), because distance
matters a lot in the suburbs.
"""

import numpy as np
import pandas as pd

from speedmap import config
from speedmap.features.spatial import TowerIndex


def tower_features(
    lat: np.ndarray, lon: np.ndarray, index: TowerIndex
) -> pd.DataFrame:
    """Compute tower distance and count features for a vector of coordinates."""
    lat = np.asarray(lat, dtype=float)
    lon = np.asarray(lon, dtype=float)
    feats = pd.DataFrame(
        {
            "latitude": lat,
            "longitude": lon,
            "dist_nearest_tower_m": np.round(index.nearest_distance(lat, lon), 1),
            "towers_500m": index.count_within(lat, lon, 500),
            "towers_1km": index.count_within(lat, lon, 1000),
        }
    )
    return feats[["latitude", "longitude"] + config.TOWER_FEATURES]
