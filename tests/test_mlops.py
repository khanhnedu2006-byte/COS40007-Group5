import numpy as np
import pandas as pd
import pytest

from speedmap import config
from speedmap.mlops.ingest import quarter_key
from speedmap.mlops.monitor import drift_table, psi
from speedmap.mlops.validate import check_batch

PARAMS = {
    "quality": {"min_rows": 3, "max_missing_share": 0.02, "max_download_mbps": 2000},
    "drift": {"bins": 10, "psi_threshold": 0.2, "max_drifted_share": 0.3},
}


def batch(n=5):
    rows = {c: np.linspace(1, 2, n) for c in config.FEATURE_COLUMNS}
    rows.update({
        "latitude": np.full(n, 21.0285),
        "longitude": np.full(n, 105.8542),
        "quarter": ["2026-3"] * n,
        "quadkey": [f"q{i}" for i in range(n)],
        "tests": np.full(n, 10),
        config.GROUP_COLUMN: np.arange(n),
        config.WEIGHT_COLUMN: np.ones(n),
        config.TARGET_COLUMN: np.linspace(50, 150, n),
    })
    return pd.DataFrame(rows)


def failed(checks):
    return {c["check"] for c in checks if not c["passed"]}


def test_quarters_sort_chronologically():
    assert sorted(["2025-4", "2024-4", "2026-1"], key=quarter_key) == ["2024-4", "2025-4", "2026-1"]


def test_psi_is_zero_for_same_distribution_and_large_for_a_shift():
    rng = np.random.default_rng(0)
    reference = rng.normal(100, 20, 5000)
    assert psi(reference, rng.normal(100, 20, 5000)) < 0.02
    assert psi(reference, rng.normal(160, 20, 5000)) > 1


def test_drift_table_flags_only_the_shifted_feature():
    rng = np.random.default_rng(1)
    reference = pd.DataFrame({"a": rng.normal(0, 1, 2000), "b": rng.normal(0, 1, 2000)})
    new = pd.DataFrame({"a": rng.normal(0, 1, 800), "b": rng.normal(3, 1, 800)})
    table = drift_table(reference, new, ["a", "b"], PARAMS["drift"]).set_index("feature")
    assert not table.loc["a", "drifted"]
    assert table.loc["b", "drifted"]


def test_clean_batch_passes_quality_gate():
    assert failed(check_batch(batch(), PARAMS)) == set()


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        (lambda d: d.drop(columns="towers_1km"), {"schema"}),
        (lambda d: pd.concat([d, d.iloc[[0]]]), {"duplicates"}),
        (lambda d: d.assign(latitude=20.0), {"inside_study_area"}),
        (lambda d: d.assign(**{config.TARGET_COLUMN: -1.0}), {"target_range"}),
        (lambda d: d.iloc[:2], {"min_rows"}),
    ],
)
def test_quality_gate_rejects_bad_batches(change, expected):
    assert expected <= failed(check_batch(change(batch()), PARAMS))
