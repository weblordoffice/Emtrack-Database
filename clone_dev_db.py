"""Read-only schema & lookup cloner: copies EmTrack4 SQL structure + lookup data into a local Dev DB (EmTrackDB_Dev).

NEVER writes to or modifies the source database (uses strictly SELECT queries on source).
"""

from __future__ import annotations

import argparse
import os
import sys
import urllib.parse
from pathlib import Path
from typing import Any

import pymssql
import sqlalchemy as sa
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

from otrecodrive.database.AzureSQLServer import AzureSQL, _parse_server_and_port

REPO_DIR = Path(__file__).resolve().parent

# Transactional / log / staging-history tables start empty in EmTrackDB_Dev for clean migration testing.
TRANSACTIONAL_OR_LOG_TABLES = {
    "ApiLogs",
    "BroadcastMessages",
    "CustomerLocMappingPSToEMT",
    "EventData",
    "Inspection",
    "InspectionDataRequests",
    "InspectionDataRequests_Temp",
    "InspectionStatus",
    "Inspection_Temp",
    "Location",
    "LocationHistory",
    "MasterDataRequests",
    "ParentAccount",
    "ParentAccountEMTVOMapping",
    "ParentAccountHistory",
    "Rim",
    "RimHistory",
    "Rim_Temp",
    "TempDataTable",
    "Tire",
    "TireEvents",
    "TireEvents_Temp",
    "TireHistory",
    "Tire_Inspect",
    "Tire_Temp",
    "UserActions",
    "UserFavoriteReports",
    "UserPreferences",
    "UserProfile",
    "Vehicle",
    "VehicleEvents",
    "VehicleEvents_Temp",
    "VehicleHistory",
    "Vehicle_Inspect",
    "Vehicle_Temp",
}


def _quote_ident(name: str) -> str:
    return "[" + str(name).replace("]", "]]") + "]"


def _format_sql_type(type_name: str, max_length: int, precision: int, scale: int) -> str:
    t = type_name.lower()
    if t in ("nvarchar", "nchar"):
        if max_length == -1:
            return f"{t}(MAX)"
        return f"{t}({max_length // 2})"
    if t in ("varchar", "char", "varbinary", "binary"):
        if max_length == -1:
            return f"{t}(MAX)"
        return f"{t}({max_length})"
    if t in ("decimal", "numeric"):
        return f"{t}({precision},{scale})"
    if t == "datetime2":
        return f"datetime2({scale})"
    if t in ("time", "datetimeoffset"):
        return f"{t}({scale})"
    return t


def _topo_sort_tables(tables: list[str], fk_edges: list[tuple[str, str]]) -> list[str]:
    """Order tables so referenced parent tables come before child tables."""
    table_set = set(tables)
    deps: dict[str, set[str]] = {t: set() for t in tables}
    for child, parent in fk_edges:
        if child in table_set and parent in table_set and child != parent:
            deps[child].add(parent)

    ordered: list[str] = []
    remaining = set(tables)
    while remaining:
        ready = sorted(t for t in remaining if not (deps[t] & remaining))
        if not ready:
            ordered.extend(sorted(remaining))
            break
        ordered.extend(ready)
        remaining -= set(ready)
    return ordered


def _connect_pymssql_autocommit(server: str, user: str, password: str, database: str = "master"):
    host, port = _parse_server_and_port(server, 1433)
    return pymssql.connect(
        server=host,
        port=port,
        user=user,
        password=password,
        database=database,
        autocommit=True,
        login_timeout=10,
        timeout=60,
    )


def _create_sqlalchemy_engine(server: str, user: str, password: str, database: str):
    host, port = _parse_server_and_port(server, 1433)
    url = URL.create(
        "mssql+pymssql",
        username=user,
        password=password,
        host=host,
        port=port,
        database=database,
    )
    return create_engine(url, pool_pre_ping=True)


