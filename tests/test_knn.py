"""Focused tests for the geographic KNN baseline."""

import inspect

import numpy as np
import pandas as pd
import pytest

from speedmap.cli.train_knn import evaluate_knn
from speedmap.models.baselines import KNNBaseline


def test_repeated_coordinates_are_combined_by_test_count() -> None:
    """Repeated quarters at one location occupy one neighbour position."""
    rows = pd.DataFrame(
        {"latitude": [21.0, 21.0, 21.0], "longitude": [105.0, 105.0, 106.0]}
    )
    model = KNNBaseline(n_neighbors=2).fit(
        rows,
        np.array([10.0, 30.0, 100.0]),
        np.array([1.0, 3.0, 1.0]),
    )
    query = pd.DataFrame({"latitude": [21.0], "longitude": [105.5]})
    assert model.predict(query)[0] == pytest.approx(62.5)


def test_invalid_aggregation_weight_is_rejected() -> None:
    """Zero or negative test counts cannot silently alter an average."""
    rows = pd.DataFrame({"latitude": [21.0], "longitude": [105.0]})
    with pytest.raises(ValueError, match="positive"):
        KNNBaseline(1).fit(rows, np.array([10.0]), np.array([0.0]))


def test_evaluate_knn_default_matches_baseline() -> None:
    """CV evaluation default n_neighbors matches the saved KNNBaseline default."""
    default_k = inspect.signature(evaluate_knn).parameters["n_neighbors"].default
    assert default_k == KNNBaseline().n_neighbors == 25


def test_distance_weighting_favors_closer_neighbor() -> None:
    """Default distance weighting gives closer neighbours more influence."""
    rows = pd.DataFrame(
        {"latitude": [21.0, 21.0], "longitude": [105.0, 106.0]}
    )
    model = KNNBaseline(n_neighbors=2).fit(rows, np.array([20.0, 100.0]))
    query = pd.DataFrame({"latitude": [21.0], "longitude": [105.1]})
    pred = model.predict(query)[0]
    assert 20.0 < pred < 60.0
