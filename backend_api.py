"""FastAPI backend wrapping EmTrack Access (.mdb) -> CSV / SQLite / Azure SQL."""

from __future__ import annotations

import io
import os
import re
import shutil
import sqlite3
import subprocess
import threading
import uuid
import zipfile
from pathlib import Path
from typing import Any

import pandas as pd
import pyodbc
from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from otrecodrive.database.AzureSQLServer import AzureSQL

BASE_DIR = Path(__file__).resolve().parent
DATABASES_DIR = BASE_DIR / "Databases"
TABLES_DIR = BASE_DIR / "Tables"
EXPORTS_DIR = BASE_DIR / "Tables" / "_zips"
WEB_BUILD_DIR = BASE_DIR / "emtrack_flutter" / "build" / "web"
SAMPLE_MDB_PATH = BASE_DIR / "emtrack_flutter" / "MW May 5.25.mdb"
ACCESS_DRIVER = "{Microsoft Access Driver (*.mdb, *.accdb)}"

DATABASES_DIR.mkdir(parents=True, exist_ok=True)
TABLES_DIR.mkdir(parents=True, exist_ok=True)
EXPORTS_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="EmTrack Migration Backend", version="1.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class _MdbSession:
    def __init__(self, session_id: str, file_name: str, file_path: Path):
        self.session_id = session_id
        self.file_name = file_name
        self.file_path = file_path
        self.tables: list[dict[str, Any]] = []
        self.backend: str = "pyodbc"


SESSIONS: dict[str, _MdbSession] = {}
JOBS: dict[str, dict[str, Any]] = {}
JOBS_LOCK = threading.Lock()


def _safe_filename(name: str) -> str:
    cleaned = Path(name).name
    return re.sub(r"[^A-Za-z0-9._ ()-]+", "_", cleaned) or "database.mdb"


def _safe_sqlite_path(name: str) -> Path:
    base = _safe_filename(name or "Local.sqlite")
    if not base.lower().endswith((".sqlite", ".db")):
        base += ".sqlite"
    return BASE_DIR / base


def _has_pyodbc_access_driver() -> bool:
    try:
        drivers = [d.lower() for d in pyodbc.drivers()]
        return any("microsoft access driver" in d for d in drivers)
    except Exception:
        return False


def _has_mdbtools() -> bool:
    return shutil.which("mdb-tables") is not None and shutil.which("mdb-export") is not None


def _connect_mdb(path: Path) -> pyodbc.Connection:
    return pyodbc.connect(f"DRIVER={ACCESS_DRIVER};DBQ={path}")


def _read_df_from_pyodbc_conn(
    conn: pyodbc.Connection, table: str, columns: list[str] | None = None
) -> pd.DataFrame:
    if columns:
        cols_sql = ", ".join(f"[{c}]" for c in columns)
        query = f"SELECT {cols_sql} FROM [{table}]"
    else:
        query = f"SELECT * FROM [{table}]"
    cursor = conn.cursor()
    cursor.execute(query)
    if cursor.description is None:
        return pd.DataFrame()
    col_names = [desc[0] for desc in cursor.description]
    rows = cursor.fetchall()
    return pd.DataFrame.from_records([tuple(r) for r in rows], columns=col_names)


def _read_mdb_dataframe(path: Path, table: str, columns: list[str] | None = None) -> pd.DataFrame:
    if _has_pyodbc_access_driver():
        conn = _connect_mdb(path)
        try:
            return _read_df_from_pyodbc_conn(conn, table, columns)
        finally:
            conn.close()

    if _has_mdbtools():
        res = subprocess.run(["mdb-export", str(path), table], capture_output=True, check=True)
        try:
            text = res.stdout.decode("utf-8")
        except UnicodeDecodeError:
            text = res.stdout.decode("latin-1")
        df = pd.read_csv(io.StringIO(text))
        if columns:
            valid = [c for c in columns if c in df.columns]
            if valid:
                df = df[valid]
        return df

    raise RuntimeError("No Access driver available.")