def fetch_source_metadata(src_engine) -> dict[str, Any]:
    """Strictly read-only query of dbo tables, columns, identities, PKs, defaults, and FKs."""
    with src_engine.connect() as conn:
        tables = [
            r[0]
            for r in conn.execute(
                text("SELECT name FROM sys.tables WHERE SCHEMA_NAME(schema_id) = 'dbo' ORDER BY name")
            ).fetchall()
        ]

        cols_rows = conn.execute(
            text(
                """
                SELECT
                    t.name AS table_name,
                    c.column_id,
                    c.name AS column_name,
                    tp.name AS type_name,
                    c.max_length,
                    c.precision,
                    c.scale,
                    c.is_nullable,
                    c.is_identity,
                    CAST(ISNULL(ic.seed_value, 1) AS BIGINT) AS seed_value,
                    CAST(ISNULL(ic.increment_value, 1) AS BIGINT) AS increment_value,
                    dc.name AS default_name,
                    dc.definition AS default_def
                FROM sys.tables t
                JOIN sys.columns c ON t.object_id = c.object_id
                JOIN sys.types tp ON c.user_type_id = tp.user_type_id
                LEFT JOIN sys.identity_columns ic ON c.object_id = ic.object_id AND c.column_id = ic.column_id
                LEFT JOIN sys.default_constraints dc ON c.default_object_id = dc.object_id
                WHERE SCHEMA_NAME(t.schema_id) = 'dbo'
                ORDER BY t.name, c.column_id
                """
            )
        ).fetchall()

        pk_rows = conn.execute(
            text(
                """
                SELECT
                    t.name AS table_name,
                    kc.name AS pk_name,
                    c.name AS column_name,
                    ic.key_ordinal
                FROM sys.tables t
                JOIN sys.key_constraints kc ON t.object_id = kc.parent_object_id AND kc.type = 'PK'
                JOIN sys.index_columns ic ON kc.parent_object_id = ic.object_id AND kc.unique_index_id = ic.index_id
                JOIN sys.columns c ON ic.object_id = c.object_id AND ic.column_id = c.column_id
                WHERE SCHEMA_NAME(t.schema_id) = 'dbo'
                ORDER BY t.name, ic.key_ordinal
                """
            )
        ).fetchall()

        fk_rows = conn.execute(
            text(
                """
                SELECT
                    fk.name AS fk_name,
                    OBJECT_NAME(fk.parent_object_id) AS child_tbl,
                    COL_NAME(fkc.parent_object_id, fkc.parent_column_id) AS child_col,
                    OBJECT_NAME(fk.referenced_object_id) AS ref_tbl,
                    COL_NAME(fkc.referenced_object_id, fkc.referenced_column_id) AS ref_col,
                    fkc.constraint_column_id
                FROM sys.foreign_keys fk
                JOIN sys.foreign_key_columns fkc ON fk.object_id = fkc.constraint_object_id
                WHERE SCHEMA_NAME(fk.schema_id) = 'dbo'
                ORDER BY fk.name, fkc.constraint_column_id
                """
            )
        ).fetchall()

    columns_by_table: dict[str, list[dict[str, Any]]] = {t: [] for t in tables}
    for r in cols_rows:
        columns_by_table[r[0]].append(
            {
                "column_id": int(r[1]),
                "name": r[2],
                "type_name": r[3],
                "max_length": int(r[4]),
                "precision": int(r[5]),
                "scale": int(r[6]),
                "is_nullable": bool(r[7]),
                "is_identity": bool(r[8]),
                "seed_value": int(r[9]),
                "increment_value": int(r[10]),
                "default_name": r[11],
                "default_def": r[12],
            }
        )

    pks_by_table: dict[str, tuple[str, list[str]]] = {}
    for tbl, pk_name, col_name, _ord in pk_rows:
        if tbl not in pks_by_table:
            pks_by_table[tbl] = (pk_name, [])
        pks_by_table[tbl][1].append(col_name)

    fks_by_name: dict[str, dict[str, Any]] = {}
    for fk_name, child_tbl, child_col, ref_tbl, ref_col, _ord in fk_rows:
        entry = fks_by_name.setdefault(
            fk_name,
            {
                "name": fk_name,
                "child_tbl": child_tbl,
                "ref_tbl": ref_tbl,
                "child_cols": [],
                "ref_cols": [],
            },
        )
        entry["child_cols"].append(child_col)
        entry["ref_cols"].append(ref_col)

    return {
        "tables": tables,
        "columns": columns_by_table,
        "pks": pks_by_table,
        "fks": list(fks_by_name.values()),
    }


