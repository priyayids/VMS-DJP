"""Legacy MySQL tables -> a schema in PostgreSQL, so the importer can run on a server without MySQL.

Built on the office PC from the old server's dump; the update loads the result with pg_restore and runs
`vms-import --source-schema legacy`. Values keep the Python types the MySQL driver returns (the importer's
transforms see the same data), so importing from either source gives the same rows.

    uv run python -m app.legacy.to_pg --dump old.sql --pg-url postgresql+psycopg://... [--schema legacy]
"""

import argparse
import sys
from pathlib import Path

from sqlalchemy import Column, Engine, MetaData, String, Table, Text, create_engine, select, text
from sqlalchemy.types import Enum, TypeEngine

from app.legacy.source import open_source

BATCH = 1000


def _generic(t: TypeEngine) -> TypeEngine:
    if isinstance(t, Enum):
        return String(255)  # a PostgreSQL enum needs a type name; the importer reads the text
    try:
        g = t.as_generic()
    except NotImplementedError:
        return Text()
    if getattr(g, "collation", None):
        g.collation = None  # type: ignore[attr-defined]  # MySQL names (utf8mb4_unicode_ci); matching is done in Python
    return g


def copy_to_schema(src: Engine, dst: Engine, schema: str = "legacy") -> dict[str, int]:
    """Replaces `schema` in dst with a copy of every table in src. Returns rows per table."""
    meta = MetaData()
    meta.reflect(src)
    out = MetaData(schema=schema)
    for t in meta.sorted_tables:
        Table(
            t.name,
            out,
            *(Column(c.name, _generic(c.type), primary_key=c.primary_key, autoincrement=False) for c in t.columns),
        )
    counts: dict[str, int] = {}
    with src.connect() as s, dst.begin() as d:
        d.execute(text(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE'))
        d.execute(text(f'CREATE SCHEMA "{schema}"'))
        out.create_all(d)
        for t in meta.sorted_tables:
            target = out.tables[f"{schema}.{t.name}"]
            n = 0
            result = s.execution_options(stream_results=True).execute(select(t))
            while batch := [dict(r) for r in result.mappings().fetchmany(BATCH)]:
                d.execute(target.insert(), batch)
                n += len(batch)
            counts[t.name] = n
    return counts


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m app.legacy.to_pg", description=__doc__)
    p.add_argument("--dump", type=Path, required=True, help="legacy mysqldump file (loaded into a throwaway mysql:5.7)")
    p.add_argument("--pg-url", required=True, help="PostgreSQL to write the schema into")
    p.add_argument("--schema", default="legacy")
    args = p.parse_args(argv)
    dst = create_engine(args.pg_url, hide_parameters=True)
    try:
        with open_source(dump=args.dump) as src:
            counts = copy_to_schema(src, dst, args.schema)
    finally:
        dst.dispose()
    for name, n in counts.items():
        print(f"{name:40} {n:>8}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
