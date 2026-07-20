"""Production operations commands for commentMate."""

from __future__ import annotations

import argparse
import getpass
import json
import os
from pathlib import Path

from commentmate.core.mvp0 import DEFAULT_STORE_ID
from commentmate.materials.sources.meituan import parse_meituan_markdown
from commentmate.materials.store import MaterialReport, MaterialStore
from commentmate.runtime_env import load_runtime_env
from commentmate.services.material_review import (
    MaterialReviewService,
    OpenAIReviewSuggester,
    ReviewSuggestion,
)
from commentmate.services.mvp0_store import Mvp0Store
from commentmate.services.review_edit import ReviewEditService
from commentmate.utils.trip_reviews import fetch_trip_reviews


def _add_source_command(
    sub: argparse._SubParsersAction[argparse.ArgumentParser],
    name: str,
    *,
    path: bool = False,
) -> None:
    command = sub.add_parser(name)
    command.add_argument("source", type=Path if path else str)
    command.add_argument("--hotel", required=True)


def _print_report(report: MaterialReport) -> None:
    print(json.dumps(report.__dict__, ensure_ascii=False, indent=2))


def _print_review_suggestion(suggestion: ReviewSuggestion) -> None:
    print(f"建议正文: {suggestion.body}")
    print(f"建议卖点: {', '.join(suggestion.selling_point_ids)}")
    print(f"建议语气: {suggestion.tone}")


def _edit_review_suggestion(suggestion: ReviewSuggestion) -> ReviewSuggestion:
    body = input(f"正文[{suggestion.body}]: ").strip() or suggestion.body
    selling_points = input(
        f"卖点IDs，逗号分隔[{', '.join(suggestion.selling_point_ids)}]: "
    ).strip()
    tone = input(f"语气[{suggestion.tone}]: ").strip() or suggestion.tone
    if selling_points:
        selling_point_ids = [item.strip() for item in selling_points.split(",") if item.strip()]
    else:
        selling_point_ids = suggestion.selling_point_ids
    return ReviewSuggestion(body=body, selling_point_ids=selling_point_ids, tone=tone)


def _run_material_review(
    database_url: str,
    limit: int,
    *,
    openai_api_key: str | None = None,
    openai_model: str | None = None,
    openai_base_url: str | None = None,
) -> None:
    suggester = OpenAIReviewSuggester(
        api_key=openai_api_key,
        model=openai_model,
        base_url=openai_base_url,
    )
    review_service = MaterialReviewService(database_url, suggester=suggester)
    materials = review_service.list_pending_materials(limit=limit)
    if not materials:
        print("没有待审核的 pending_rewrite 素材。")
        return
    for index, material in enumerate(materials, start=1):
        header = (
            f"\n[{index}/{len(materials)}] {material.id} "
            f"({material.source_platform}/{material.source_hotel})"
        )
        print(header)
        print(material.body)
        suggestion = review_service.build_suggestion(material)
        _print_review_suggestion(suggestion)
        final_suggestion: ReviewSuggestion | None = None
        deleted = False
        while True:
            action = input("选择操作 [1=接受 2=修改后接受 3=跳过 4=删除明显差评]: ").strip()
            if action == "1":
                final_suggestion = suggestion
                break
            if action == "2":
                final_suggestion = _edit_review_suggestion(suggestion)
                break
            if action == "3":
                final_suggestion = None
                break
            if action == "4":
                review_service.delete_pending_material(material.id)
                deleted = True
                break
            print("无效输入，请输入 1、2、3 或 4。")
        if deleted:
            print(f"已删除 {material.id}")
            continue
        if final_suggestion is None:
            print(f"已跳过 {material.id}")
            continue
        published = review_service.publish_review(material.id, final_suggestion)
        print(f"已发布 {published.id}")