def _inspect_mdb(path: Path) -> tuple[str, list[dict[str, Any]]]:
    if _has_pyodbc_access_driver():
        conn = _connect_mdb(path)
        try:
            cursor = conn.cursor()
            names = [row.table_name for row in cursor.tables(tableType="TABLE,VIEW").fetchall()]
            tables: list[dict[str, Any]] = []
            for name in names:
                try:
                    row = cursor.execute(f"SELECT COUNT(*) FROM [{name}]").fetchone()
                    count = int(row[0]) if row else 0
                except Exception:
                    count = -1
                tables.append({"name": name, "rows": count})
            return "pyodbc", tables
        finally:
            conn.close()

    if _has_mdbtools():
        res = subprocess.run(["mdb-tables", "-1", str(path)], capture_output=True, text=True, check=True)
        names = [line.strip() for line in res.stdout.splitlines() if line.strip()]
        tables = []
        for name in names:
            try:
                cnt_res = subprocess.run(["mdb-count", str(path), name], capture_output=True, text=True, check=True)
                count = int(cnt_res.stdout.strip())
            except Exception:
                count = -1
            tables.append({"name": name, "rows": count})
        return "mdbtools", tables

    raise RuntimeError(
        "No Access driver available. Install Microsoft Access Database Engine (64-bit) on Windows "
        "or mdbtools on Linux."
    )


def _open_session_from_path(path: Path) -> _MdbSession:
    for existing in SESSIONS.values():
        if existing.file_path.resolve() == path.resolve():
            return existing
    backend, tables = _inspect_mdb(path)
    sid = uuid.uuid4().hex[:12]
    session = _MdbSession(sid, path.name, path)
    session.backend = backend
    session.tables = tables
    SESSIONS[sid] = session
    return session


def _get_session(session_id: str) -> _MdbSession:
    session = SESSIONS.get(session_id)
    if session is None or not session.file_path.exists():
        raise HTTPException(status_code=404, detail="Database session not found. Please upload/open an .mdb file first.")
    return session


def _df_to_json_rows(df: pd.DataFrame, limit: int | None = None) -> tuple[list[str], list[list[str]], int]:
    total = len(df)
    sliced = df.head(limit) if (limit is not None and limit > 0) else df
    columns = [str(c) for c in sliced.columns]
    rows: list[list[str]] = []
    for row in sliced.itertuples(index=False, name=None):
        rows.append(["" if pd.isna(val) else str(val) for val in row])
    return columns, rows, total


def _create_job(kind: str, total: int, message: str) -> str:
    job_id = uuid.uuid4().hex[:12]
    with JOBS_LOCK:
        JOBS[job_id] = {
            "job_id": job_id,
            "kind": kind,
            "status": "running",
            "current": 0,
            "total": max(total, 1),
            "message": message,
            "result": None,
            "error": None,
        }
    return job_id


def _update_job(job_id: str, **fields: Any) -> None:
    with JOBS_LOCK:
        if job_id in JOBS:
            JOBS[job_id].update(fields)


def _run_export_zip_sync(session: _MdbSession, chosen: list[str], job_id: str | None = None) -> dict[str, Any]:
    stem = Path(session.file_name).stem.lower().replace(" ", "_")
    zip_name = f"{re.sub(r'[^A-Za-z0-9._-]+', '_', stem)}_csv_export.zip"
    zip_path = EXPORTS_DIR / zip_name

    exported_files: list[dict[str, Any]] = []
    failed: list[dict[str, str]] = []
    use_pyodbc = _has_pyodbc_access_driver()
    conn = _connect_mdb(session.file_path) if use_pyodbc else None

    try:
        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            total = len(chosen)
            for idx, table in enumerate(chosen, start=1):
                if job_id:
                    _update_job(job_id, current=idx - 1, total=total, message=f"Exporting {idx}/{total}: {table}")
                try:
                    if conn is not None:
                        df = _read_df_from_pyodbc_conn(conn, table)
                    else:
                        df = _read_mdb_dataframe(session.file_path, table)
                    csv_name = f"{stem}_{table.lower()}".replace(" ", "_") + ".csv"
                    csv_name = re.sub(r"[^A-Za-z0-9._-]+", "_", csv_name)
                    csv_text = df.to_csv(index=False)
                    (TABLES_DIR / csv_name).write_text(csv_text, encoding="utf-8")
                    zf.writestr(csv_name, csv_text.encode("utf-8"))
                    exported_files.append({"table": table, "csv_file": csv_name, "rows": len(df)})
                except Exception as exc:
                    failed.append({"table": table, "error": str(exc)})
    finally:
        if conn is not None:
            conn.close()

    zip_size = zip_path.stat().st_size if zip_path.exists() else 0
    return {
        "exported_count": len(exported_files),
        "failed_count": len(failed),
        "zip_file": zip_name,
        "zip_size_bytes": zip_size,
        "download_url": f"/api/mdb/download-zip?file={zip_name}",
        "tables": exported_files,
        "failed": failed,
    }


