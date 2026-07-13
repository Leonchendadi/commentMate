"""FastAPI application for commentMate MVP0."""

from __future__ import annotations

import base64
import os
import time
from collections import defaultdict, deque
from datetime import UTC, datetime
from io import BytesIO
from typing import Annotated, Any

import qrcode  # type: ignore[import-untyped]
from fastapi import Cookie, Depends, FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from commentmate.core.mvp0 import selling_point_names
from commentmate.db.models import QrCode, Visit
from commentmate.runtime_env import load_runtime_env
from commentmate.services.mvp0_store import AuthenticatedAccount, Mvp0Store

SESSION_COOKIE = "commentmate_session"


def require_account(
    request: Request, commentmate_session: str | None = Cookie(default=None)
) -> AuthenticatedAccount:
    store: Mvp0Store = request.app.state.store
    account = store.authenticate(commentmate_session)
    if account is None:
        raise HTTPException(status_code=401, detail="请先登录")
    return account


RequiredAccount = Annotated[AuthenticatedAccount, Depends(require_account)]


class LoginRequest(BaseModel):
    phone: str
    password: str


class CreateQrRequest(BaseModel):
    selling_point_ids: list[str] = Field(default_factory=list, alias="sellingPointIds")
    frontend_base_url: str = Field("https://www.ticlaw.cloud", alias="frontendBaseUrl")


class CopyRequest(BaseModel):
    review_id: str = Field(alias="reviewId")


def success(data: Any) -> dict[str, Any]:
    return {"success": True, "data": data}


def qrcode_data_url(value: str) -> str:
    image = qrcode.make(value)
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return f"data:image/png;base64,{base64.b64encode(buffer.getvalue()).decode('ascii')}"


def iso_utc(value: datetime) -> str:
    aware = value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)
    return aware.isoformat()


def create_app(database_url: str | None = None, initial_password: str | None = None) -> FastAPI:
    load_runtime_env()
    resolved_database_url = database_url or os.environ.get("COMMENTMATE_DATABASE_URL")
    if not resolved_database_url:
        raise ValueError("set COMMENTMATE_DATABASE_URL or pass database_url to create_app")
    app = FastAPI(title="commentMate MVP0 API")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["https://www.ticlaw.cloud", "http://localhost:3000"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    store = Mvp0Store(
        resolved_database_url,
        initial_password=initial_password or os.environ.get("COMMENTMATE_INITIAL_PASSWORD"),
    )
    app.state.store = store
    login_failures: dict[str, deque[float]] = defaultdict(deque)

    def qr_payload(record: QrCode, frontend_base_url: str) -> dict[str, Any]:
        customer_url = f"{frontend_base_url.rstrip('/')}/customer/{record.id}"
        return {
            "id": record.id,
            "storeName": store.store_name_for_qr(record.id),
            "sellingPointIds": record.selling_point_ids,
            "sellingPointNames": selling_point_names(record.selling_point_ids),
            "createdAt": iso_utc(record.created_at),
            "expiresAt": iso_utc(record.expires_at),
            "customerUrl": customer_url,
            "qrCodeDataUrl": qrcode_data_url(customer_url),
            "frontdeskScript": "您对这次入住满意的话，可以扫码选一条评价复制，写起来会快很多。",
        }

    def visit_payload(visit: Visit) -> dict[str, Any]:
        qr_record = store.get_qrcode(visit.qr_id)
        if qr_record is None:
            raise HTTPException(status_code=404, detail="二维码不存在")
        return {
            "id": visit.id,
            "qrId": visit.qr_id,
            "storeName": store.store_name_for_qr(visit.qr_id),
            "sellingPointNames": selling_point_names(qr_record.selling_point_ids),
            "candidates": store.review_payloads(visit.candidate_ids),
            "copiedReviewId": visit.copied_review_id,
            "copiedAt": iso_utc(visit.copied_at) if visit.copied_at else None,
        }

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return success({"status": "ok"})

    @app.post("/api/auth/login")
    def login(payload: LoginRequest, response: Response) -> dict[str, Any]:
        now = time.monotonic()
        failures = login_failures[payload.phone]
        while failures and now - failures[0] > 300:
            failures.popleft()
        if len(failures) >= 5:
            raise HTTPException(status_code=429, detail="登录尝试过多，请稍后再试")
        token = store.login(payload.phone, payload.password)
        if token is None:
            failures.append(now)
            raise HTTPException(status_code=401, detail="账号或密码错误")
        failures.clear()
        response.set_cookie(
            SESSION_COOKIE,
            token,
            max_age=30 * 24 * 60 * 60,
            secure=os.environ.get("COMMENTMATE_SECURE_COOKIE", "0") == "1",
            httponly=True,
            samesite="lax",
            path="/",
        )
        return success({"phone": payload.phone})

    @app.get("/api/auth/session")
    def session(commentmate_session: str | None = Cookie(default=None)) -> dict[str, Any]:
        account = store.authenticate(commentmate_session)
        return success(
            {
                "authenticated": account is not None,
                "storeId": account.store_id if account else None,
            }
        )

    @app.post("/api/auth/logout")
    def logout(response: Response) -> dict[str, Any]:
        response.delete_cookie(SESSION_COOKIE, path="/")
        return success({"authenticated": False})

    @app.get("/api/store/current")
    def current_store(account: RequiredAccount) -> dict[str, Any]:
        return success(store.current_store(account.store_id))

    @app.post("/api/qrcodes")
    def create_qrcode(payload: CreateQrRequest, account: RequiredAccount) -> dict[str, Any]:
        return success(
            qr_payload(
                store.create_qrcode(account.store_id, payload.selling_point_ids),
                payload.frontend_base_url,
            )
        )

    @app.get("/api/qrcodes/{qr_id}")
    def get_qrcode(
        qr_id: str,
        account: RequiredAccount,
        frontend_base_url: str = "https://www.ticlaw.cloud",
    ) -> dict[str, Any]:
        record = store.get_qrcode(qr_id)
        if record is None or record.store_id != account.store_id:
            raise HTTPException(status_code=404, detail="二维码不存在")
        return success(qr_payload(record, frontend_base_url))

    @app.post("/api/qrcodes/{qr_id}/visits")
    def create_visit(qr_id: str) -> dict[str, Any]:
        visit = store.create_visit(qr_id)
        if visit is None:
            raise HTTPException(
                status_code=404, detail="这个评价二维码已过期，请联系前台重新生成。"
            )
        return success(visit_payload(visit))

    @app.get("/api/visits/{visit_id}")
    def get_visit(visit_id: str) -> dict[str, Any]:
        visit = store.get_visit(visit_id)
        if visit is None:
            raise HTTPException(status_code=404, detail="访问记录不存在")
        return success(visit_payload(visit))

    @app.post("/api/visits/{visit_id}/copy")
    def copy_review(visit_id: str, payload: CopyRequest) -> dict[str, Any]:
        visit = store.mark_copied(visit_id, payload.review_id)
        if visit is None:
            raise HTTPException(status_code=400, detail="评价候选不存在")
        return success(visit_payload(visit))

    @app.get("/api/stats/summary")
    def stats_summary(account: RequiredAccount) -> dict[str, Any]:
        return success(store.summary(account.store_id))

    return app


def _create_unconfigured_app(message: str) -> FastAPI:
    app = FastAPI(title="commentMate MVP0 API")

    @app.on_event("startup")
    def fail_unconfigured_startup() -> None:
        raise RuntimeError(message)

    return app


try:
    app = create_app()
except ValueError as exc:
    app = _create_unconfigured_app(str(exc))
