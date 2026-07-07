from fastapi.testclient import TestClient

from commentmate.api.server import app, store

client = TestClient(app)


def setup_function() -> None:
    store.reset()


def test_frontdesk_to_customer_copy_flow() -> None:
    store_response = client.get("/api/store/current")
    assert store_response.status_code == 200
    assert store_response.json()["data"]["name"] == "南宁万景商务酒店"

    qr_response = client.post(
        "/api/qrcodes",
        json={
            "sellingPointIds": ["clean", "frontdesk", "parking"],
            "frontendBaseUrl": "http://example.test",
        },
    )
    assert qr_response.status_code == 200
    qr_data = qr_response.json()["data"]
    assert qr_data["customerUrl"].startswith("http://example.test/customer/")
    assert qr_data["qrCodeDataUrl"].startswith("data:image/png;base64,")

    visit_response = client.post(f"/api/qrcodes/{qr_data['id']}/visits")
    assert visit_response.status_code == 200
    visit_data = visit_response.json()["data"]
    assert len(visit_data["candidates"]) == 3

    review_id = visit_data["candidates"][0]["id"]
    copy_response = client.post(
        f"/api/visits/{visit_data['id']}/copy",
        json={"reviewId": review_id},
    )
    assert copy_response.status_code == 200
    assert copy_response.json()["data"]["copiedReviewId"] == review_id

    stats_response = client.get("/api/stats/summary")
    assert stats_response.status_code == 200
    stats = stats_response.json()["data"]
    assert stats["qrcodeCount"] == 1
    assert stats["scanCount"] == 1
    assert stats["copyCount"] == 1
    assert stats["copyRate"] == 1


def test_consecutive_visits_rotate_candidates() -> None:
    qr_response = client.post("/api/qrcodes", json={"sellingPointIds": ["clean"]})
    qr_id = qr_response.json()["data"]["id"]

    first = client.post(f"/api/qrcodes/{qr_id}/visits").json()["data"]
    second = client.post(f"/api/qrcodes/{qr_id}/visits").json()["data"]

    first_ids = [item["id"] for item in first["candidates"]]
    second_ids = [item["id"] for item in second["candidates"]]
    assert first_ids != second_ids


def test_empty_selling_points_fall_back_to_defaults() -> None:
    qr_response = client.post("/api/qrcodes", json={"sellingPointIds": []})
    assert qr_response.status_code == 200
    assert qr_response.json()["data"]["sellingPointIds"] == ["clean", "frontdesk", "parking"]