def _run_add_to_sqlite_sync(
    session: _MdbSession, chosen: list[str], database_name: str, job_id: str | None = None
) -> dict[str, Any]:
    sqlite_path = _safe_sqlite_path(database_name)
    use_pyodbc = _has_pyodbc_access_driver()
    conn = _connect_mdb(session.file_path) if use_pyodbc else None
    sqlite_conn = sqlite3.connect(sqlite_path)

    added: list[dict[str, Any]] = []
    failed: list[dict[str, str]] = []
    try:
        total = len(chosen)
        for idx, table in enumerate(chosen, start=1):
            if job_id:
                _update_job(job_id, current=idx - 1, total=total, message=f"Writing {idx}/{total}: {table}")
            try:
                if conn is not None:
                    df = _read_df_from_pyodbc_conn(conn, table)
                else:
                    df = _read_mdb_dataframe(session.file_path, table)
                df.to_sql(table, sqlite_conn, if_exists="replace", index=False)
                added.append({"table": table, "rows": len(df)})
            except Exception as exc:
                failed.append({"table": table, "error": str(exc)})
        sqlite_conn.commit()
    finally:
        sqlite_conn.close()
        if conn is not None:
            conn.close()

    size_bytes = sqlite_path.stat().st_size if sqlite_path.exists() else 0
    return {
        "database": sqlite_path.name,
        "size_bytes": size_bytes,
        "added_count": len(added),
        "failed_count": len(failed),
        "tables": added,
        "failed": failed,
        "download_url": f"/api/sqlite/download?name={sqlite_path.name}",
    }


def _load_server_azure_credentials() -> tuple[str, str, str, str]:
    """Load company Azure SQL credentials from environment variables or Azure.txt."""
    server = os.environ.get("AZURE_SQL_SERVER", "").strip()
    user = os.environ.get("AZURE_SQL_USER", "").strip()
    password = os.environ.get("AZURE_SQL_PASSWORD", "").strip()
    database = os.environ.get("AZURE_SQL_DATABASE", "").strip()

    azure_txt = BASE_DIR / "Azure.txt"
    if (not server or not database or not user or not password) and azure_txt.exists():
        parts = [p.strip() for p in azure_txt.read_text(encoding="utf-8").strip().split(",")]
        if len(parts) >= 4:
            server = server or parts[0]
            user = user or parts[1]
            password = password or parts[2]
            database = database or parts[3]

    return server, user, password, database


