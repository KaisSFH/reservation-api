from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)
RESA = {"terrain": 1, "jour": "2027-02-01", "heure": 18, "nom": "Sami"}


def test_pas_de_double_reservation():
    premiere = client.post("/reservations", json=RESA)
    assert premiere.status_code == 201
    assert client.post("/reservations", json=RESA).status_code == 409
    assert client.post("/reservations", json={**RESA, "terrain": 2}).status_code == 201
    rid = premiere.json()["id"]
    assert client.delete(f"/reservations/{rid}").status_code == 204
    assert client.delete(f"/reservations/{rid}").status_code == 404
    assert client.post("/reservations", json=RESA).status_code == 201


def test_validation_et_metriques():
    assert client.post("/reservations", json={**RESA, "heure": 23}).status_code == 422
    assert client.get("/health").json() == {"status": "ok"}
    assert "reservations_refusees_total" in client.get("/metrics").text
