"""Application tests run without raw datasets or a trained model."""

import pytest
from fastapi.testclient import TestClient

from speedmap.api.main import create_app


@pytest.fixture(scope="module")
def client():
    with TestClient(create_app("demo")) as service:
        yield service


def test_demo_health_identifies_fixture_data(client):
    status = client.get("/api/health").json()
    assert status["ready"] and status["mode"] == "demo"
    assert not status["model_loaded"]
    towers = client.get("/api/towers").json()
    assert len(towers) == status["tower_count"] > 3
    assert status["tower_data_source"] in {"dataset", "simulated"}


@pytest.mark.parametrize(
    "lat,lon", [(21.0285, 105.8542), (21.0589, 105.8233), (20.9719, 105.7772)]
)
def test_inside_points_return_consistent_complete_predictions(client, lat, lon):
    response = client.get("/api/predict", params={"lat": lat, "lon": lon})
    assert response.status_code == 200
    result = response.json()
    assert result == client.get("/api/predict", params={"lat": lat, "lon": lon}).json()
    assert result["source"] == "demo" and result["model_name"] == "simulated"
    assert result["area_download_mbps"] >= 0
    assert result["area_radius_m"] == 500
    assert result["area_points"] == result["area_grid_points"] > 1
    assert result["area_ookla_tiles"] == 0
    assert all(
        result.get(key) is None
        for key in (
            "download_mbps",
            "upload_mbps",
            "latency_ms",
            "download_low",
            "theory_mbps",
        )
    )
    distances = [tower["distance_m"] for tower in result["nearest_towers"]]
    assert len(distances) == 3 and distances == sorted(distances)
    from speedmap import config

    assert result["area_quality_level"] == config.quality_level(
        result["area_download_mbps"]
    )


@pytest.mark.parametrize("lat,lon", [(10.7769, 106.7009), (21.3089, 105.6049), (21.17, 105.85)])
def test_outside_polygon_is_rejected_even_inside_old_bounding_box(client, lat, lon):
    response = client.get("/api/predict", params={"lat": lat, "lon": lon})
    assert response.status_code == 422
    assert "outside Hanoi" in response.json()["detail"]


@pytest.mark.parametrize(
    "params",
    [
        {},
        {"lat": "text", "lon": 105},
        {"lat": 91, "lon": 105},
        {"lat": 21, "lon": 181},
        {"lat": "nan", "lon": 105},
        {"lat": 21, "lon": "inf"},
    ],
)
def test_invalid_coordinates_are_validation_errors(client, params):
    assert client.get("/api/predict", params=params).status_code == 422


def test_map_receives_administrative_boundary(client):
    geo = client.get("/api/boundary").json()
    assert geo["type"] == "FeatureCollection"
    assert geo["features"][0]["geometry"]["type"] in {"Polygon", "MultiPolygon"}


def test_unavailable_model_never_falls_back_to_demo(monkeypatch):
    def missing(*args):
        raise FileNotFoundError("No model yet")

    monkeypatch.setattr("speedmap.inference.predictor.load_model", missing)
    with TestClient(create_app("model")) as client:
        status = client.get("/api/health").json()
        assert not status["ready"] and status["mode"] == "model"
        assert client.get("/api/towers").status_code == 503
        assert client.get("/api/predict?lat=21.0285&lon=105.8542").status_code == 503


def test_predictor_failure_is_recoverable():
    class BrokenPredictor:
        def predict(self, lat, lon):
            raise RuntimeError("private implementation detail")

    with TestClient(create_app("demo", BrokenPredictor())) as client:
        response = client.get("/api/predict?lat=21.0285&lon=105.8542")
        assert response.status_code == 503
        assert "private implementation detail" not in response.text


def test_allowed_local_origin_can_call_api(client):
    response = client.get("/api/health", headers={"Origin": "http://127.0.0.1:5173"})
    assert response.headers["access-control-allow-origin"] == "http://127.0.0.1:5173"


def test_invalid_mode_fails_explicitly():
    with pytest.raises(ValueError, match="SPEEDMAP_MODE"):
        create_app("automatic")


def test_model_choices_are_per_request_and_validate_names(monkeypatch):
    from fastapi import HTTPException

    from speedmap import config
    from speedmap.api.demo import DemoPredictor

    class ModelService:
        def __init__(self):
            self.demo = DemoPredictor()

        def tower_list(self):
            return self.demo.tower_list()

        def available_models(self):
            return {"default": "knn", "models": ["knn", "hybrid"]}

        def predict(self, lat, lon, model_name=None):
            return {
                **self.demo.predict(lat, lon),
                "source": "model",
                "model_name": model_name or "knn",
            }

    monkeypatch.setattr(config, "inside_hanoi", lambda *_: True)
    app = create_app("model", ModelService())
    app.state.predictor = ModelService()
    endpoints = {
        route.path: route.endpoint for route in app.routes if hasattr(route, "endpoint")
    }
    assert endpoints["/api/models"]() == {"default": "knn", "models": ["knn", "hybrid"]}
    predict = endpoints["/api/predict"]
    assert predict(21.02, 105.85, "hybrid").model_name == "hybrid"
    assert predict(21.02, 105.85, None).model_name == "knn"
    with pytest.raises(HTTPException) as error:
        predict(21.02, 105.85, "missing")
    assert error.value.status_code == 422