def _run_azure_upload_sync(req: "AzureUploadRequest", job_id: str | None = None) -> dict[str, Any]:
    srv_server, srv_user, srv_password, srv_database = _load_server_azure_credentials()
    server = req.server.strip() or srv_server
    user = req.user.strip() or srv_user
    password = req.password.strip() or srv_password
    database = req.database.strip() or srv_database

    if not server or not database or not user or not password:
        raise HTTPException(
            status_code=400,
            detail="Cloud database connection is not configured on the server yet. Please contact your administrator.",
        )

    sqlite_path = _safe_sqlite_path(req.sqlite_name)
    if not sqlite_path.exists():
        if req.session_id and req.session_id in SESSIONS:
            session = SESSIONS[req.session_id]
            chosen = [t["name"] for t in session.tables]
            if job_id:
                _update_job(job_id, message=f"Building {sqlite_path.name} from {session.file_name} first...")
            _run_add_to_sqlite_sync(session, chosen, sqlite_path.name, job_id=job_id)
        else:
            raise HTTPException(
                status_code=404,
                detail=f"{sqlite_path.name} not found. Click 'Add file(s) to Database' first.",
            )

    if job_id:
        _update_job(job_id, message=f"Connecting to {server}.database.windows.net/{database}...")
    azure = AzureSQL(server, user, password, database)
    azure.setup()

    with sqlite3.connect(sqlite_path) as local_conn:
        tables = [r[0] for r in local_conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
        uploaded: list[dict[str, Any]] = []
        failed: list[dict[str, str]] = []
        total = max(len(tables), 1)
        for idx, table in enumerate(tables, start=1):
            if job_id:
                _update_job(job_id, current=idx - 1, total=total, message=f"Uploading {idx}/{total}: {table}")
            try:
                df = pd.read_sql(f"SELECT * FROM [{table}]", local_conn)
                if not df.empty:
                    azure.add_df_to_table(df, table)
                uploaded.append({"table": table, "rows": len(df)})
            except Exception as exc:
                failed.append({"table": table, "error": str(exc)})

    return {
        "server": server,
        "database": database,
        "sqlite_name": sqlite_path.name,
        "uploaded_count": len(uploaded),
        "failed_count": len(failed),
        "tables": uploaded,
        "failed": failed,
    }


class TablesRequest(BaseModel):
    session_id: str
    tables: list[str] = []
    database_name: str = "Local.sqlite"


class AzureUploadRequest(BaseModel):
    server: str = ""
    database: str = ""
    user: str = ""
    password: str = ""
    sqlite_name: str = "Local.sqlite"
    session_id: str | None = None


class CollectRequest(BaseModel):
    session_id: str


@app.get("/api/health")
def health():
    return {
        "ok": True,
        "pyodbc_access": _has_pyodbc_access_driver(),
        "mdbtools": _has_mdbtools(),
        "sample_mdb_available": SAMPLE_MDB_PATH.exists(),
    }


@app.get("/api/azure/status")
def azure_status():
    server, user, password, database = _load_server_azure_credentials()
    configured = bool(server and user and password and database)
    return {
        "configured": configured,
        "server": server if configured else "",
        "database": database if configured else "",
    }


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str):
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Job not found.")
        return dict(job)


@app.get("/api/mdb/default")
def open_default_mdb():
    candidates = []
    if SAMPLE_MDB_PATH.exists():
        candidates.append(SAMPLE_MDB_PATH)
    candidates.extend(sorted(DATABASES_DIR.glob("*.mdb")))
    candidates.extend(sorted(DATABASES_DIR.glob("*.accdb")))
    if not candidates:
        return {"available": False}
    try:
        session = _open_session_from_path(candidates[0])
        return {
            "available": True,
            "session_id": session.session_id,
            "file_name": session.file_name,
            "backend": session.backend,
            "tables": session.tables,
        }
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/mdb/upload")
async def upload_mdb(file: UploadFile = File(...)):
    safe_name = _safe_filename(file.filename or "uploaded.mdb")
    if not safe_name.lower().endswith((".mdb", ".accdb")):
        raise HTTPException(status_code=400, detail="Please upload a .mdb or .accdb file.")
    dest = DATABASES_DIR / safe_name
    content = await file.read()
    dest.write_bytes(content)

    for sid in [k for k, v in SESSIONS.items() if v.file_path.resolve() == dest.resolve()]:
        del SESSIONS[sid]

    try:
        session = _open_session_from_path(dest)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to read Access database: {exc}") from exc

    return {
        "session_id": session.session_id,
        "file_name": session.file_name,
        "size_bytes": len(content),
        "backend": session.backend,
        "tables": session.tables,
    }


@app.get("/api/mdb/table")
def get_table(
    session_id: str = Query(...),
    table: str = Query(...),
    limit: int = Query(1000, ge=1, le=20000),
):
    session = _get_session(session_id)
    try:
        df = _read_mdb_dataframe(session.file_path, table)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Could not read table '{table}': {exc}") from exc
    columns, rows, total = _df_to_json_rows(df, limit=limit)
    return {
        "name": table,
        "columns": columns,
        "rows": rows,
        "total_rows": total,
        "truncated": total > len(rows),
    }


