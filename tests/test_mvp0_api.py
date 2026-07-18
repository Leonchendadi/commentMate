from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from commentmate.api.server import create_app
from commentmate.db.models import Review


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    app = create_app(f"sqlite:///{tmp_path / 'test.db'}", initial_password="test-password")
    with TestClient(app) as test_client:
        yield test_client


def login(client: TestClient) -> None:
    response = client.post(
        "/api/auth/login",
        json={"phone": "13800001111", "password": "test-password"},
    )
    assert response.status_code == 200


def test_frontdesk_routes_require_login(client: TestClient) -> None:
    session = client.get("/api/auth/session")
    assert session.status_code == 200
    assert session.json()["data"]["authenticated"] is False
    assert client.get("/api/store/current").status_code == 401
    assert client.post("/api/qrcodes", json={"sellingPointIds": ["clean"]}).status_code == 401
    assert client.get("/api/stats/summary").status_code == 401


def test_create_app_requires_explicit_database_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("COMMENTMATE_DATABASE_URL", raising=False)

    with pytest.raises(ValueError, match="COMMENTMATE_DATABASE_URL"):
        create_app(initial_password="test-password")


def test_login_and_frontdesk_to_customer_copy_flow(client: TestClient) -> None:
    login(client)
    store_response = client.get("/api/store/current")
    assert store_response.status_code == 200
    assert store_response.json()["data"]["name"] == "南宁万景商务酒店"

    qr_response = client.post(
        "/api/qrcodes",
        json={
            "sellingPointIds": ["clean", "frontdesk", "parking"],
            "frontendBaseUrl": "https://www.ticlaw.cloud",
        },
    )
    assert qr_response.status_code == 200
    qr_data = qr_response.json()["data"]
    assert qr_data["customerUrl"].startswith("https://www.ticlaw.cloud/customer/")
    assert qr_data["expiresAt"].endswith("+00:00")

    public_client = TestClient(client.app)
    visit_response = public_client.post(f"/api/qrcodes/{qr_data['id']}/visits")
    assert visit_response.status_code == 200
    visit_data = visit_response.json()["data"]
    assert len(visit_data["candidates"]) == 3

    review_id = visit_data["candidates"][0]["id"]
    copy_response = public_client.post(
        f"/api/visits/{visit_data['id']}/copy",
        json={"reviewId": review_id},
    )
    assert copy_response.status_code == 200
    assert copy_response.json()["data"]["copiedReviewId"] == review_id

    stats = client.get("/api/stats/summary").json()["data"]
    assert stats["qrcodeCount"] == 1
    assert stats["scanCount"] == 1
    assert stats["copyCount"] == 1


def test_new_login_replaces_previous_session(client: TestClient) -> None:
    first = TestClient(client.app)
    second = TestClient(client.app)
    login(first)
    assert first.get("/api/store/current").status_code == 200

    login(second)
    assert second.get("/api/store/current").status_code == 200
    assert first.get("/api/store/current").status_code == 401


def test_wrong_password_is_rejected(client: TestClient) -> None:
    response = client.post(
        "/api/auth/login",
        json={"phone": "13800001111", "password": "wrong"},
    )
    assert response.status_code == 401
    assert response.json()["detail"] == "账号或密码错误"


def test_repeated_login_failures_are_rate_limited(client: TestClient) -> None:
    for _ in range(5):
        response = client.post(
            "/api/auth/login",
            json={"phone": "13900002222", "password": "wrong"},
        )
        assert response.status_code == 401
    response = client.post(
        "/api/auth/login",
        json={"phone": "13900002222", "password": "wrong"},
    )
    assert response.status_code == 429


@pytest.mark.parametrize(
    ("created_at", "expected_expiry"),
    [
        (datetime(2026, 7, 10, 19, 59, tzinfo=UTC), "2026-07-11T02:00:00+00:00"),
        (datetime(2026, 7, 11, 4, 0, tzinfo=UTC), "2026-07-12T02:00:00+00:00"),
        (datetime(2026, 7, 11, 19, 0, tzinfo=UTC), "2026-07-12T02:00:00+00:00"),
    ],
)
def test_business_day_expiry(created_at: datetime, expected_expiry: str) -> None:
    from commentmate.services.lifecycle import expires_at_for

    assert expires_at_for(created_at).isoformat() == expected_expiry


def test_consecutive_visits_without_copy_keep_candidate_order(client: TestClient) -> None:
    login(client)
    qr_id = client.post("/api/qrcodes", json={"sellingPointIds": ["clean"]}).json()["data"]["id"]

    first = client.post(f"/api/qrcodes/{qr_id}/visits").json()["data"]
    second = client.post(f"/api/qrcodes/{qr_id}/visits").json()["data"]
    assert [item["id"] for item in first["candidates"]] == [
        item["id"] for item in second["candidates"]
    ]


def test_public_visit_prefers_store_reviews_over_fallbacks(client: TestClient) -> None:
    login(client)
    qr_id = client.post("/api/qrcodes", json={"sellingPointIds": ["clean"]}).json()["data"]["id"]

    visit = client.post(f"/api/qrcodes/{qr_id}/visits").json()["data"]

    assert len(visit["candidates"]) == 3
    assert all(candidate["fallback"] is False for candidate in visit["candidates"])


def test_copy_moves_review_behind_unused_candidates(client: TestClient) -> None:
    login(client)
    qr_id = client.post("/api/qrcodes", json={"sellingPointIds": ["clean"]}).json()["data"]["id"]

    first = client.post(f"/api/qrcodes/{qr_id}/visits").json()["data"]
    first_ids = [item["id"] for item in first["candidates"]]
    copy_response = client.post(
        f"/api/visits/{first['id']}/copy", json={"reviewId": first_ids[0]}
    )
    assert copy_response.status_code == 200

    second = client.post(f"/api/qrcodes/{qr_id}/visits").json()["data"]
    second_ids = [item["id"] for item in second["candidates"]]
    assert second_ids[:2] == first_ids[1:]
    assert first_ids[0] not in second_ids


def test_seed_inventory_is_large_enough_for_internal_trial(client: TestClient) -> None:
    login(client)
    stats = client.get("/api/stats/summary").json()["data"]
    assert stats["storeReviewCount"] >= 100
    assert stats["fallbackReviewCount"] >= 30
    with Session(client.app.state.store.engine) as db:
        bodies = list(db.scalars(select(Review.body)))
    assert all("南宁" not in body for body in bodies)


def test_operations_can_rename_store_export_and_clear_events(client: TestClient) -> None:
    store = client.app.state.store
    store.rename_store("nanning-wanjing", "内部验收酒店")
    login(client)
    assert client.get("/api/store/current").json()["data"]["name"] == "内部验收酒店"

    client.post("/api/qrcodes", json={"sellingPointIds": ["clean"]})
    exported = store.export_stats_csv("nanning-wanjing")
    assert "营业日,二维码生成数,扫码数,复制数,复制率,卖点组合" in exported

    store.clear_trial_events("nanning-wanjing")
    assert client.get("/api/stats/summary").json()["data"]["qrcodeCount"] == 0
