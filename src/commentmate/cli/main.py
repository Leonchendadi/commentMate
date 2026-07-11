"""Production operations commands for commentMate."""

from __future__ import annotations

import argparse
import getpass
import os
from pathlib import Path

from commentmate.core.mvp0 import DEFAULT_STORE_ID
from commentmate.services.mvp0_store import Mvp0Store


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
    args = parser.parse_args()
    if not args.database_url:
        parser.error("set COMMENTMATE_DATABASE_URL or pass --database-url")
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