@app.get("/api/mdb/download-csv")
def download_csv(
    session_id: str = Query(...),
    table: str = Query(...),
    columns: str = Query(""),
):
    session = _get_session(session_id)
    selected_cols = [c for c in columns.split(",") if c] if columns else None
    try:
        df = _read_mdb_dataframe(session.file_path, table, selected_cols)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Could not export '{table}': {exc}") from exc

    safe_table = re.sub(r"[^A-Za-z0-9._-]+", "_", table)
    csv_bytes = df.to_csv(index=False).encode("utf-8")
    return StreamingResponse(
        io.BytesIO(csv_bytes),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{safe_table}.csv"'},
    )


@app.post("/api/mdb/export-zip/start")
def start_export_zip(req: TablesRequest):
    session = _get_session(req.session_id)
    chosen = req.tables or [t["name"] for t in session.tables]
    if not chosen:
        raise HTTPException(status_code=400, detail="No tables available to export.")

    job_id = _create_job("export_csv", len(chosen), f"Starting CSV export for {len(chosen)} tables...")

    def worker():
        try:
            result = _run_export_zip_sync(session, chosen, job_id=job_id)
            _update_job(
                job_id,
                status="completed",
                current=len(chosen),
                total=len(chosen),
                message=f"Exported {result['exported_count']} CSV files ({result['failed_count']} skipped).",
                result=result,
            )
        except Exception as exc:
            _update_job(job_id, status="failed", error=str(exc), message=f"Export failed: {exc}")

    threading.Thread(target=worker, daemon=True).start()
    return {"job_id": job_id}


@app.post("/api/mdb/export-zip")
def export_zip(req: TablesRequest):
    session = _get_session(req.session_id)
    chosen = req.tables or [t["name"] for t in session.tables]
    if not chosen:
        raise HTTPException(status_code=400, detail="No tables available to export.")
    return _run_export_zip_sync(session, chosen)


@app.get("/api/mdb/download-zip")
def download_zip(file: str = Query(...)):
    safe = _safe_filename(file)
    path = EXPORTS_DIR / safe
    if not path.exists():
        raise HTTPException(status_code=404, detail="Export zip not found.")
    return FileResponse(path, media_type="application/zip", filename=safe)


@app.post("/api/mdb/add-to-sqlite/start")
def start_add_to_sqlite(req: TablesRequest):
    session = _get_session(req.session_id)
    chosen = req.tables or [t["name"] for t in session.tables]
    if not chosen:
        raise HTTPException(status_code=400, detail="No tables specified.")

    job_id = _create_job("sqlite", len(chosen), f"Creating {req.database_name} for {len(chosen)} tables...")

    def worker():
        try:
            result = _run_add_to_sqlite_sync(session, chosen, req.database_name, job_id=job_id)
            _update_job(
                job_id,
                status="completed",
                current=len(chosen),
                total=len(chosen),
                message=f"Added {result['added_count']} tables to {result['database']}.",
                result=result,
            )
        except Exception as exc:
            _update_job(job_id, status="failed", error=str(exc), message=f"SQLite build failed: {exc}")

    threading.Thread(target=worker, daemon=True).start()
    return {"job_id": job_id}


@app.post("/api/mdb/add-to-sqlite")
def add_to_sqlite(req: TablesRequest):
    session = _get_session(req.session_id)
    chosen = req.tables or [t["name"] for t in session.tables]
    if not chosen:
        raise HTTPException(status_code=400, detail="No tables specified.")
    return _run_add_to_sqlite_sync(session, chosen, req.database_name)


@app.get("/api/sqlite/download")
def download_sqlite(name: str = Query("Local.sqlite")):
    sqlite_path = _safe_sqlite_path(name)
    if not sqlite_path.exists():
        raise HTTPException(status_code=404, detail="SQLite file not found.")
    return FileResponse(sqlite_path, media_type="application/octet-stream", filename=sqlite_path.name)


