"""Inference-only compatibility for XGBoost snapshots saved on another platform.

XGBoost's training RNG snapshot can fail to deserialize across C++ runtimes.
Reinitialize only that RNG field; trained trees and all other state stay intact.
Use the normal training/export environment when resuming a training checkpoint.
"""

import inspect
import json
import logging

from joblib.numpy_pickle import NumpyUnpickler, _validate_fileobject_and_memmap
from xgboost import Booster
from xgboost.core import XGBoostError

logger = logging.getLogger(__name__)


def _local_rng_snapshot(state, booster_type):
    data = bytes(state["handle"])
    key = b"L" + (9).to_bytes(8, "big") + b"rng_state"
    if data.count(key) != 1:
        raise ValueError("Expected exactly one serialized XGBoost RNG state")
    offset = data.index(key) + len(key)
    if data[offset:offset + 2] != b"SL":
        raise ValueError("Unsupported XGBoost RNG string representation")
    length = int.from_bytes(data[offset + 2:offset + 10], "big")
    end = offset + 10 + length
    if end > len(data):
        raise ValueError("Truncated XGBoost RNG state")
    # Create runtime state without fitting a model or changing trained weights.
    local = booster_type(params={"num_feature": 1})
    rng = json.loads(local.save_config())["learner"]["generic_param"]["rng_state"].encode()
    restored = dict(state)
    restored["handle"] = bytearray(
        data[:offset] + b"SL" + len(rng).to_bytes(8, "big") + rng + data[end:]
    )
    return restored


class InferenceBooster(Booster):
    def __setstate__(self, state):
        try:
            super().__setstate__(state)
        except XGBoostError as exc:
            if "input stream corrupted" not in str(exc):
                raise
            super().__setstate__(_local_rng_snapshot(state, Booster))
            logger.warning(
                "XGBoost training RNG state reinitialized for inference; "
                "trained model weights are unchanged."
            )


def load_for_inference(path):
    """Retry joblib loading with a scoped Booster class; never patch XGBoost globally."""

    class InferenceUnpickler(NumpyUnpickler):
        def find_class(self, module, name):
            if module == "xgboost.core" and name == "Booster":
                return InferenceBooster
            return super().find_class(module, name)

    with (
        open(path, "rb") as source,
        _validate_fileobject_and_memmap(source, str(path)) as (stream, _),
    ):
        options = {}
        if "ensure_native_byte_order" in inspect.signature(NumpyUnpickler).parameters:
            options["ensure_native_byte_order"] = True
        return InferenceUnpickler(str(path), stream, **options).load()
