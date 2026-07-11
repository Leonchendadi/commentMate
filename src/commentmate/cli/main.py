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
from commentmate.services.mvp0_store import Mvp0Store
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


def main() -> None:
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
