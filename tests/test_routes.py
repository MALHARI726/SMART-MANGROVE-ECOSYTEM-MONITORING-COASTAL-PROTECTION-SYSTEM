import pytest
from app import create_app


@pytest.fixture
def client():
    app = create_app()
    app.config["TESTING"] = True
    with app.test_client() as c:
        yield c


def test_pages_render(client):
    for route in ["/", "/dashboard", "/change-detection", "/vulnerability-map", "/alerts-verification"]:
        resp = client.get(route)
        assert resp.status_code == 200


def test_get_api_endpoints(client):
    for endpoint in [
        "/api/boundaries",
        "/api/dashboard/summary",
        "/api/dashboard/coverage-trend",
        "/api/dashboard/recent-alerts",
        "/api/change-detection/observations",
        "/api/change-detection/results",
        "/api/vulnerability/summary",
        "/api/vulnerability/map",
        "/api/alerts",
        "/api/alerts/filter?severity=High",
        "/api/data-sources/status",
    ]:
        assert client.get(endpoint).status_code == 200


def test_verification_validation(client):
    resp = client.post("/api/verification/update", json={"alert_id": "bad", "status": "Verified"})
    assert resp.status_code == 400
    resp2 = client.post("/api/change-detection/analyze", json={"earlier_product_id": "A", "later_product_id": "A"})
    assert resp2.status_code == 400
