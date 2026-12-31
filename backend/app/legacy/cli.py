"""vms-import: legacy MySQL dump + image folder -> new schema. Idempotent; all-or-nothing; reconciled."""

import argparse
import hashlib
import re
import shutil
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.legacy.importer import clear_transactions, import_all
from app.legacy.report import ReconciliationError, Report
from app.legacy.source import open_source


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def target_engine(url: str) -> Engine:
    # hide_parameters: a failing statement's traceback must not print names and ID numbers
    return create_engine(url, hide_parameters=True)


def copy_media(copies: list[tuple[Path, str]], media_dir: Path) -> int:
    copied = 0
    for src, key in copies:
        dst = media_dir / key
        # An existing file only counts if it is this image: after a rehearsal DB reset the same key can belong
        # to a different person, and a stale file must never stay attached to the new row.
        if not dst.exists() or _sha256(dst) != _sha256(src):
            dst.parent.mkdir(parents=True, exist_ok=True)
            tmp = dst.with_suffix(".part")
            shutil.copyfile(src, tmp)
            tmp.replace(dst)  # atomic: a crash never leaves a half-written image under its final name
            copied += 1
    return copied


def remove_media(keys: list[str], media_dir: Path) -> int:
    removed = 0
    for key in keys:
        path = media_dir / key
        if path.is_file():
            path.unlink()
            removed += 1
    return removed


def run_import(
    src: Engine, db: Session, media_src: Path | None, media_dir: Path, dry_run: bool = False, clear: bool = False
) -> Report:
    report = Report()
    try:
        old_keys = clear_transactions(db) if clear else []
        ctx = import_all(src, db, report, media_src)
        report.check()
    except Exception:
        db.rollback()
        raise
    if dry_run:
        db.rollback()
        return report
    db.commit()
    # Files after the commit: rows without a file are fixed by a rerun; files without rows can't happen.
    copy_media(ctx.copies, media_dir)
    # The cleared rows' photos: only once their rows are gone for good, and never a file a new row now uses.
    remove_media(sorted(set(old_keys) - {key for _, key in ctx.copies}), media_dir)
    return report


@contextmanager
def legacy_source(args: argparse.Namespace, own_url: str) -> Iterator[Engine]:
    if not args.source_schema:
        with open_source(args.dump, args.mysql_url) as engine:
            yield engine
        return
    if not re.fullmatch(r"[a-z_][a-z0-9_]*", args.source_schema):
        raise SystemExit(f"--source-schema: not a plain schema name: {args.source_schema!r}")
    engine = create_engine(
        own_url, hide_parameters=True, connect_args={"options": f"-csearch_path={args.source_schema}"}
    )
    try:
        with engine.connect() as c:
            if not c.execute(text("SELECT to_regclass('tbl_visitor')")).scalar():
                raise SystemExit(f"--source-schema: no legacy tables in schema {args.source_schema!r}")
        yield engine
    finally:
        engine.dispose()


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="vms-import", description=__doc__)
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument("--dump", type=Path, help="legacy mysqldump file (loaded into a throwaway mysql:5.7)")
    source.add_argument("--mysql-url", help="an existing legacy MySQL, e.g. mysql+pymysql://user:pw@host/db")
    source.add_argument(
        "--source-schema", help="the legacy tables copied into this schema of our own database (app.legacy.to_pg)"
    )
    p.add_argument("--media", type=Path, help="legacy public/images/visitor folder")
    p.add_argument("--report-dir", type=Path)
    p.add_argument("--dry-run", action="store_true", help="import, report, then roll back; copy no files")
    p.add_argument(
        "--clear-transactions",
        action="store_true",
        help="first empty visitors, visits, attendance, photos, audit log and companies (same transaction)",
    )
    args = p.parse_args(argv)

    settings = get_settings()
    report_dir = args.report_dir or settings.media_dir / "import-reports" / datetime.now().strftime("%Y%m%d-%H%M%S")
    target = target_engine(settings.migration_database_url)
    try:
        with legacy_source(args, settings.migration_database_url) as src, Session(target) as db:
            report = run_import(src, db, args.media, settings.media_dir, args.dry_run, args.clear_transactions)
    except ReconciliationError as e:
        print(f"import rolled back: {e}", file=sys.stderr)
        return 1
    finally:
        target.dispose()
    report.write(report_dir)
    print((report_dir / "summary.md").read_text(encoding="utf-8"))
    print(f"{'DRY RUN (rolled back). ' if args.dry_run else ''}report: {report_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