def _build_create_table_sql(
    table: str,
    cols: list[dict[str, Any]],
    pk_info: tuple[str, list[str]] | None,
) -> str:
    col_lines: list[str] = []
    for c in cols:
        sql_type = _format_sql_type(c["type_name"], c["max_length"], c["precision"], c["scale"])
        parts = [f"    {_quote_ident(c['name'])} {sql_type}"]
        if c["is_identity"]:
            seed = c["seed_value"] if c["seed_value"] >= 1 else 1
            inc = c["increment_value"] if c["increment_value"] >= 1 else 1
            parts.append(f"IDENTITY({seed},{inc})")
        parts.append("NULL" if c["is_nullable"] else "NOT NULL")
        if c["default_def"]:
            parts.append(f"DEFAULT {c['default_def']}")
        col_lines.append(" ".join(parts))

    if pk_info:
        pk_name, pk_cols = pk_info
        pk_cols_sql = ", ".join(_quote_ident(col) for col in pk_cols)
        col_lines.append(f"    CONSTRAINT {_quote_ident(pk_name)} PRIMARY KEY ({pk_cols_sql})")

    body = ",\n".join(col_lines)
    return f"CREATE TABLE [dbo].{_quote_ident(table)} (\n{body}\n)"


def clone_database(
    *,
    src_server: str,
    src_user: str,
    src_pwd: str,
    src_db: str,
    dst_server: str,
    dst_user: str,
    dst_pwd: str,
    dst_db: str = "EmTrackDB_Dev",
    recreate: bool = False,
    skip_lookup_data: bool = False,
) -> dict[str, Any]:
    print(f"[1/4] Reading schema (read-only) from {src_server} / {src_db} ...")
    src_az = AzureSQL(src_server, src_user, src_pwd, src_db, connection_mode="auto")
    src_eng = src_az.get_connection()
    meta = fetch_source_metadata(src_eng)
    tables = meta["tables"]
    print(f"      Found {len(tables)} dbo tables and {len(meta['fks'])} foreign keys.")

    print(f"[2/4] Ensuring target database '{dst_db}' on {dst_server} ...")
    master_conn = _connect_pymssql_autocommit(dst_server, dst_user, dst_pwd, "master")
    try:
        cur = master_conn.cursor()
        cur.execute("SELECT DB_ID(%s)", (dst_db,))
        exists = cur.fetchone()[0] is not None
        if exists and recreate:
            print(f"      Dropping existing '{dst_db}' (--recreate)...")
            cur.execute(f"ALTER DATABASE {_quote_ident(dst_db)} SET SINGLE_USER WITH ROLLBACK IMMEDIATE")
            cur.execute(f"DROP DATABASE {_quote_ident(dst_db)}")
            exists = False
        if not exists:
            cur.execute(f"CREATE DATABASE {_quote_ident(dst_db)}")
            print(f"      Created database '{dst_db}'.")
        else:
            print(f"      Database '{dst_db}' already exists.")
    finally:
        master_conn.close()

    dst_eng = _create_sqlalchemy_engine(dst_server, dst_user, dst_pwd, dst_db)

    print(f"[3/4] Creating tables in '{dst_db}' ...")
    created_count = 0
    with dst_eng.begin() as dconn:
        for tbl in tables:
            already = dconn.execute(
                text("SELECT OBJECT_ID(:obj, 'U')"),
                {"obj": f"dbo.{tbl}"},
            ).scalar()
            if already is not None:
                continue
            ddl = _build_create_table_sql(tbl, meta["columns"][tbl], meta["pks"].get(tbl))
            dconn.execute(text(ddl))
            created_count += 1
    print(f"      Created {created_count} new tables (total {len(tables)} ready).")

    copied_rows: dict[str, int] = {}
    if not skip_lookup_data:
        fk_edges = [(fk["child_tbl"], fk["ref_tbl"]) for fk in meta["fks"]]
        ordered_tables = _topo_sort_tables(tables, fk_edges)
        lookup_tables = [t for t in ordered_tables if t not in TRANSACTIONAL_OR_LOG_TABLES]
        print(f"[4/4] Copying {len(lookup_tables)} Lookup / Reference tables ...")

        for tbl in lookup_tables:
            with dst_eng.connect() as chk:
                existing_cnt = int(chk.execute(text(f"SELECT COUNT(*) FROM [dbo].{_quote_ident(tbl)}")).scalar() or 0)
            if existing_cnt > 0:
                copied_rows[tbl] = existing_cnt
                continue

            cols = meta["columns"][tbl]
            col_names = [c["name"] for c in cols]
            has_identity = any(c["is_identity"] for c in cols)
            col_select = ", ".join(_quote_ident(c) for c in col_names)

            with src_eng.connect() as sconn:
                rows = sconn.execute(text(f"SELECT {col_select} FROM [dbo].{_quote_ident(tbl)}")).fetchall()

            if not rows:
                copied_rows[tbl] = 0
                continue

            params_cols = ", ".join(f":p{i}" for i in range(len(col_names)))
            insert_sql = f"INSERT INTO [dbo].{_quote_ident(tbl)} ({col_select}) VALUES ({params_cols})"

            with dst_eng.begin() as dconn:
                if has_identity:
                    dconn.execute(text(f"SET IDENTITY_INSERT [dbo].{_quote_ident(tbl)} ON"))
                batch: list[dict[str, Any]] = []
                for row in rows:
                    batch.append({f"p{i}": row[i] for i in range(len(col_names))})
                    if len(batch) >= 1000:
                        dconn.execute(text(insert_sql), batch)
                        batch.clear()
                if batch:
                    dconn.execute(text(insert_sql), batch)
                if has_identity:
                    dconn.execute(text(f"SET IDENTITY_INSERT [dbo].{_quote_ident(tbl)} OFF"))

            copied_rows[tbl] = len(rows)
            print(f"      + {tbl}: {len(rows)} rows")

    # Apply foreign keys cleanly where not yet present
    fk_added = 0
    with dst_eng.begin() as dconn:
        for fk in meta["fks"]:
            chk_fk = dconn.execute(
                text("SELECT OBJECT_ID(:obj, 'F')"),
                {"obj": f"dbo.{fk['name']}"},
            ).scalar()
            if chk_fk is not None:
                continue
            ccols = ", ".join(_quote_ident(c) for c in fk["child_cols"])
            rcols = ", ".join(_quote_ident(c) for c in fk["ref_cols"])
            try:
                dconn.execute(
                    text(
                        f"ALTER TABLE [dbo].{_quote_ident(fk['child_tbl'])} "
                        f"WITH NOCHECK ADD CONSTRAINT {_quote_ident(fk['name'])} "
                        f"FOREIGN KEY ({ccols}) REFERENCES [dbo].{_quote_ident(fk['ref_tbl'])} ({rcols})"
                    )
                )
                fk_added += 1
            except Exception as exc:
                print(f"      ! Skipped FK {fk['name']}: {exc}")

    print(f"Done! Database '{dst_db}' is ready on {dst_server} ({len(tables)} tables, {fk_added} new FKs).")
    return {
        "target_server": dst_server,
        "target_db": dst_db,
        "table_count": len(tables),
        "created_tables": created_count,
        "copied_lookup_tables": copied_rows,
        "fks_added": fk_added,
    }


