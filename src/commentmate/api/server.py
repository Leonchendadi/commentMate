"""FastAPI application for commentMate MVP0."""

from __future__ import annotations

from io import BytesIO
from typing import Any

import qrcode  # type: ignore[import-untyped]
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from commentmate.core.mvp0 import DEFAULT_STORE_NAME, selling_point_names
from commentmate.services.mvp0_store import Mvp0Store, QrRecord, VisitRecord

app = FastAPI(title="commentMate MVP0 API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

store = Mvp0Store()


class CreateQrRequest(BaseModel):
    selling_point_ids: list[str] = Field(default_factory=list, alias="sellingPointIds")
    frontend_base_url: str = Field("http://localhost:3000", alias="frontendBaseUrl")


class CopyRequest(BaseModel):
    review_id: str = Field(alias="reviewId")


def success(data: Any) -> dict[str, Any]:
    return {"success": True, "data": data}


def qrcode_data_url(value: str) -> str:
    import base64

    image = qrcode.make(value)
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def qr_payload(record: QrRecord, frontend_base_url: str) -> dict[str, Any]:
    customer_url = f"{frontend_base_url.rstrip('/')}/customer/{record.id}"
    return {
        "id": record.id,
        "storeName": DEFAULT_STORE_NAME,
        "sellingPointIds": record.selling_point_ids,
        "sellingPointNames": selling_point_names(record.selling_point_ids),
        "createdAt": record.created_at,
        "customerUrl": customer_url,
        "qrCodeDataUrl": qrcode_data_url(customer_url),
        "frontdeskScript": "您对这次入住满意的话，可以扫码选一条评价复制，写起来会快很多。",
    }


def visit_payload(visit: VisitRecord) -> dict[str, Any]:
    qr_record = store.get_qrcode(visit.qr_id)
    if qr_record is None:
        raise HTTPException(status_code=404, detail="二维码不存在")
    return {
        "id": visit.id,
        "qrId": visit.qr_id,
        "storeName": DEFAULT_STORE_NAME,
        "sellingPointNames": selling_point_names(qr_record.selling_point_ids),
        "candidates": store.review_payloads(visit.candidate_ids),
        "copiedReviewId": visit.copied_review_id,
        "copiedAt": visit.copied_at,
    }


@app.get("/api/health")
def health() -> dict[str, Any]:
    return success({"status": "ok"})


@app.get("/api/store/current")
def current_store() -> dict[str, Any]:
    return success(store.current_store())


@app.post("/api/qrcodes")
def create_qrcode(payload: CreateQrRequest) -> dict[str, Any]:
    record = store.create_qrcode(payload.selling_point_ids)
    return success(qr_payload(record, payload.frontend_base_url))


@app.get("/api/qrcodes/{qr_id}")
def get_qrcode(qr_id: str, frontend_base_url: str = "http://localhost:3000") -> dict[str, Any]:
    record = store.get_qrcode(qr_id)
    if record is None:
        raise HTTPException(status_code=404, detail="二维码不存在")
    return success(qr_payload(record, frontend_base_url))


@app.post("/api/qrcodes/{qr_id}/visits")
def create_visit(qr_id: str) -> dict[str, Any]:
    visit = store.create_visit(qr_id)
    if visit is None:
        raise HTTPException(status_code=404, detail="这个评价二维码已过期，请联系前台重新生成。")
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
def stats_summary() -> dict[str, Any]:
    return success(store.summary())