@app.post("/api/pipeline/collect")
def collect_lookup_tables(req: CollectRequest):
    session = _get_session(req.session_id)
    outputs: list[dict[str, Any]] = []
    use_pyodbc = _has_pyodbc_access_driver()
    conn = _connect_mdb(session.file_path) if use_pyodbc else None

    def try_read(name: str) -> pd.DataFrame | None:
        try:
            if conn is not None:
                return _read_df_from_pyodbc_conn(conn, name)
            return _read_mdb_dataframe(session.file_path, name)
        except Exception:
            return None

    try:
        vehman = try_read("VEHMAN")
        vehtype = try_read("VEHTYPE")
        vehdef = try_read("VEHDEF")
        if vehman is not None and vehtype is not None and vehdef is not None:
            df = vehdef[["VManID", "VehMod", "TypeID"]].merge(
                vehman[["VManID", "VehMan"]], on="VManID", how="left"
            ).merge(vehtype[["TypeID", "TypeDesc"]], on="TypeID", how="left")
            df = df[["VehMan", "VehMod", "TypeDesc"]].rename(
                columns={"VehMan": "Manufacturer", "VehMod": "Model", "TypeDesc": "Type"}
            ).drop_duplicates()
            for col in df.columns:
                df[col] = df[col].fillna("").astype(str).str.upper().str.strip()
            cols, rows, _ = _df_to_json_rows(df)
            outputs.append({"name": "VehicleModel", "columns": cols, "rows": rows})

        tireman = try_read("TIREMAN")
        tiresize = try_read("TIRESIZE")
        tires = try_read("Tires")
        if tireman is not None and tiresize is not None and tires is not None:
            df = tires[["TManID", "TSizeID"]].drop_duplicates().merge(
                tireman[["TManID", "TireMan"]], on="TManID", how="left"
            ).merge(tiresize[["TSizeID", "TSize"]], on="TSizeID", how="left")
            df = df[["TSize", "TireMan"]].rename(columns={"TSize": "Size", "TireMan": "Manufacturer"}).drop_duplicates()
            for col in df.columns:
                df[col] = df[col].fillna("").astype(str).str.upper().str.strip()
            cols, rows, _ = _df_to_json_rows(df)
            outputs.append({"name": "TireSize", "columns": cols, "rows": rows})

        single_mappings = [
            ("TireIndCode", "INDCODE", "IndCode"),
            ("RimSize", "RimSize", "RimSize"),
            ("RimManufacturer", "RimMan", "RimMan"),
            ("RimType", "RimType", "RimType"),
            ("RimValveType", "RimValve", "Valve"),
            ("InspectionCasingCond", "CasingCond", "CasingCond"),
            ("InspectionWearCond", "WEARCOND", "WearCond"),
            ("RemovalReason", "RMVCODE", "RmvCode"),
            ("Compound", "COMPOUND", "Compound"),
            ("Plycode", "PLYCODE", "Plycode"),
            ("TireType", "TIRETYPE", "Type"),
        ]
        for out_name, src_table, src_col in single_mappings:
            df_src = try_read(src_table)
            if df_src is not None and src_col in df_src.columns:
                vals = (
                    df_src[[src_col]]
                    .dropna()
                    .astype(str)
                    .apply(lambda s: s.str.strip().str.upper())
                    .drop_duplicates()
                )
                vals = vals[vals[src_col] != ""].sort_values(src_col).rename(columns={src_col: "Value"})
                cols, rows, _ = _df_to_json_rows(vals)
                outputs.append({"name": out_name, "columns": cols, "rows": rows})
    finally:
        if conn is not None:
            conn.close()

    return {"tables": outputs}


@app.post("/api/azure/upload/start")
def start_azure_upload(req: AzureUploadRequest):
    job_id = _create_job("azure", 1, "Preparing Azure SQL upload...")

    def worker():
        try:
            result = _run_azure_upload_sync(req, job_id=job_id)
            _update_job(
                job_id,
                status="completed",
                current=1,
                total=1,
                message=f"Uploaded {result['uploaded_count']} tables to Azure ({result['failed_count']} failed).",
                result=result,
            )
        except HTTPException as exc:
            _update_job(job_id, status="failed", error=str(exc.detail), message=f"Azure upload failed: {exc.detail}")
        except Exception as exc:
            _update_job(job_id, status="failed", error=str(exc), message=f"Azure upload failed: {exc}")

    threading.Thread(target=worker, daemon=True).start()
    return {"job_id": job_id}


@app.post("/api/azure/upload")
def upload_sqlite_to_azure(req: AzureUploadRequest):
    try:
        return _run_azure_upload_sync(req)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Azure connection/upload failed: {exc}") from exc


if WEB_BUILD_DIR.exists():
    app.mount("/", StaticFiles(directory=str(WEB_BUILD_DIR), html=True), name="flutter_web")