def _load_azure_txt_defaults() -> tuple[str, str, str, str]:
    cfg = REPO_DIR / "Azure.txt"
    if not cfg.exists():
        return "", "", "", ""
    parts = [p.strip() for p in cfg.read_text(encoding="utf-8").strip().split(",", 3)]
    if len(parts) == 4:
        return parts[0], parts[1], parts[2], parts[3]
    return "", "", "", ""


def main(argv: list[str] | None = None) -> int:
    def_srv, def_usr, def_pwd, def_db = _load_azure_txt_defaults()
    parser = argparse.ArgumentParser(description="Clone EmTrack SQL schema & lookups to a local Dev DB (read-only on source).")
    parser.add_argument("--src-server", default=def_srv)
    parser.add_argument("--src-user", default=def_usr)
    parser.add_argument("--src-pwd", default=def_pwd)
    parser.add_argument("--src-db", default=def_db)
    parser.add_argument("--dst-server", default=os.environ.get("EMTRACK_DEV_SERVER", "localhost,1433"))
    parser.add_argument("--dst-user", default=os.environ.get("EMTRACK_DEV_USER", "sa"))
    parser.add_argument("--dst-pwd", default=os.environ.get("EMTRACK_DEV_PWD", "EmTrackDev@2026"))
    parser.add_argument("--dst-db", default=os.environ.get("EMTRACK_DEV_DB", "EmTrackDB_Dev"))
    parser.add_argument("--recreate", action="store_true", help="Drop and recreate target DB from scratch.")
    parser.add_argument("--skip-lookup-data", action="store_true", help="Create empty schema only without lookup rows.")
    args = parser.parse_args(argv)

    if not all([args.src_server, args.src_user, args.src_pwd, args.src_db]):
        print("ERROR: Source SQL credentials missing (provide --src-* or Azure.txt).", file=sys.stderr)
        return 1

    clone_database(
        src_server=args.src_server,
        src_user=args.src_user,
        src_pwd=args.src_pwd,
        src_db=args.src_db,
        dst_server=args.dst_server,
        dst_user=args.dst_user,
        dst_pwd=args.dst_pwd,
        dst_db=args.dst_db,
        recreate=args.recreate,
        skip_lookup_data=args.skip_lookup_data,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