def main() -> None:
    load_runtime_env()
    parser = argparse.ArgumentParser(prog="commentmate")
    parser.add_argument("--database-url", default=os.environ.get("COMMENTMATE_DATABASE_URL"))
    sub = parser.add_subparsers(dest="command", required=True)
    rename = sub.add_parser("rename-store")
    rename.add_argument("name")
    password = sub.add_parser("reset-password")
    password.add_argument("--phone", default="13800001111")
    password.add_argument("--password-file", type=Path)
    export = sub.add_parser("export-stats")
    export.add_argument("output", type=Path)
    sub.add_parser("clear-trial-events")
    materials = sub.add_parser("materials")
    material_sub = materials.add_subparsers(dest="materials_command", required=True)
    _add_source_command(material_sub, "trip-preview")
    _add_source_command(material_sub, "trip-import")
    _add_source_command(material_sub, "meituan-preview", path=True)
    _add_source_command(material_sub, "meituan-import", path=True)
    material_sub.add_parser("stats")
    export_materials = material_sub.add_parser("export")
    export_materials.add_argument("output", type=Path)
    export_materials.add_argument("--limit", type=int, required=True)
    recover_materials = material_sub.add_parser("recover-export")
    recover_materials.add_argument("input", type=Path)
    review_materials = material_sub.add_parser("review")
    review_materials.add_argument("--limit", type=int, default=10)
    review_materials.add_argument("--openai-api-key")
    review_materials.add_argument("--openai-model")
    review_materials.add_argument("--openai-base-url")
    reviews_parser = sub.add_parser("reviews")
    review_sub = reviews_parser.add_subparsers(dest="reviews_command", required=True)
    export_reviews = review_sub.add_parser("export-edit")
    export_reviews.add_argument("output", type=Path)
    export_reviews.add_argument("--store", required=True)
    import_reviews = review_sub.add_parser("import-edit")
    import_reviews.add_argument("input", type=Path)
    import_reviews.add_argument("--store", required=True)
    import_reviews.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if not args.database_url:
        parser.error("set COMMENTMATE_DATABASE_URL or pass --database-url")
    if args.command == "materials":
        material_store = MaterialStore(args.database_url)
        command = args.materials_command
        if command.startswith("trip-"):
            reviews = fetch_trip_reviews(str(args.source), max_reviews=10)
            candidates = [review.content for review in reviews]
            if command.endswith("preview"):
                report = material_store.preview(candidates)
            else:
                report = material_store.import_candidates(
                    candidates,
                    source_platform="trip",
                    source_hotel=args.hotel,
                    source_reference=str(args.source),
                )
            _print_report(report)
        elif command.startswith("meituan-"):
            markdown = args.source.read_text(encoding="utf-8")
            parsed = parse_meituan_markdown(markdown)
            if command.endswith("preview"):
                report = material_store.preview(parsed.candidates)
            else:
                report = material_store.import_candidates(
                    parsed.candidates,
                    source_platform="meituan",
                    source_hotel=args.hotel,
                    source_reference=str(args.source),
                    parser_rejection_counts=parsed.rejection_counts,
                )
            _print_report(report)
        elif command == "stats":
            print(json.dumps(material_store.stats(), ensure_ascii=False, indent=2))
        elif command == "export":
            exported_count = material_store.export_pending(args.output, limit=args.limit)
            print(json.dumps({"exported_count": exported_count}))
        elif command == "recover-export":
            recovered_count = material_store.recover_export(args.input)
            print(json.dumps({"recovered_count": recovered_count}))
        elif command == "review":
            _run_material_review(
                args.database_url,
                min(args.limit, 10),
                openai_api_key=args.openai_api_key,
                openai_model=args.openai_model,
                openai_base_url=args.openai_base_url,
            )
        return
    if args.command == "reviews":
        review_edit_service = ReviewEditService(args.database_url)
        if args.reviews_command == "export-edit":
            export_report = review_edit_service.export_reviews(args.store, args.output)
            print(json.dumps(export_report.__dict__, ensure_ascii=False))
        else:
            import_report = review_edit_service.import_reviews(
                args.store,
                args.input,
                dry_run=args.dry_run,
            )
            print(json.dumps(import_report.__dict__, ensure_ascii=False))
        return
    store = Mvp0Store(args.database_url)
    if args.command == "rename-store":
        store.rename_store(DEFAULT_STORE_ID, args.name)
    elif args.command == "reset-password":
        if args.password_file:
            first = args.password_file.read_text(encoding="utf-8").strip()
        else:
            first = getpass.getpass("New password: ")
            second = getpass.getpass("Repeat password: ")
            if first != second:
                parser.error("passwords do not match")
        store.reset_password(args.phone, first)
    elif args.command == "export-stats":
        args.output.write_text(store.export_stats_csv(DEFAULT_STORE_ID), encoding="utf-8-sig")
    elif args.command == "clear-trial-events":
        confirmation = input("Type CLEAR to delete trial events: ")
        if confirmation != "CLEAR":
            parser.error("cancelled")
        store.clear_trial_events(DEFAULT_STORE_ID)
