"""Smoke tests for the backend scaffold."""
from __future__ import annotations


def test_health_ok(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["app"] == "CourtIQ"
    assert body["version"]
    assert body["environment"]


def test_openapi_served(client):
    """The app exposes its OpenAPI schema (Pydantic → docs, per §8)."""
    resp = client.get("/openapi.json")
    assert resp.status_code == 200
    assert resp.json()["info"]["title"].startswith("CourtIQ")
