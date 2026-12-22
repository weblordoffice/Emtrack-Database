"""EmTrack 3 (.mdb) -> EmTrack 4 (SQL Server / Azure SQL) schema conversion, audit, migration & SQL verification."""

from __future__ import annotations

import datetime as dt
import math
import re
from pathlib import Path
from typing import Any, Callable

import numpy as np
import pandas as pd
import sqlalchemy as sa
from sqlalchemy import text

from otrecodrive.database.AzureSQLServer import AzureSQL

BASE_DIR = Path(__file__).resolve().parent
MAPPERS_DIR = BASE_DIR / "LookUpMappers"
ASSETS_MAPPERS_DIR = BASE_DIR / "emtrack_flutter" / "assets" / "lookups" / "mappers"
ACTUAL_SCHEMA_PATH = BASE_DIR / "ActualDBSchema.xlsx"
MASTER_LOOKUP_PATH = BASE_DIR / "master_lookup.xlsx"

TARGET_TABLES = [
    "ParentAccount",
    "Location",
    "Vehicle",
    "Tire",
    "Rim",
    "Inspection",
    "VehicleEvents",
    "TireEvents",
]

# Authoritative Excel -> Live SQL column corrections discovered via schema audit.
EXCEL_TO_LIVE_RENAMES: dict[str, dict[str, str]] = {
    "Vehicle": {
        "VehicleManufacturerId": "ManufacturerId",
    },
    "Tire": {
        "TireDispositionId": "DispositionId",
    },
    "Rim": {
        "DispositionName": "DispositionId",
    },
    "Inspection": {
        "CondID": "CasingConditionId",
        "WearCondID": "WearConditionId",
        "RmvCodeID": "RemovalReasonId",
        "DispositionName": "DispositionId",
    },
    "TireEvents": {
        "TireEventName": "EventName",
        "TireDispositionName": "Disposition",
    },
    "VehicleEvents": {
        "VehEventName": "EventName",
    },
}

DEPRECATED_EXCEL_COLS: dict[str, set[str]] = {
    "Inspection": {"Hrs_Beg", "Mi_Beg"},
    "TireEvents": {"VehicleId"},
}

DEFAULT_MILE_TO_KM = 1.609344

_FILE_CACHE: dict[tuple[str, str, int, int], Any] = {}


def _quote_sql_ident(name: str) -> str:
    """Safely bracket-quote a SQL/Access identifier, escaping closing brackets."""
    return "[" + str(name).replace("]", "]]") + "]"


def validate_mdb_path(mdb_path: str) -> Path:
    """Verify source Access database path is an existing .mdb/.accdb file without ODBC injection characters."""
    raw = str(mdb_path or "").strip()
    if not raw or ";" in raw or any(ord(ch) < 32 for ch in raw):
        raise ValueError("Invalid Microsoft Access file path.")
    path = Path(raw).resolve()
    if not path.is_file() or path.suffix.lower() not in (".mdb", ".accdb"):
        raise ValueError(f"Expected an existing .mdb or .accdb file: {path.name}")
    return path


def redact_secrets(text: str, extra_secrets: list[str] | None = None) -> str:
    """Mask connection-string credentials and known secret strings from logs and UI error dialogs."""
    out = str(text or "")
    out = re.sub(r"://([^:/\s@]+):([^@/\s]+)@", "://***:***@", out)
    out = re.sub(r"(?i)(password|pwd|secret)\s*=\s*[^;\s,'\"]+", r"\1=***", out)
    for sec in extra_secrets or []:
        if sec and len(sec) >= 3:
            out = out.replace(sec, "***")
    return out


def _read_csv_cached(path: Path) -> pd.DataFrame:
    st = path.stat()
    key = ("csv", str(path), st.st_mtime_ns, st.st_size)
    cached = _FILE_CACHE.get(key)
    if cached is None:
        cached = pd.read_csv(path, keep_default_na=False)
        _FILE_CACHE[key] = cached
    return cached


def _read_excel_cached(path: Path) -> pd.DataFrame:
    st = path.stat()
    key = ("xlsx", str(path), st.st_mtime_ns, st.st_size)
    cached = _FILE_CACHE.get(key)
    if cached is None:
        cached = pd.read_excel(path)
        _FILE_CACHE[key] = cached
    return cached


def _df_records(df: pd.DataFrame | None) -> list[dict[str, Any]]:
    """Convert DataFrame to record dicts cleanly, deduplicating any repeated JOIN columns."""
    if df is None or df.empty:
        return []
    if df.columns.duplicated().any():
        df = df.loc[:, ~df.columns.duplicated()]
    return df.to_dict("records")


def _clean_str(val: Any) -> str:
    if val is None or (isinstance(val, float) and math.isnan(val)):
        return ""
    if pd.isna(val):
        return ""
    return str(val).replace("'", " ").replace("\t", " ").strip()


def _upper_clean(val: Any) -> str:
    return _clean_str(val).upper()


def _to_float(val: Any, default: float | None = 0.0) -> float | None:
    if val is None or pd.isna(val):
        return default
    try:
        num = float(val)
        return default if not math.isfinite(num) else num
    except Exception:
        return default


def _to_int(val: Any, default: int | None = None) -> int | None:
    if val is None or pd.isna(val):
        return default
    try:
        num = float(val)
        if not math.isfinite(num):
            return default
        return int(round(num))
    except Exception:
        return default


def _to_dt(val: Any, fallback: dt.datetime | None = None) -> dt.datetime | None:
    if val is None or pd.isna(val):
        return fallback
    try:
        ts = pd.to_datetime(val, errors="coerce")
        if pd.isna(ts):
            return fallback
        py_dt = ts.to_pydatetime()
        if py_dt.year < 1900:
            return fallback
        return py_dt.replace(microsecond=0)
    except Exception:
        return fallback


def _miles_to_km(val: Any) -> int | None:
    num = _to_float(val, default=None)
    if num is None:
        return None
    return int(round(num * DEFAULT_MILE_TO_KM))


def _tread_32nds_to_mm(val: Any) -> int | None:
    num = _to_float(val, default=None)
    if num is None:
        return None
    return int(round(num / 32.0 * 25.4))


def _load_mapper_csv(name: str) -> pd.DataFrame:
    candidates = [
        MAPPERS_DIR / name,
        ASSETS_MAPPERS_DIR / name,
    ]
    for path in candidates:
        if path.exists():
            return _read_csv_cached(path)
    return pd.DataFrame()


def _load_master_lookup() -> pd.DataFrame:
    if MASTER_LOOKUP_PATH.exists():
        return _read_excel_cached(MASTER_LOOKUP_PATH)
    return pd.DataFrame()


def _build_master_dict(ml: pd.DataFrame, key_col: str, val_col: str, upper: bool = False) -> dict[Any, Any]:
    out: dict[Any, Any] = {}
    if ml.empty or key_col not in ml.columns or val_col not in ml.columns:
        return out
    for k, v in zip(ml[key_col], ml[val_col]):
        if pd.isna(k) or pd.isna(v):
            continue
        key = _upper_clean(k) if upper else k
        if isinstance(key, float) and key.is_integer():
            key = int(key)
        val = int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and float(v).is_integer() else v
        out[key] = val
    return out


def _single_col_mapper_dict(csv_name: str, src_col: str = "Value", dst_col: str = "Map") -> dict[str, str]:
    df = _load_mapper_csv(csv_name)
    out: dict[str, str] = {}
    if df.empty or src_col not in df.columns or dst_col not in df.columns:
        return out
    for k, v in zip(df[src_col], df[dst_col]):
        ks = _upper_clean(k)
        vs = _clean_str(v)
        if ks and vs:
            out[ks] = vs
    return out


def inspect_sql_schema(azure: AzureSQL, conn: Any | None = None) -> dict[str, Any]:
    """Read actual dbo.* column definitions, constraints, and lookup tables from SQL Server."""
    sql_cols: dict[str, list[dict[str, Any]]] = {}
    table_counts: dict[str, int] = {}
    lookups: dict[str, Any] = {}

    def _run_inspect(active_conn: Any) -> None:
        nonlocal lookups
        col_rows = active_conn.execute(
            text(
                """
                SELECT t.name, c.name, TYPE_NAME(c.system_type_id),
                       CASE
                           WHEN c.max_length = -1 THEN -1
                           WHEN TYPE_NAME(c.system_type_id) IN ('nvarchar', 'nchar') THEN c.max_length / 2
                           WHEN TYPE_NAME(c.system_type_id) IN ('varchar', 'char', 'varbinary', 'binary') THEN c.max_length
                           ELSE NULL
                       END AS max_len,
                       CASE WHEN c.is_nullable = 1 THEN 'YES' ELSE 'NO' END AS is_nullable,
                       CASE WHEN c.default_object_id != 0 THEN 1 ELSE NULL END AS has_def,
                       CAST(c.is_identity AS INT) AS is_id
                FROM sys.columns c
                INNER JOIN sys.tables t ON c.object_id = t.object_id
                WHERE SCHEMA_NAME(t.schema_id) = 'dbo'
                  AND t.name IN (
                      'ParentAccount', 'Location', 'Vehicle', 'Tire', 'Rim',
                      'Inspection', 'TireEvents', 'VehicleEvents', 'UserPreferences'
                  )
                ORDER BY t.name, c.column_id
                """
            )
        ).fetchall()
        for tname, cname, dtype, maxlen, nullable, default, is_id in col_rows:
            sql_cols.setdefault(tname, []).append(
                {
                    "name": cname,
                    "type": dtype,
                    "max_len": maxlen,
                    "nullable": nullable == "YES",
                    "has_default": default is not None,
                    "is_identity": bool(is_id),
                }
            )

        for tbl in TARGET_TABLES:
            if tbl in sql_cols:
                cnt = active_conn.execute(text(f"SELECT COUNT(*) FROM [dbo].{_quote_sql_ident(tbl)}")).scalar()
                table_counts[tbl] = int(cnt or 0)

        def fetch_lookup_rows(query: str) -> list[tuple[Any, ...]]:
            try:
                return list(active_conn.execute(text(query)).fetchall())
            except Exception:
                return []

        lookups = {
            "MarketSegment": {
                _upper_clean(r[1]): int(r[0])
                for r in fetch_lookup_rows("SELECT MarketSegmentId, MarketSegmentName FROM dbo.MarketSegment")
            },
            "OperationType": {
                _upper_clean(r[1]): int(r[0])
                for r in fetch_lookup_rows("SELECT OperationTypeId, OperationTypetName FROM dbo.OperationType")
            },
            "InspectionOrder": [
                int(r[0]) for r in fetch_lookup_rows("SELECT InspectionOrderId FROM dbo.InspectionOrder")
            ],
            "ApplicationType": [
                int(r[0]) for r in fetch_lookup_rows("SELECT ApplicationTypeId FROM dbo.ApplicationType")
            ],
            "Material": [int(r[0]) for r in fetch_lookup_rows("SELECT MaterialId FROM dbo.Material")],
            "SiteSeverityIndex": [
                int(r[0]) for r in fetch_lookup_rows("SELECT SiteSeverityId FROM dbo.SiteSeverityIndex")
            ],
            "VehicleManufacturer": {
                _upper_clean(r[1]): int(r[0])
                for r in fetch_lookup_rows("SELECT ManufacturerId, ManufacturerName FROM dbo.VehicleManufacturer")
            },
            "VehicleType": {
                _upper_clean(r[1]): int(r[0])
                for r in fetch_lookup_rows("SELECT TypeId, TypeName FROM dbo.VehicleType")
            },
            "VehicleModel": [
                (int(r[0]), _upper_clean(r[1]), int(r[2]), int(r[3]))
                for r in fetch_lookup_rows(
                    "SELECT ModelId, ModelName, VehicleTypeID, VehicleManufacturerId FROM dbo.VehicleModel"
                )
                if r[2] is not None and r[3] is not None
            ],
            "TireManufacturer": {
                _upper_clean(r[1]): int(r[0])
                for r in fetch_lookup_rows(
                    "SELECT ManufacturerId, ManufacturerName FROM dbo.TireManufacturer WHERE ActiveFlag = 1"
                )
            },
            "TireSize": [
                (int(r[0]), _upper_clean(r[1]), int(r[2]) if r[2] is not None else None)
                for r in fetch_lookup_rows(
                    "SELECT TireSizeId, TireSizeName, TireManufacturerId FROM dbo.TireSize WHERE ActiveFlag = 1"
                )
            ],
            "TireType": [
                (int(r[0]), _upper_clean(r[1]), int(r[2]) if r[2] is not None else None)
                for r in fetch_lookup_rows(
                    "SELECT TypeId, TypeName, TireManufacturerId FROM dbo.TireType WHERE ActiveFlag = 1"
                )
            ],
            "TirePlyRating": {
                _upper_clean(r[1]): int(r[0])
                for r in fetch_lookup_rows("SELECT RatingId, RatingName FROM dbo.TirePlyRating")
            },
            "TireIndCode": {
                _upper_clean(r[1]): int(r[0])
                for r in fetch_lookup_rows("SELECT CodeId, CodeName FROM dbo.TireIndCode")
            },
            "TireCompound": {
                _upper_clean(r[1]): int(r[0])
                for r in fetch_lookup_rows("SELECT CompoundId, CompoundName FROM dbo.TireCompound")
            },
            "TireDisposition": {
                _upper_clean(r[1]): int(r[0])
                for r in fetch_lookup_rows("SELECT DispositionId, DispositionName FROM dbo.TireDisposition")
            },
            "TireWearCondition": {
                _upper_clean(r[1]): int(r[0])
                for r in fetch_lookup_rows("SELECT WearConditionId, WearConditionName FROM dbo.TireWearCondition")
            },
            "TireCasingCondition": {
                _upper_clean(r[1]): int(r[0])
                for r in fetch_lookup_rows("SELECT CasingConditionId, CasingConditionName FROM dbo.TireCasingCondition")
            },
            "TireRemovalReason": {
                _upper_clean(r[1]): int(r[0])
                for r in fetch_lookup_rows("SELECT ReasonId, ReasonName FROM dbo.TireRemovalReason WHERE ActiveFlag = 1")
            },
            "RimManufacturer": {
                _upper_clean(r[1]): int(r[0])
                for r in fetch_lookup_rows("SELECT ManufacturerId, ManufacturerName FROM dbo.RimManufacturer")
            },
            "RimSize": {
                _upper_clean(r[1]): int(r[0])
                for r in fetch_lookup_rows("SELECT SizeId, SizeName FROM dbo.RimSize")
            },
            "RimType": [
                (int(r[0]), _upper_clean(r[1]), int(r[2]) if r[2] is not None else None)
                for r in fetch_lookup_rows("SELECT TypeId, TypeName, ManufacturerId FROM dbo.RimType")
            ],
            "RimDisposition": {
                _upper_clean(r[1]): int(r[0])
                for r in fetch_lookup_rows("SELECT DispositionId, DispositionName FROM dbo.RimDisposition")
            },
        }

    if conn is not None:
        _run_inspect(conn)
    else:
        if getattr(azure, "data_engine", None) is None:
            azure.setup()
        with azure.data_engine.connect() as local_conn:
            _run_inspect(local_conn)

    return {
        "columns": sql_cols,
        "counts": table_counts,
        "lookups": lookups,
    }


def compute_excel_schema_audit(sql_columns: dict[str, list[dict[str, Any]]]) -> list[dict[str, Any]]:
    """Audit ActualDBSchema.xlsx columns against live SQL dbo.* schema."""
    if not ACTUAL_SCHEMA_PATH.exists():
        return []
    df = _read_excel_cached(ACTUAL_SCHEMA_PATH)
    audit: list[dict[str, Any]] = []
    source_col_pairs = {
        "ParentAccount": "ParentAccount - AcctInfo",
        "Location": "Location - AcctInfo",
        "Vehicle": "Vehicle - AllVeh",
        "Tire": "Tire - AllTire",
        "Rim": "Rim - AllRim",
        "Inspection": "Inspection - AllHistory",
        "TireEvents": "TireEvents - TireHistByVeh",
        "VehicleEvents": "VehicleEvents - VehHours",
    }
    for tbl in TARGET_TABLES:
        live_names = [c["name"] for c in sql_columns.get(tbl, [])]
        live_set = set(live_names)
        excel_raw = [str(v).replace("#", "").replace("(!)", "").strip() for v in df.get(tbl, []) if pd.notna(v)]
        renames = EXCEL_TO_LIVE_RENAMES.get(tbl, {})
        deprecated = DEPRECATED_EXCEL_COLS.get(tbl, set())
        resolved_excel = [renames.get(name, name) for name in excel_raw if name not in deprecated]
        resolved_set = set(resolved_excel)
        drifted = [{"excel": k, "live": v} for k, v in renames.items() if k in set(excel_raw) and v in live_set]
        dropped_legacy = [name for name in excel_raw if name in deprecated]
        missing_in_live = [c for c in resolved_excel if c not in live_set]
        extra_in_live = [c for c in live_names if c not in resolved_set]
        audit.append(
            {
                "table": tbl,
                "mdb_source": source_col_pairs.get(tbl, "").split(" - ")[-1],
                "excel_column_count": len(excel_raw),
                "live_column_count": len(live_names),
                "schema_renames_applied": drifted,
                "deprecated_excel_columns": dropped_legacy,
                "unresolved_excel_columns": missing_in_live,
                "extra_live_columns": extra_in_live,
                "status": "aligned" if not missing_in_live else "needs_review",
            }
        )
    return audit


def _resolve_vehicle_model_map() -> dict[tuple[str, str, str], tuple[str, str, str]]:
    df = _load_mapper_csv("VehicleModel.csv")
    out: dict[tuple[str, str, str], tuple[str, str, str]] = {}
    if df.empty:
        return out
    for r in df.to_dict("records"):
        key = (_upper_clean(r.get("Manufacturer")), _upper_clean(r.get("Model")), _upper_clean(r.get("Type")))
        val = (_clean_str(r.get("New Manufacturer")), _clean_str(r.get("New Model")), _clean_str(r.get("New Type")))
        if key[1] and val[1]:
            out[key] = val
    return out


def _resolve_tire_size_map() -> dict[tuple[str, str], tuple[str, str]]:
    df = _load_mapper_csv("TireSize.csv")
    out: dict[tuple[str, str], tuple[str, str]] = {}
    if df.empty:
        return out
    for r in df.to_dict("records"):
        key = (_upper_clean(r.get("Manufacturer")), _upper_clean(r.get("Size")))
        val = (_clean_str(r.get("New Manufacturer")), _clean_str(r.get("New Size")))
        if key[1] and val[1]:
            out[key] = val
    return out


def _truncate_str(val: str, max_len: int | None) -> str:
    if not val or max_len is None or max_len <= 0:
        return val
    return val[:max_len]


def _sanitize_sql_value(val: Any, meta: dict[str, Any]) -> Any:
    if val is None:
        return None
    if isinstance(val, (float, np.floating)):
        fval = float(val)
        return None if not math.isfinite(fval) else fval
    if isinstance(val, np.integer):
        return int(val)
    if isinstance(val, np.bool_):
        return bool(val)
    if isinstance(val, pd.Timestamp):
        if pd.isna(val):
            return None
        py_dt = val.to_pydatetime()
        return None if py_dt.year < 1900 else py_dt.replace(microsecond=0)
    if isinstance(val, dt.datetime):
        return None if val.year < 1900 else val.replace(microsecond=0)
    if isinstance(val, dt.date):
        return None if val.year < 1900 else val
    try:
        if pd.isna(val):
            return None
    except Exception:
        pass
    if isinstance(val, str):
        return _truncate_str(val, meta.get("max_len"))
    return val


def _fit_records_to_live_columns(
    records: list[dict[str, Any]],
    table_cols: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    col_meta = {c["name"]: c for c in table_cols if not c["is_identity"]}
    fitted: list[dict[str, Any]] = []
    for rec in records:
        row: dict[str, Any] = {}
        for col_name, meta in col_meta.items():
            if col_name not in rec:
                continue
            row[col_name] = _sanitize_sql_value(rec[col_name], meta)
        fitted.append(row)
    return fitted


def convert_mdb_for_sql(
    read_table_fn: Callable[[str], pd.DataFrame | None],
    sql_info: dict[str, Any],
) -> dict[str, Any]:
    """Convert raw EmTrack 3 MDB tables into validated EmTrack 4 SQL records + unmapped diagnostics."""
    now = dt.datetime.now().replace(microsecond=0)
    ml = _load_master_lookup()
    lookups = sql_info["lookups"]

    cutting_map = _build_master_dict(ml, "CuttingId#", "CuttingId")
    loading_map = _build_master_dict(ml, "AverageLoadingReqId#", "AverageLoadingReqId")
    tread_method_map = _build_master_dict(ml, "TreadDepthMethodId#", "TreadDepthMethodId")
    tire_disp_map = _build_master_dict(ml, "TireDispositionId#", "DispositionId", upper=True)
    rim_disp_map = _build_master_dict(ml, "RimDispositionId#", "DispositionId.1", upper=True)
    star_map = _build_master_dict(ml, "StarRatingId#", "StarRatingId", upper=True)
    veh_man_override = _build_master_dict(ml, "VehicleManufacturerId#", "ManufacturerId", upper=True)
    veh_event_map = _build_master_dict(ml, "VehEventName#", "VehEventName", upper=True)
    tire_event_map = _build_master_dict(ml, "TireEventName#", "TireEventName", upper=True)
    tire_disp_name_map = _build_master_dict(ml, "TireDispositionName#", "TireDispositionName", upper=True)

    veh_model_csv = _resolve_vehicle_model_map()
    tire_size_csv = _resolve_tire_size_map()
    tire_type_csv = _single_col_mapper_dict("TireType.csv")
    ply_csv = _single_col_mapper_dict("Plycode.csv")
    ind_csv = _single_col_mapper_dict("TireIndCode.csv")
    compound_csv = _single_col_mapper_dict("Compound.csv")
    rim_man_csv = _single_col_mapper_dict("RimManufacturer.csv")
    rim_size_csv = _single_col_mapper_dict("RimSize.csv")
    rim_type_csv = _single_col_mapper_dict("RimType.csv")
    wear_csv = _single_col_mapper_dict("InspectionWearCond.csv")
    casing_csv = _single_col_mapper_dict("InspectionCasingCond.csv")
    rmv_csv = _single_col_mapper_dict("RemovalReason.csv")

    unmapped: dict[str, set[str]] = {
        "VehicleModel": set(),
        "TireSize": set(),
        "TireType": set(),
        "RimType": set(),
        "RimManufacturer": set(),
        "RimSize": set(),
    }

    df_acct = read_table_fn("AcctInfo")
    df_veh = read_table_fn("AllVeh")
    df_tire = read_table_fn("AllTire")
    df_rim = read_table_fn("AllRim")
    df_hist = read_table_fn("AllHistory")
    df_vehhours = read_table_fn("VehHours")

    # Helper lookup resolvers against SQL reference tables
    vm_list = lookups.get("VehicleModel", [])
    veh_man_ids = lookups.get("VehicleManufacturer", {})
    veh_type_ids = lookups.get("VehicleType", {})
    default_tire_size_id = lookups["TireSize"][0][0] if lookups.get("TireSize") else None
    tire_size_by_key: dict[tuple[str, int | None], int] = {}
    tire_size_any_man: dict[str, int] = {}
    for sid, sname, man_id in lookups.get("TireSize", []):
        tire_size_by_key[(sname, man_id)] = sid
        tire_size_any_man.setdefault(sname, sid)

    tire_type_by_key: dict[tuple[str, int | None], int] = {}
    tire_type_any_man: dict[str, int] = {}
    for tid, tname, man_id in lookups.get("TireType", []):
        tire_type_by_key[(tname, man_id)] = tid
        tire_type_any_man.setdefault(tname, tid)

    rim_type_by_key: dict[tuple[str, int | None], int] = {}
    rim_type_any_man: dict[str, int] = {}
    for tid, tname, man_id in lookups.get("RimType", []):
        rim_type_by_key[(tname, man_id)] = tid
        rim_type_any_man.setdefault(tname, tid)

    # 1. ParentAccount & Location from AcctInfo
    parent_records: list[dict[str, Any]] = []
    location_records: list[dict[str, Any]] = []
    loc_default_rmv: dict[int, float] = {}
    market_other = lookups.get("MarketSegment", {}).get("OTHER") or next(iter(lookups.get("MarketSegment", {}).values()), 1)
    op_other = lookups.get("OperationType", {}).get("OTHER") or next(iter(lookups.get("OperationType", {}).values()), 1)
    insp_order_default = 3 if 3 in lookups.get("InspectionOrder", [3]) else (lookups["InspectionOrder"][0] if lookups.get("InspectionOrder") else 3)

    if df_acct is not None and not df_acct.empty:
        seen_parents: set[tuple[int, str]] = set()
        for r in df_acct.to_dict("records"):
            acct_name = _clean_str(r.get("AcctName"))
            if not acct_name or acct_name.lower() == "dave s gold mine" or acct_name.lower() == "dave's gold mine":
                continue
            acct_id = _to_int(r.get("AcctID"), 0) or 0
            parent_acct_id = _to_int(r.get("ParentAcctID"), acct_id) or acct_id
            parent_name = _clean_str(r.get("ParentAcctName")) or acct_name
            created_dt = _to_dt(r.get("CreateDt"), now) or now
            updated_dt = _to_dt(r.get("ModDt"), now) or now

            pkey = (parent_acct_id, parent_name.upper())
            if pkey not in seen_parents:
                seen_parents.add(pkey)
                parent_records.append(
                    {
                        "_legacy_acct_id": parent_acct_id,
                        "_legacy_location_id": acct_id,
                        "AccountName": parent_name,
                        "AccountAddressLine1": _clean_str(r.get("AcctAdd1")),
                        "AccountAddressLine2": _clean_str(r.get("AcctAdd2")),
                        "City": _clean_str(r.get("AcctCity")),
                        "State": _clean_str(r.get("AcctState")),
                        "ZipCode": _clean_str(r.get("AcctZip")),
                        "Country": _clean_str(r.get("AcctCountry")),
                        "PhoneNumber": _clean_str(r.get("AcctPh")),
                        "EmailAddress": _clean_str(r.get("AcctEmail")),
                        "CreatedBy": "CADMIN",
                        "CreatedDate": created_dt,
                        "UpdatedBy": "CADMIN",
                        "UpdatedDate": updated_dt,
                        "Shared": 0,
                        "IsActive": 1,
                    }
                )

            def_rmv_32 = _to_float(r.get("DefRmvNS"), 0.0) or 0.0
            def_rmv_mm = round(def_rmv_32 / 32.0 * 25.4, 2)
            loc_default_rmv[acct_id] = def_rmv_mm
            raw_loading = _to_int(r.get("LoadingID"))
            raw_cutting = _to_int(r.get("CuttingID"))
            raw_td_method = _to_int(r.get("NSUsage"))
            speed_raw = _to_int(r.get("SpeedID"))

            location_records.append(
                {
                    "_legacy_location_id": acct_id,
                    "_legacy_parent_acct_id": parent_acct_id,
                    "LocationName": acct_name,
                    "AddressLine1": _clean_str(r.get("AcctAdd1")),
                    "AddressLine2": _clean_str(r.get("AcctAdd2")),
                    "Country": _clean_str(r.get("AcctCountry")),
                    "Currency": _clean_str(r.get("CurrencySymbol")) or "USD",
                    "State": _clean_str(r.get("AcctState")),
                    "City": _clean_str(r.get("AcctCity")),
                    "ZipCode": _clean_str(r.get("AcctZip")),
                    "PhoneNumber": _clean_str(r.get("AcctPh")),
                    "EmailAddress": _clean_str(r.get("AcctEmail")),
                    "Fax": _clean_str(r.get("AcctFax")),
                    "ContactPerson": _clean_str(r.get("Contact")),
                    "MarketSegmentId": market_other,
                    "OperationTypeId": op_other,
                    "AverageLoadingReqId": loading_map.get(raw_loading, 1),
                    "SpeedId": speed_raw if (speed_raw is not None and speed_raw > 0) else None,
                    "CuttingId": cutting_map.get(raw_cutting),
                    "NoOfTreadDepthReadings": _to_int(r.get("NSReadings"), 1) or 1,
                    "TreadDepthMethodId": tread_method_map.get(raw_td_method, 1),
                    "DefaultRemovalTreadDepth": def_rmv_mm,
                    "InspectionOrderId": insp_order_default,
                    "ApplicationTypeId": 24 if 24 in lookups.get("ApplicationType", [24]) else None,
                    "Material": 40 if 40 in lookups.get("Material", [40]) else None,
                    "SiteSeverityIndex": 6 if 6 in lookups.get("SiteSeverityIndex", [6]) else None,
                    "IsActive": 1,
                    "CreatedBy": "CADMIN",
                    "CreatedDate": created_dt,
                    "UpdatedBy": "CADMIN",
                    "UpdatedDate": updated_dt,
                }
            )

    # Determine MileageType across vehicles
    miles_vals = {_to_float(v, 0.0) for v in (df_veh["Dist_Read"] if df_veh is not None and "Dist_Read" in df_veh.columns else [0])}
    hours_vals = {_to_float(v, 0.0) for v in (df_veh["Hrs_Read"] if df_veh is not None and "Hrs_Read" in df_veh.columns else [0])}
    if miles_vals == {0.0}:
        mileage_type = "Hours"
    elif hours_vals == {0.0}:
        mileage_type = "Distance"
    else:
        mileage_type = "Both"

    # Build quick VehicleModel index (model_upper -> [(model_id, type_id, man_id)])
    vm_by_key: dict[tuple[str, str], tuple[int, int, int]] = {}
    vm_by_model: dict[str, tuple[int, int, int]] = {}
    for mid, mname, tid, man_id in vm_list:
        vm_by_key[(mname, man_id)] = (mid, tid, man_id)
        vm_by_model.setdefault(mname, (mid, tid, man_id))

    # 2. Vehicle from AllVeh
    vehicle_records: list[dict[str, Any]] = []
    vehicle_skipped: list[dict[str, str]] = []
    veh_user_id_by_legacy_id: dict[int, str] = {}
    if df_veh is not None and not df_veh.empty:
        for r in df_veh.to_dict("records"):
            veh_id = _to_int(r.get("VehID"), 0) or 0
            acct_id = _to_int(r.get("AcctID"), 0) or 0
            veh_num = _clean_str(r.get("VehUserID")) or f"VEH-{veh_id}"
            veh_user_id_by_legacy_id[veh_id] = veh_num

            raw_man = _upper_clean(r.get("VehMan"))
            raw_mod = _upper_clean(r.get("VehMod"))
            raw_type = _upper_clean(r.get("TypeDesc"))
            mapped_man = veh_man_override.get(raw_man, raw_man)

            csv_match = veh_model_csv.get((_upper_clean(mapped_man), raw_mod, raw_type)) or veh_model_csv.get((raw_man, raw_mod, raw_type))
            target_man_name = _upper_clean(csv_match[0]) if csv_match else _upper_clean(mapped_man)
            target_mod_name = _upper_clean(csv_match[1]) if csv_match else raw_mod
            target_type_name = _upper_clean(csv_match[2]) if csv_match else raw_type

            man_id = veh_man_ids.get(target_man_name)
            vm_hit = None
            if man_id is not None and (target_mod_name, man_id) in vm_by_key:
                vm_hit = vm_by_key[(target_mod_name, man_id)]
            elif target_mod_name in vm_by_model:
                vm_hit = vm_by_model[target_mod_name]

            if vm_hit is not None:
                model_id, type_id, resolved_man_id = vm_hit
            else:
                model_id = None
                type_id = veh_type_ids.get(target_type_name)
                resolved_man_id = man_id

            raw_tsize = _upper_clean(r.get("TSize"))
            tsize_id = tire_size_any_man.get(raw_tsize) or default_tire_size_id

            if resolved_man_id is None or model_id is None or type_id is None or tsize_id is None:
                unmapped["VehicleModel"].add(f"{raw_man} | {raw_mod} | {raw_type}")
                vehicle_skipped.append(
                    {
                        "legacy_id": str(veh_id),
                        "label": veh_num,
                        "reason": f"Unresolved model ({raw_man}/{raw_mod}/{raw_type})",
                    }
                )
                continue

            vehicle_records.append(
                {
                    "_legacy_vehicle_id": veh_id,
                    "_legacy_location_id": acct_id,
                    "VehicleNumber": veh_num,
                    "MileageType": mileage_type,
                    "CurrentMiles": _miles_to_km(r.get("Dist_Read")) or 0,
                    "CurrentHours": _to_float(r.get("Hrs_Read"), 0.0),
                    "ManufacturerId": resolved_man_id,
                    "TypeId": type_id,
                    "ModelId": model_id,
                    "TireSizeId": tsize_id,
                    "AreaOfOperation": _clean_str(r.get("Location")),
                    "Modifications": _clean_str(r.get("Modifications")),
                    "AverageLoadingReqId": loading_map.get(_to_int(r.get("LoadingID"))),
                    "SpeedId": _to_int(r.get("SpeedID")) if (_to_int(r.get("SpeedID"), -1) or -1) > 0 else None,
                    "CuttingId": cutting_map.get(_to_int(r.get("CuttingID"))),
                    "RemovalTread": loc_default_rmv.get(acct_id, 0.0),
                    "HasMultipleTireSizes": 0,
                    "IsActive": 1,
                    "CreatedBy": "CADMIN",
                    "CreatedDate": now,
                    "UpdatedBy": "CADMIN",
                    "UpdatedDate": now,
                }
            )

    # 3. Tire from AllTire
    tire_records: list[dict[str, Any]] = []
    tire_skipped: list[dict[str, str]] = []
    tire_financials_by_id: dict[int, dict[str, Any]] = {}
    if df_tire is not None and not df_tire.empty:
        for r in _df_records(df_tire):
            tire_id = _to_int(r.get("TireID"), 0) or 0
            acct_id = _to_int(r.get("AcctID"), 0) or 0
            serial = _clean_str(r.get("SerialNo"))
            veh_id = _to_int(r.get("VehID"))
            if veh_id == 0:
                veh_id = None

            raw_man = _upper_clean(r.get("TireMan"))
            raw_size = _upper_clean(r.get("TSize"))
            raw_type = _upper_clean(r.get("Type"))
            ts_hit = tire_size_csv.get((raw_man, raw_size))
            tgt_man_name = _upper_clean(ts_hit[0]) if ts_hit and ts_hit[0] else raw_man
            tgt_size_name = _upper_clean(ts_hit[1]) if ts_hit and ts_hit[1] else raw_size

            man_id = lookups.get("TireManufacturer", {}).get(tgt_man_name) or lookups.get("TireManufacturer", {}).get(raw_man)
            size_id = tire_size_by_key.get((tgt_size_name, man_id)) or tire_size_any_man.get(tgt_size_name) or tire_size_any_man.get(raw_size)

            mapped_type = _upper_clean(tire_type_csv.get(raw_type, raw_type))
            type_id = tire_type_by_key.get((mapped_type, man_id)) or tire_type_any_man.get(mapped_type) or tire_type_any_man.get(raw_type)

            if not serial or man_id is None or size_id is None or type_id is None:
                if size_id is None and raw_size:
                    unmapped["TireSize"].add(f"{raw_man} | {raw_size}")
                if type_id is None and raw_type:
                    unmapped["TireType"].add(raw_type)
                tire_skipped.append(
                    {
                        "legacy_id": str(tire_id),
                        "label": serial or f"Tire-{tire_id}",
                        "reason": f"Missing required lookup (man={man_id}, size={size_id}, type={type_id})",
                    }
                )
                continue

            raw_disp = _upper_clean(r.get("Disposition"))
            disp_id = tire_disp_map.get(raw_disp) or lookups.get("TireDisposition", {}).get(raw_disp) or 8
            tire_status_id = 5 if disp_id == 3 else 7

            ply_raw = _upper_clean(r.get("Ply"))
            ply_mapped = _upper_clean(ply_csv.get(ply_raw, ply_raw))
            ply_id = lookups.get("TirePlyRating", {}).get(ply_mapped)
            star_id = star_map.get(ply_raw)

            ind_raw = _upper_clean(r.get("IndCode"))
            ind_mapped = _upper_clean(ind_csv.get(ind_raw, ind_raw))
            ind_id = lookups.get("TireIndCode", {}).get(ind_mapped)

            comp_raw = _upper_clean(r.get("CompCust"))
            comp_mapped = _upper_clean(compound_csv.get(comp_raw, comp_raw))
            comp_id = lookups.get("TireCompound", {}).get(comp_mapped)

            p_cost = _to_float(r.get("Cost_New"), 0.0) or 0.0
            r_cost = _to_float(r.get("Cost_Repair"), 0.0) or 0.0
            ret_cost = _to_float(r.get("Cost_Retread"), 0.0) or 0.0
            adj_cost = _to_float(r.get("Cost_Adjust"), 0.0) or 0.0
            net_cost = _to_float(r.get("Cost_Total"), 0.0) or 0.0
            sold_amt = _to_float(r.get("Cost_Sold"), 0.0) or 0.0
            fill_cost = _to_float(r.get("Cost_Foam"), 0.0) or 0.0
            casing_val = _to_float(r.get("CasingValue"), 0.0) or 0.0
            ret_cnt = _to_int(r.get("No_Retreads"), 0) or 0
            rep_cnt = _to_int(r.get("No_Repairs"), 0) or 0

            if disp_id in (7, 8) and ret_cnt == 0:
                actual_net = (p_cost + fill_cost + r_cost) - (casing_val + sold_amt)
            elif disp_id in (7, 8):
                actual_net = (ret_cost + fill_cost + r_cost) - (casing_val + sold_amt)
            else:
                actual_net = (p_cost + ret_cost + (fill_cost * (ret_cnt + 1)) + r_cost) - (casing_val + sold_amt + adj_cost)

            tire_financials_by_id[tire_id] = {"cost": actual_net}
            created_dt = _to_dt(r.get("CreateDt"), now) or now
            updated_dt = _to_dt(r.get("ModDt"), now) or now

            tire_records.append(
                {
                    "_legacy_tire_id": tire_id,
                    "_legacy_location_id": acct_id,
                    "_legacy_vehicle_id": veh_id,
                    "TireSerialNo": serial,
                    "BrandNo": _clean_str(r.get("BrandNo")),
                    "RegisteredDate": created_dt.date(),
                    "MileageType": mileage_type,
                    "CurrentMiles": _miles_to_km(r.get("Dist_Current")) or 0,
                    "CurrentHours": _to_float(r.get("Hrs_Current"), 0.0),
                    "DispositionId": disp_id,
                    "TireStatusId": tire_status_id,
                    "IsMountToRim": 0,
                    "WheelPosition": _clean_str(r.get("WheelPos")),
                    "ManufacturerId": man_id,
                    "SizeId": size_id,
                    "StarRatingId": star_id,
                    "TypeId": type_id,
                    "IndCodeId": ind_id,
                    "CompoundId": comp_id,
                    "PlyId": ply_id,
                    "OriginalTread": _tread_32nds_to_mm(r.get("NS_New")),
                    "PurchasedTread": _tread_32nds_to_mm(r.get("NS_Purchase")),
                    "RemoveAt": _tread_32nds_to_mm(r.get("NS_Remove")),
                    "OutsideTread": _tread_32nds_to_mm(r.get("NS_Current2")),
                    "InsideTread": _tread_32nds_to_mm(r.get("NS_Current")),
                    "CurrentTreadDepth": _tread_32nds_to_mm(r.get("NS_Current3")),
                    "CurrentPressure": _to_float(r.get("Pres_Current"), 0.0),
                    "PurchaseCost": p_cost,
                    "RepairCost": r_cost,
                    "RetreadCost": ret_cost,
                    "CostAdjustment": adj_cost,
                    "NetCost": net_cost,
                    "SoldAmount": sold_amt,
                    "FillCost": fill_cost,
                    "CasingValue": casing_val,
                    "RetreadCount": ret_cnt,
                    "RepairCount": rep_cnt,
                    "TotalRetreadCost": ret_cost,
                    "TotalRepairCost": r_cost,
                    "TotalCasingValue": casing_val,
                    "ActualNetCost": actual_net,
                    "PercentageWorn": _to_float(r.get("PercentWorn")),
                    "LotNo": _clean_str(r.get("Lot")),
                    "PONo": _clean_str(r.get("PONumber")),
                    "IsActive": 1,
                    "CreatedBy": "CADMIN",
                    "CreatedDate": created_dt,
                    "UpdatedBy": "CADMIN",
                    "UpdatedDate": updated_dt,
                }
            )

    # 4. Rim from AllRim
    rim_records: list[dict[str, Any]] = []
    rim_skipped: list[dict[str, str]] = []
    if df_rim is not None and not df_rim.empty:
        for r in _df_records(df_rim):
            rim_id = _to_int(r.get("RimID"), 0) or 0
            acct_id = _to_int(r.get("AcctID"), 0) or 0
            serial = _clean_str(r.get("SerialNo"))
            veh_id = _to_int(r.get("VehID"))
            if veh_id == 0:
                veh_id = None

            raw_man = _upper_clean(r.get("RimMan"))
            raw_size = _upper_clean(r.get("RimSize"))
            raw_type = _upper_clean(r.get("RimType"))
            mapped_man = _upper_clean(rim_man_csv.get(raw_man, raw_man))
            mapped_size = _upper_clean(rim_size_csv.get(raw_size, raw_size))
            mapped_type = _upper_clean(rim_type_csv.get(raw_type, raw_type))

            man_id = lookups.get("RimManufacturer", {}).get(mapped_man) or lookups.get("RimManufacturer", {}).get(raw_man)
            size_id = lookups.get("RimSize", {}).get(mapped_size) or lookups.get("RimSize", {}).get(raw_size)
            type_id = rim_type_by_key.get((mapped_type, man_id)) or rim_type_any_man.get(mapped_type) or rim_type_any_man.get(raw_type)

            if not serial or man_id is None or size_id is None or type_id is None:
                if man_id is None and raw_man:
                    unmapped["RimManufacturer"].add(raw_man)
                if size_id is None and raw_size:
                    unmapped["RimSize"].add(raw_size)
                if type_id is None and raw_type:
                    unmapped["RimType"].add(raw_type)
                rim_skipped.append(
                    {
                        "legacy_id": str(rim_id),
                        "label": serial or f"Rim-{rim_id}",
                        "reason": f"Missing Rim lookup (man={man_id}, size={size_id}, type={type_id})",
                    }
                )
                continue

            raw_disp = _upper_clean(r.get("Disposition"))
            disp_id = rim_disp_map.get(raw_disp) or lookups.get("RimDisposition", {}).get(raw_disp) or 1
            if not isinstance(disp_id, int):
                disp_id = 1
            created_dt = _to_dt(r.get("CreateDt"), now) or now
            updated_dt = _to_dt(r.get("ModDt"), now) or now

            rim_records.append(
                {
                    "_legacy_rim_id": rim_id,
                    "_legacy_location_id": acct_id,
                    "_legacy_vehicle_id": veh_id,
                    "RimSerialNo": serial,
                    "BrandNo": _clean_str(r.get("BrandNo")),
                    "RegistrationDate": created_dt.date(),
                    "ManufacturerId": man_id,
                    "SizeId": size_id,
                    "TypeId": type_id,
                    "DispositionId": disp_id,
                    "MileageType": mileage_type,
                    "CurrentMiles": _miles_to_km(r.get("Dist_Current")) or 0,
                    "CurrentHours": _to_float(r.get("Hrs_Current"), 0.0),
                    "PurchaseCost": _to_float(r.get("Cost_New"), 0.0),
                    "RepairCost": _to_float(r.get("Cost_Repair"), 0.0),
                    "RepairCount": _to_int(r.get("No_Repairs"), 0),
                    "CostAdjustment": _to_float(r.get("Cost_Adjust"), 0.0),
                    "SoldAmount": _to_float(r.get("Cost_Sold"), 0.0),
                    "NetCost": _to_float(r.get("Cost_Total"), 0.0),
                    "RimInstallDate": _to_dt(r.get("InstallDate")),
                    "LastChecked": _to_dt(r.get("InspectDate")),
                    "CheckInterval": _to_int(r.get("CheckInterval"), 0),
                    "InspectionIntervalHours": 0,
                    "InspectionIntervalMiles": 0,
                    "IsMountToTire": 0,
                    "WheelPosition": _clean_str(r.get("WheelPos")),
                    "IsActive": 1,
                    "CreatedBy": "CADMIN",
                    "CreatedDate": created_dt,
                    "UpdatedBy": "CADMIN",
                    "UpdatedDate": updated_dt,
                }
            )

    # Read MDB secondary lookup tables (WEARCOND, CasingCond, RMVCODE) for Inspection resolution
    wear_id_to_name: dict[int, str] = {}
    df_wear = read_table_fn("WEARCOND")
    if df_wear is not None and not df_wear.empty and "WearCondID" in df_wear.columns and "WearCond" in df_wear.columns:
        for wid, wname in zip(df_wear["WearCondID"], df_wear["WearCond"]):
            wi = _to_int(wid)
            if wi is not None:
                wear_id_to_name[wi] = _upper_clean(wname)

    casing_id_to_name: dict[int, str] = {}
    df_casing = read_table_fn("CasingCond")
    if df_casing is not None and not df_casing.empty and "CondID" in df_casing.columns and "CasingCond" in df_casing.columns:
        for cid, cname in zip(df_casing["CondID"], df_casing["CasingCond"]):
            ci = _to_int(cid)
            if ci is not None:
                casing_id_to_name[ci] = _upper_clean(cname)

    rmv_id_to_name: dict[int, str] = {}
    df_rmv = read_table_fn("RMVCODE")
    if df_rmv is not None and not df_rmv.empty and "RmvCodeID" in df_rmv.columns and "RmvCode" in df_rmv.columns:
        for rid, rname in zip(df_rmv["RmvCodeID"], df_rmv["RmvCode"]):
            ri = _to_int(rid)
            if ri is not None:
                rmv_id_to_name[ri] = _upper_clean(rname)

    # 5. Inspection & TireEvents from AllHistory
    inspection_records: list[dict[str, Any]] = []
    inspection_skipped: list[dict[str, str]] = []
    tire_event_records: list[dict[str, Any]] = []
    tire_event_skipped: list[dict[str, str]] = []

    if df_hist is not None and not df_hist.empty:
        for r in df_hist.to_dict("records"):
            hist_id = _to_int(r.get("TireHistID"), 0) or 0
            acct_id = _to_int(r.get("AcctID"), 0) or 0
            veh_id = _to_int(r.get("VehID"), 0) or 0
            tire_id = _to_int(r.get("TireID"))
            if tire_id == 0:
                tire_id = None
            rec_date = _to_dt(r.get("RecDate"))
            action = _clean_str(r.get("Action"))

            if rec_date is None or not action or veh_id <= 0:
                inspection_skipped.append(
                    {
                        "legacy_id": str(hist_id),
                        "label": _clean_str(r.get("SerialNo")) or f"Hist-{hist_id}",
                        "reason": "Missing RecDate, Action, or VehID",
                    }
                )
                continue

            wear_name = wear_csv.get(wear_id_to_name.get(_to_int(r.get("WearCondID"), 0) or 0, ""), "")
            wear_id = lookups.get("TireWearCondition", {}).get(_upper_clean(wear_name))

            casing_name = casing_csv.get(casing_id_to_name.get(_to_int(r.get("CasingCondID"), 0) or 0, ""), "")
            casing_id = lookups.get("TireCasingCondition", {}).get(_upper_clean(casing_name))

            rmv_raw = rmv_id_to_name.get(_to_int(r.get("RmvCodeID"), 0) or 0, "")
            rmv_name = rmv_csv.get(rmv_raw, "Unknown/Unclear" if rmv_raw else "")
            rmv_id = lookups.get("TireRemovalReason", {}).get(_upper_clean(rmv_name)) if rmv_name else None

            raw_disp = _upper_clean(r.get("Disposition"))
            disp_id = tire_disp_map.get(raw_disp) or lookups.get("TireDisposition", {}).get(raw_disp) or 8

            inspection_records.append(
                {
                    "_legacy_inspection_id": hist_id,
                    "_legacy_location_id": acct_id,
                    "_legacy_vehicle_id": veh_id,
                    "_legacy_tire_id": tire_id,
                    "InspectionDate": rec_date,
                    "Action": action,
                    "NewHours": _to_float(r.get("Hrs_End")),
                    "NewMiles": _miles_to_km(r.get("Mi_End")),
                    "TireSerialNumber": _clean_str(r.get("SerialNo")),
                    "BrandNumber": _clean_str(r.get("BrandNo")),
                    "OutsideTread": _tread_32nds_to_mm(r.get("NS_End2")),
                    "MiddleTread": None,
                    "InsideTread": _tread_32nds_to_mm(r.get("NS_End")),
                    "CurrentTreadDepth": _tread_32nds_to_mm(r.get("NS_End3")),
                    "CurrentPressure": _to_float(r.get("Pres_End")),
                    "CasingConditionId": casing_id,
                    "WearConditionId": wear_id,
                    "RemovalReasonId": rmv_id,
                    "DispositionId": disp_id,
                    "Comments": _clean_str(r.get("Comments")),
                    "WheelPosition": _clean_str(r.get("WheelPos")),
                    "CreatedBy": "CADMIN",
                    "CreatedDate": now,
                    "UpdatedBy": "CADMIN",
                    "UpdatedDate": now,
                }
            )

            ev_name = str(tire_event_map.get(action.upper(), action))
            ev_disp = str(tire_disp_name_map.get(raw_disp, _clean_str(r.get("Disposition"))))
            if tire_id is not None and rec_date.year > 1980 and ev_disp:
                fin_cost = tire_financials_by_id.get(tire_id, {}).get("cost", 0.0)
                tire_event_records.append(
                    {
                        "_legacy_tire_id": tire_id,
                        "_legacy_vehicle_id": veh_id,
                        "EventName": ev_name,
                        "EventDate": rec_date,
                        "Disposition": ev_disp,
                        "TreadDepth": _tread_32nds_to_mm(r.get("NS_End3")),
                        "Pressure": _to_float(r.get("Pres_End")),
                        "Hours": _to_float(r.get("Hrs_End")),
                        "Km": _miles_to_km(r.get("Mi_End")),
                        "Cost": fin_cost,
                        "VehicleNumber": veh_user_id_by_legacy_id.get(veh_id, _clean_str(r.get("VehUserID"))),
                        "WheelPosition": _clean_str(r.get("WheelPos")),
                        "Comments": _clean_str(r.get("Comments")),
                        "User": "CADMIN",
                        "CreatedDate": now,
                        "UpdatedDate": now,
                        "IsActive": 1,
                    }
                )
            else:
                tire_event_skipped.append(
                    {
                        "legacy_id": str(hist_id),
                        "label": _clean_str(r.get("SerialNo")) or f"TireEvent-{hist_id}",
                        "reason": "Missing TireId, EventDate<=1980, or Disposition",
                    }
                )

    # 6. VehicleEvents from VehHours
    veh_event_records: list[dict[str, Any]] = []
    veh_event_skipped: list[dict[str, str]] = []
    if df_vehhours is not None and not df_vehhours.empty:
        for r in df_vehhours.to_dict("records"):
            hist_id = _to_int(r.get("HistID"), 0) or 0
            veh_id = _to_int(r.get("VehID"), 0) or 0
            ev_date = _to_dt(r.get("Date"))
            raw_act = _clean_str(r.get("Action"))
            ev_name = str(veh_event_map.get(raw_act.upper(), raw_act))
            if ev_date is None or ev_date.year <= 1980 or not ev_name or veh_id <= 0:
                veh_event_skipped.append(
                    {
                        "legacy_id": str(hist_id),
                        "label": _clean_str(r.get("VehUserID")) or f"VehEvent-{hist_id}",
                        "reason": "Missing Date>1980, Action, or VehID",
                    }
                )
                continue
            veh_event_records.append(
                {
                    "_legacy_vehicle_id": veh_id,
                    "EventName": ev_name,
                    "EventDate": ev_date,
                    "Hours": _to_float(r.get("VehHours")),
                    "Miles": _miles_to_km(r.get("VehMiles")),
                    "Comments": _clean_str(r.get("Comments")),
                    "User": "CADMIN",
                }
            )

    return {
        "ParentAccount": {"records": parent_records, "skipped": []},
        "Location": {"records": location_records, "skipped": []},
        "Vehicle": {"records": vehicle_records, "skipped": vehicle_skipped},
        "Tire": {"records": tire_records, "skipped": tire_skipped},
        "Rim": {"records": rim_records, "skipped": rim_skipped},
        "Inspection": {"records": inspection_records, "skipped": inspection_skipped},
        "VehicleEvents": {"records": veh_event_records, "skipped": veh_event_skipped},
        "TireEvents": {"records": tire_event_records, "skipped": tire_event_skipped},
        "unmapped_lookups": {k: sorted(v) for k, v in unmapped.items() if v},
    }


def _insert_rows_with_output(
    conn: Any,
    table: str,
    rows: list[dict[str, Any]],
    pk_col: str | None = None,
) -> list[int]:
    """Safely batch-insert rows under SQL Server triggers and 2100-param limit, returning inserted PKs in exact input order."""
    if table not in TARGET_TABLES and table != "UserPreferences":
        raise ValueError(f"Blocked insert into non-target SQL table: {table}")
    if not rows:
        return []
    cols = list(dict.fromkeys(k for rec in rows for k in rec.keys()))
    col_sql = ", ".join(_quote_sql_ident(c) for c in cols)
    tbl_sql = _quote_sql_ident(table)
    batch_size = max(1, min(500, 2000 // max(len(cols), 1)))

    inserted_ids: list[int] = []
    for start in range(0, len(rows), batch_size):
        chunk = rows[start : start + batch_size]
        value_clauses: list[str] = []
        params: dict[str, Any] = {}
        for r_idx, rec in enumerate(chunk):
            placeholders = []
            for c_idx, c in enumerate(cols):
                pname = f"p_{r_idx}_{c_idx}"
                placeholders.append(f":{pname}")
                params[pname] = rec.get(c)
            value_clauses.append("(" + ", ".join(placeholders) + ")")
        values_sql = ", ".join(value_clauses)
        if pk_col:
            pk_sql = _quote_sql_ident(pk_col)
            # Target tables use DataSync AFTER INSERT triggers, so OUTPUT must target a @table variable.
            # Seq preserves exact VALUES insertion order when assigning returned PKs to legacy IDs.
            stmt = text(
                f"SET NOCOUNT ON; "
                f"DECLARE @out TABLE (Seq INT IDENTITY(1,1), Id BIGINT); "
                f"INSERT INTO [dbo].{tbl_sql} ({col_sql}) OUTPUT INSERTED.{pk_sql} INTO @out(Id) VALUES {values_sql}; "
                f"SELECT Id FROM @out ORDER BY Seq ASC;"
            )
            res = conn.execute(stmt, params).fetchall()
            if len(res) != len(chunk):
                raise RuntimeError(f"Batch insert count mismatch on {table}: expected {len(chunk)}, got {len(res)}")
            inserted_ids.extend(int(row[0]) for row in res)
        else:
            stmt = text(f"INSERT INTO [dbo].{tbl_sql} ({col_sql}) VALUES {values_sql}")
            conn.execute(stmt, params)
    return inserted_ids


def verify_sql_migration(
    azure: AzureSQL,
    before_counts: dict[str, int] | None = None,
    inserted_counts: dict[str, int] | None = None,
    sample_pks: dict[str, list[int]] | None = None,
    conn: Any | None = None,
) -> dict[str, Any]:
    """Run read-only SQL checks verifying live table counts, schema alignment, and sample records."""
    sql_info = inspect_sql_schema(azure, conn=conn)
    schema_audit = compute_excel_schema_audit(sql_info["columns"])

    table_checks: list[dict[str, Any]] = []
    pk_map = {
        "ParentAccount": "ParentAccountId",
        "Location": "LocationId",
        "Vehicle": "VehicleId",
        "Tire": "TireId",
        "Rim": "RimId",
        "Inspection": "InspectionId",
        "VehicleEvents": "EventId",
        "TireEvents": "EventId",
    }

    def _run_checks(c_obj: Any) -> None:
        for tbl in TARGET_TABLES:
            before = (before_counts or {}).get(tbl)
            tbl_sql = _quote_sql_ident(tbl)
            after = int(c_obj.execute(text(f"SELECT COUNT(*) FROM [dbo].{tbl_sql}")).scalar() or 0)
            inserted = (inserted_counts or {}).get(tbl, 0)
            delta = (after - before) if before is not None else None
            pk_sample = (sample_pks or {}).get(tbl, [])[:5]
            verified_sample = False
            if pk_sample and tbl in pk_map:
                pk_sql = _quote_sql_ident(pk_map[tbl])
                ids_sql = ", ".join(str(int(x)) for x in pk_sample)
                found = c_obj.execute(
                    text(f"SELECT COUNT(*) FROM [dbo].{tbl_sql} WHERE {pk_sql} IN ({ids_sql})")
                ).scalar()
                verified_sample = int(found or 0) == len(pk_sample)

            table_checks.append(
                {
                    "table": tbl,
                    "before_count": before,
                    "after_count": after,
                    "inserted_count": inserted,
                    "delta": delta,
                    "sample_pks": pk_sample,
                    "sample_verified_in_sql": verified_sample if pk_sample else None,
                    "status": (
                        "verified"
                        if (delta is None or delta >= inserted) and (not pk_sample or verified_sample)
                        else "mismatch"
                    ),
                }
            )

    if conn is not None:
        _run_checks(conn)
    else:
        with azure.data_engine.connect() as local_conn:
            _run_checks(local_conn)

    return {
        "database": azure.mssql_db,
        "server": f"{azure.mssql_host}:{azure.mssql_port}",
        "table_checks": table_checks,
        "schema_audit": schema_audit,
        "verified_at": dt.datetime.now(dt.timezone.utc).isoformat(),
    }


def _summarize_skipped(skipped: list[dict[str, Any]], max_samples: int = 50) -> dict[str, Any]:
    """Group skipped rows by reason with counts and sample identifiers for clear UI inspection."""
    from collections import Counter

    counts = Counter(str(item.get("reason", "Unknown reason")) for item in skipped)
    reasons_summary = []
    for reason, cnt in counts.most_common():
        examples: list[str] = []
        for item in skipped:
            if str(item.get("reason", "Unknown reason")) == reason:
                lbl = str(item.get("label") or item.get("legacy_id") or "").strip()
                if lbl and lbl not in examples:
                    examples.append(lbl)
                if len(examples) >= 8:
                    break
        reasons_summary.append({"reason": reason, "count": cnt, "examples": examples})
    return {
        "skip_reasons": reasons_summary,
        "skipped_samples": skipped[:max_samples],
    }


def run_schema_migration(
    *,
    read_table_fn: Callable[[str], pd.DataFrame | None],
    azure: AzureSQL,
    dry_run: bool = True,
    rollback_only: bool = False,
    selected_tables: list[str] | None = None,
    progress_cb: Callable[[int, int, str], None] | None = None,
) -> dict[str, Any]:
    """Run full EmTrack3 -> EmTrack4 schema conversion, dry-run audit OR transactional SQL insert + verification."""
    include_set = set(selected_tables) if selected_tables is not None else set(TARGET_TABLES)

    if progress_cb:
        progress_cb(0, 10, "Inspecting live SQL schema & lookup tables...")
    sql_info = inspect_sql_schema(azure)
    before_counts = dict(sql_info["counts"])
    schema_audit = compute_excel_schema_audit(sql_info["columns"])

    if progress_cb:
        progress_cb(2, 10, "Converting MDB tables with ActualDBSchema & LookUpMappers...")
    converted = convert_mdb_for_sql(read_table_fn, sql_info)

    inserted_counts = {tbl: 0 for tbl in TARGET_TABLES}
    sample_pks: dict[str, list[int]] = {tbl: [] for tbl in TARGET_TABLES}
    errors: list[dict[str, str]] = []

    if dry_run:
        table_reports = []
        for tbl in TARGET_TABLES:
            recs = converted[tbl]["records"]
            skipped = converted[tbl]["skipped"]
            excluded = tbl not in include_set
            sk_info = {"skip_reasons": [], "skipped_samples": []} if excluded else _summarize_skipped(skipped)
            table_reports.append(
                {
                    "table": tbl,
                    "excluded": excluded,
                    "ready_count": 0 if excluded else len(recs),
                    "skipped_count": 0 if excluded else len(skipped),
                    "inserted_count": 0,
                    "live_before_count": before_counts.get(tbl, 0),
                    "live_after_count": before_counts.get(tbl, 0),
                    "skip_reasons": sk_info["skip_reasons"],
                    "skipped_samples": sk_info["skipped_samples"],
                }
            )
        verification = {
            "database": azure.mssql_db,
            "server": f"{azure.mssql_host}:{azure.mssql_port}",
            "table_checks": [
                {
                    "table": tbl,
                    "before_count": before_counts.get(tbl, 0),
                    "after_count": before_counts.get(tbl, 0),
                    "inserted_count": 0,
                    "delta": 0,
                    "sample_pks": [],
                    "sample_verified_in_sql": None,
                    "status": "verified",
                }
                for tbl in TARGET_TABLES
            ],
            "schema_audit": schema_audit,
            "verified_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        }
        return {
            "dry_run": True,
            "server": f"{azure.mssql_host}:{azure.mssql_port}",
            "database": azure.mssql_db,
            "table_reports": table_reports,
            "schema_audit": schema_audit,
            "unmapped_lookups": converted["unmapped_lookups"],
            "errors": errors,
            "verification": verification,
        }

    # Live transactional insert in parent -> child dependency order (no ALTER TABLE!)
    parent_id_map: dict[int, int] = {}
    location_id_map: dict[int, int] = {}
    vehicle_id_map: dict[int, int] = {}
    tire_id_map: dict[int, int] = {}

    conn = azure.data_engine.connect()
    trans = conn.begin()
    try:
        # 1. ParentAccount (reuse existing match by AccountName or insert new)
        if progress_cb:
            progress_cb(3, 10, "Migrating ParentAccount...")
        for rec in converted["ParentAccount"]["records"]:
            leg_id = rec.pop("_legacy_acct_id")
            rec.pop("_legacy_location_id", None)
            existing = conn.execute(
                text("SELECT TOP 1 ParentAccountId FROM dbo.ParentAccount WHERE AccountName = :name ORDER BY ParentAccountId"),
                {"name": rec["AccountName"]},
            ).scalar()
            if existing is not None:
                parent_id_map[leg_id] = int(existing)
            elif "ParentAccount" in include_set:
                fitted = _fit_records_to_live_columns([rec], sql_info["columns"]["ParentAccount"])
                new_ids = _insert_rows_with_output(conn, "ParentAccount", fitted, pk_col="ParentAccountId")
                parent_id_map[leg_id] = new_ids[0]
                inserted_counts["ParentAccount"] += 1
                sample_pks["ParentAccount"].append(new_ids[0])

        # 2. Location
        if progress_cb:
            progress_cb(4, 10, "Migrating Location...")
        for rec in converted["Location"]["records"]:
            leg_loc_id = rec.pop("_legacy_location_id")
            leg_parent_id = rec.pop("_legacy_parent_acct_id")
            sql_parent_id = parent_id_map.get(leg_parent_id) or next(iter(parent_id_map.values()), None)
            if sql_parent_id is None:
                if "Location" in include_set:
                    converted["Location"]["skipped"].append(
                        {"legacy_id": str(leg_loc_id), "label": rec["LocationName"], "reason": "ParentAccountId not resolved"}
                    )
                continue
            rec["ParentAccountId"] = sql_parent_id
            existing = conn.execute(
                text(
                    "SELECT TOP 1 LocationId FROM dbo.Location "
                    "WHERE ParentAccountId = :pid AND LocationName = :name ORDER BY LocationId"
                ),
                {"pid": sql_parent_id, "name": rec["LocationName"]},
            ).scalar()
            if existing is not None:
                location_id_map[leg_loc_id] = int(existing)
            elif "Location" in include_set:
                fitted = _fit_records_to_live_columns([rec], sql_info["columns"]["Location"])
                new_ids = _insert_rows_with_output(conn, "Location", fitted, pk_col="LocationId")
                location_id_map[leg_loc_id] = new_ids[0]
                inserted_counts["Location"] += 1
                sample_pks["Location"].append(new_ids[0])

        default_loc_id = next(iter(location_id_map.values()), None)
        default_parent_id = next(iter(parent_id_map.values()), None)

        # 3. Vehicle (batched multi-row insert)
        if progress_cb:
            progress_cb(5, 10, "Migrating Vehicle...")
        if "Vehicle" in include_set:
            veh_batch: list[dict[str, Any]] = []
            veh_legacy_ids: list[int] = []
            for rec in converted["Vehicle"]["records"]:
                leg_vid = rec.pop("_legacy_vehicle_id")
                leg_lid = rec.pop("_legacy_location_id")
                sql_loc_id = location_id_map.get(leg_lid, default_loc_id)
                if sql_loc_id is None or default_parent_id is None:
                    converted["Vehicle"]["skipped"].append({"legacy_id": str(leg_vid), "label": rec["VehicleNumber"], "reason": "LocationId missing"})
                    continue
                rec["LocationId"] = sql_loc_id
                rec["ParentAccountId"] = default_parent_id
                veh_batch.append(rec)
                veh_legacy_ids.append(leg_vid)
            fitted_veh = _fit_records_to_live_columns(veh_batch, sql_info["columns"]["Vehicle"])
            new_veh_ids = _insert_rows_with_output(conn, "Vehicle", fitted_veh, pk_col="VehicleId")
            for leg_vid, new_vid in zip(veh_legacy_ids, new_veh_ids):
                vehicle_id_map[leg_vid] = new_vid
            inserted_counts["Vehicle"] = len(new_veh_ids)
            sample_pks["Vehicle"] = new_veh_ids[:5]

        # 4. Tire (batched multi-row insert)
        if progress_cb:
            progress_cb(6, 10, "Migrating Tire...")
        if "Tire" in include_set:
            tire_batch: list[dict[str, Any]] = []
            tire_legacy_ids: list[int] = []
            for rec in converted["Tire"]["records"]:
                leg_tid = rec.pop("_legacy_tire_id")
                leg_lid = rec.pop("_legacy_location_id")
                leg_vid = rec.pop("_legacy_vehicle_id")
                sql_loc_id = location_id_map.get(leg_lid, default_loc_id)
                if sql_loc_id is None or default_parent_id is None:
                    converted["Tire"]["skipped"].append({"legacy_id": str(leg_tid), "label": rec["TireSerialNo"], "reason": "LocationId missing"})
                    continue
                rec["LocationId"] = sql_loc_id
                rec["ParentAccountId"] = default_parent_id
                if leg_vid is not None and leg_vid in vehicle_id_map:
                    rec["VehicleId"] = vehicle_id_map[leg_vid]
                tire_batch.append(rec)
                tire_legacy_ids.append(leg_tid)
            fitted_tires = _fit_records_to_live_columns(tire_batch, sql_info["columns"]["Tire"])
            new_tire_ids = _insert_rows_with_output(conn, "Tire", fitted_tires, pk_col="TireId")
            for leg_tid, new_tid in zip(tire_legacy_ids, new_tire_ids):
                tire_id_map[leg_tid] = new_tid
            inserted_counts["Tire"] = len(new_tire_ids)
            sample_pks["Tire"] = new_tire_ids[:5]

        # 5. Rim (batched multi-row insert)
        if progress_cb:
            progress_cb(7, 10, "Migrating Rim...")
        if "Rim" in include_set:
            rim_batch: list[dict[str, Any]] = []
            for rec in converted["Rim"]["records"]:
                leg_rid = rec.pop("_legacy_rim_id")
                leg_lid = rec.pop("_legacy_location_id")
                leg_vid = rec.pop("_legacy_vehicle_id")
                sql_loc_id = location_id_map.get(leg_lid, default_loc_id)
                if sql_loc_id is None or default_parent_id is None:
                    converted["Rim"]["skipped"].append({"legacy_id": str(leg_rid), "label": rec["RimSerialNo"], "reason": "LocationId missing"})
                    continue
                rec["LocationId"] = sql_loc_id
                rec["ParentAccountId"] = default_parent_id
                if leg_vid is not None and leg_vid in vehicle_id_map:
                    rec["VehicleId"] = vehicle_id_map[leg_vid]
                rim_batch.append(rec)
            fitted_rims = _fit_records_to_live_columns(rim_batch, sql_info["columns"]["Rim"])
            new_rim_ids = _insert_rows_with_output(conn, "Rim", fitted_rims, pk_col="RimId")
            inserted_counts["Rim"] = len(new_rim_ids)
            sample_pks["Rim"] = new_rim_ids[:5]

        # 6. Inspection
        if progress_cb:
            progress_cb(8, 10, "Migrating Inspection...")
        if "Inspection" in include_set:
            insp_batch: list[dict[str, Any]] = []
            for rec in converted["Inspection"]["records"]:
                leg_iid = rec.pop("_legacy_inspection_id")
                leg_lid = rec.pop("_legacy_location_id")
                leg_vid = rec.pop("_legacy_vehicle_id")
                leg_tid = rec.pop("_legacy_tire_id")
                sql_loc_id = location_id_map.get(leg_lid, default_loc_id)
                sql_vid = vehicle_id_map.get(leg_vid)
                if sql_loc_id is None or default_parent_id is None or sql_vid is None:
                    converted["Inspection"]["skipped"].append(
                        {"legacy_id": str(leg_iid), "label": rec.get("TireSerialNumber", ""), "reason": "VehicleId/LocationId not mapped"}
                    )
                    continue
                rec["LocationId"] = sql_loc_id
                rec["ParentAccountId"] = default_parent_id
                rec["VehicleId"] = sql_vid
                if leg_tid is not None and leg_tid in tire_id_map:
                    rec["TireId"] = tire_id_map[leg_tid]
                insp_batch.append(rec)

            fitted_insp = _fit_records_to_live_columns(insp_batch, sql_info["columns"]["Inspection"])
            new_insp_ids = _insert_rows_with_output(conn, "Inspection", fitted_insp, pk_col="InspectionId")
            inserted_counts["Inspection"] = len(new_insp_ids)
            sample_pks["Inspection"] = new_insp_ids[:5]

        # 7. VehicleEvents
        if progress_cb:
            progress_cb(9, 10, "Migrating VehicleEvents & TireEvents...")
        if "VehicleEvents" in include_set:
            ve_batch: list[dict[str, Any]] = []
            for rec in converted["VehicleEvents"]["records"]:
                leg_vid = rec.pop("_legacy_vehicle_id")
                sql_vid = vehicle_id_map.get(leg_vid)
                if sql_vid is None:
                    converted["VehicleEvents"]["skipped"].append(
                        {"legacy_id": str(leg_vid), "label": rec.get("EventName", ""), "reason": "Parent VehicleId was skipped"}
                    )
                    continue
                rec["VehicleId"] = sql_vid
                ve_batch.append(rec)
            fitted_ve = _fit_records_to_live_columns(ve_batch, sql_info["columns"]["VehicleEvents"])
            new_ve_ids = _insert_rows_with_output(conn, "VehicleEvents", fitted_ve, pk_col="EventId")
            inserted_counts["VehicleEvents"] = len(new_ve_ids)
            sample_pks["VehicleEvents"] = new_ve_ids[:5]

        # 8. TireEvents
        if "TireEvents" in include_set:
            te_batch: list[dict[str, Any]] = []
            for rec in converted["TireEvents"]["records"]:
                leg_tid = rec.pop("_legacy_tire_id")
                rec.pop("_legacy_vehicle_id", None)
                sql_tid = tire_id_map.get(leg_tid)
                if sql_tid is None:
                    converted["TireEvents"]["skipped"].append(
                        {"legacy_id": str(leg_tid), "label": rec.get("EventName", ""), "reason": "Parent TireId was skipped (missing lookup)"}
                    )
                    continue
                rec["TireId"] = sql_tid
                te_batch.append(rec)
            fitted_te = _fit_records_to_live_columns(te_batch, sql_info["columns"]["TireEvents"])
            new_te_ids = _insert_rows_with_output(conn, "TireEvents", fitted_te, pk_col="EventId")
            inserted_counts["TireEvents"] = len(new_te_ids)
            sample_pks["TireEvents"] = new_te_ids[:5]

        if progress_cb:
            progress_cb(10, 10, "Verifying migrated rows in SQL Server...")
        verification = verify_sql_migration(
            azure,
            before_counts=before_counts,
            inserted_counts=inserted_counts,
            sample_pks=sample_pks,
            conn=conn,
        )
        if rollback_only:
            trans.rollback()
        else:
            trans.commit()
    except Exception:
        try:
            trans.rollback()
        except Exception:
            pass
        raise
    finally:
        try:
            conn.close()
        except Exception:
            pass
    after_by_tbl = {c["table"]: c["after_count"] for c in verification["table_checks"]}
    table_reports = []
    for tbl in TARGET_TABLES:
        recs = converted[tbl]["records"]
        skipped = converted[tbl]["skipped"]
        excluded = tbl not in include_set
        sk_info = {"skip_reasons": [], "skipped_samples": []} if excluded else _summarize_skipped(skipped)
        table_reports.append(
            {
                "table": tbl,
                "excluded": excluded,
                "ready_count": 0 if excluded else len(recs),
                "skipped_count": 0 if excluded else len(skipped),
                "inserted_count": inserted_counts[tbl],
                "live_before_count": before_counts.get(tbl, 0),
                "live_after_count": after_by_tbl.get(tbl, 0),
                "skip_reasons": sk_info["skip_reasons"],
                "skipped_samples": sk_info["skipped_samples"],
            }
        )

    return {
        "dry_run": False,
        "server": f"{azure.mssql_host}:{azure.mssql_port}",
        "database": azure.mssql_db,
        "table_reports": table_reports,
        "schema_audit": schema_audit,
        "unmapped_lookups": converted["unmapped_lookups"],
        "errors": errors,
        "verification": verification,
    }



def open_mdb_connection(mdb_path: str):
    """Open a validated, read-only Microsoft Access (.mdb / .accdb) ODBC connection."""
    import pyodbc

    safe_path = validate_mdb_path(mdb_path)
    driver = "{Microsoft Access Driver (*.mdb, *.accdb)}"
    return pyodbc.connect(f"DRIVER={driver};DBQ={safe_path};ReadOnly=1")


def list_mdb_tables(mdb_path: str) -> list[str]:
    """Return all non-system table/query names from a Microsoft Access database."""
    conn = open_mdb_connection(mdb_path)
    try:
        cur = conn.cursor()
        tables = [
            row.table_name
            for row in cur.tables()
            if not str(row.table_name).startswith("MSys") and not str(row.table_name).startswith("~")
        ]
        return tables
    finally:
        conn.close()


def make_mdb_reader(conn: Any) -> Callable[[str], pd.DataFrame | None]:
    """Build a thread-friendly reader callback over an open pyodbc Access connection."""
    import warnings

    def _read_table(table_name: str) -> pd.DataFrame | None:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", UserWarning)
                return pd.read_sql(f"SELECT * FROM {_quote_sql_ident(table_name)}", conn)
        except Exception:
            return None

    return _read_table


def test_sql_connection(
    server: str,
    username: str,
    password: str,
    database: str,
    connection_mode: str = "auto",
) -> dict[str, Any]:
    """Verify live connectivity to Azure Cloud SQL or Direct/Local SQL Server and inspect target table counts."""
    az = AzureSQL(server, username, password, database, connection_mode=connection_mode)
    eng = az.get_connection()
    try:
        with eng.connect() as conn:
            conn.execute(text("SELECT 1")).scalar()
            sql_ver = conn.execute(text("SELECT @@VERSION")).scalar() or ""
            tbl_rows = conn.execute(
                text("SELECT name FROM sys.tables WHERE SCHEMA_NAME(schema_id) = 'dbo' ORDER BY name")
            ).fetchall()
            table_names = [str(r[0]) for r in tbl_rows]
            tbl_set = set(table_names)
            counts: dict[str, int] = {}
            for tbl in TARGET_TABLES:
                if tbl in tbl_set:
                    cnt = conn.execute(text(f"SELECT COUNT(*) FROM [dbo].{_quote_sql_ident(tbl)}")).scalar()
                    counts[tbl] = int(cnt or 0)
        return {
            "ok": True,
            "server": f"{az.mssql_host}:{az.mssql_port}",
            "database": az.mssql_db,
            "mode": "Azure SQL Cloud" if az.is_azure_mode else "Direct / Local SQL Server",
            "table_count": len(table_names),
            "target_counts": counts,
            "version_line": str(sql_ver).splitlines()[0] if sql_ver else "",
        }
    finally:
        eng.dispose()


def save_migration_report_xlsx(result: dict[str, Any], out_path: str) -> str:
    """Export Dry-Run, Migration, or SQL Verification results into a clean Excel summary workbook."""
    import openpyxl
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Migration & Verification"

    fill_hdr = PatternFill("solid", fgColor="0B2545")
    fill_ok = PatternFill("solid", fgColor="DCFCE7")
    fill_warn = PatternFill("solid", fgColor="FEF3C7")
    thin = Side(border_style="thin", color="CBD5E1")
    bdr = Border(left=thin, right=thin, top=thin, bottom=thin)

    mode_lbl = "Dry-Run Audit (0 Rows Written)" if result.get("dry_run") else "SQL Migration & Verification"
    ws["A1"] = f"EmTrack Migration Report — {mode_lbl}"
    ws["A1"].font = Font(bold=True, size=14, color="0B2545")
    ws["A2"] = f"Target: {result.get('server', '')} / {result.get('database', '')}"

    headers = ["Table", "SQL Before", "MDB Ready", "Inserted", "Skipped", "SQL After", "Status"]
    for c, h in enumerate(headers, start=1):
        cell = ws.cell(4, c, h)
        cell.fill = fill_hdr
        cell.font = Font(bold=True, color="FFFFFF")
        cell.border = bdr

    verify_map = {c["table"]: c for c in result.get("verification", {}).get("table_checks", [])}
    audit_map = {a["table"]: a for a in result.get("schema_audit", [])}

    for idx, rep in enumerate(result.get("table_reports", []), start=5):
        tbl = rep["table"]
        v = verify_map.get(tbl, {})
        a = audit_map.get(tbl, {})
        st = v.get("status") or a.get("status") or "ok"
        vals = [
            tbl,
            rep.get("live_before_count", v.get("before_count", 0)),
            rep.get("ready_count", 0),
            rep.get("inserted_count", 0),
            rep.get("skipped_count", 0),
            rep.get("live_after_count", v.get("after_count", 0)),
            str(st).upper(),
        ]
        for c, val in enumerate(vals, start=1):
            cell = ws.cell(idx, c, val)
            cell.border = bdr
            cell.alignment = Alignment(horizontal="center" if 2 <= c <= 7 else "left")
            if c == 7:
                cell.fill = fill_ok if "VERIFIED" in str(val) or "ALIGNED" in str(val) else fill_warn

    for col, w in [("A", 18), ("B", 14), ("C", 14), ("D", 14), ("E", 14), ("F", 14), ("G", 18)]:
        ws.column_dimensions[col].width = w
    wb.save(out_path)
    return out_path


def _parse_dotenv_file(env_path: Path) -> dict[str, str]:
    """Read key=value pairs from a .env file without modifying quotes or special password characters."""
    env_map: dict[str, str] = {}
    if not env_path.exists():
        return env_map
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        key = k.strip()
        val = v.strip()
        if len(val) >= 2 and ((val[0] == '"' and val[-1] == '"') or (val[0] == "'" and val[-1] == "'")):
            val = val[1:-1]
        env_map[key] = val
    return env_map


def load_secret_db_profiles(base_dir: Path | None = None) -> list[dict[str, Any]]:
    """Load target database profiles securely from .env (separate SQL/Azure vars), secrets JSON, or Azure.txt."""
    import json

    root = Path(base_dir) if base_dir is not None else BASE_DIR
    profiles: list[dict[str, Any]] = []
    seen_keys: set[tuple[str, str, str]] = set()

    env_vars = _parse_dotenv_file(root / ".env")
    env_specs = [
        (
            "env_sql_server",
            "SQL Server",
            "sql",
            env_vars.get("SQL_SERVER_HOST", ""),
            env_vars.get("SQL_SERVER_USER", ""),
            env_vars.get("SQL_SERVER_PASSWORD", ""),
            env_vars.get("SQL_SERVER_DATABASE", ""),
        ),
        (
            "env_azure_sql",
            "Azure SQL Cloud",
            "azure",
            env_vars.get("AZURE_SQL_SERVER", ""),
            env_vars.get("AZURE_SQL_USER", ""),
            env_vars.get("AZURE_SQL_PASSWORD", ""),
            env_vars.get("AZURE_SQL_DATABASE", ""),
        ),
        (
            "env_local_sql",
            "Local Test Database",
            "sql",
            env_vars.get("LOCAL_SQL_HOST", ""),
            env_vars.get("LOCAL_SQL_USER", ""),
            env_vars.get("LOCAL_SQL_PASSWORD", ""),
            env_vars.get("LOCAL_SQL_DATABASE", ""),
        ),
    ]
    for pid, prefix, mode, srv, usr, pwd, db in env_specs:
        if all([srv, usr, pwd, db]):
            key = (mode, srv.lower(), db.lower())
            seen_keys.add(key)
            profiles.append(
                {
                    "id": pid,
                    "label": f"{prefix} — {db}",
                    "server": srv,
                    "username": usr,
                    "password": pwd,
                    "database": db,
                    "connection_mode": mode,
                    "source": ".env",
                }
            )

    cfg_path = root / "secrets" / "db_profiles.json"
    if cfg_path.exists():
        try:
            data = json.loads(cfg_path.read_text(encoding="utf-8"))
            raw_profiles = data.get("profiles", [])
            if isinstance(raw_profiles, dict):
                items = [dict(v, id=k) for k, v in raw_profiles.items()]
            else:
                items = list(raw_profiles)
            for idx, item in enumerate(items, start=1):
                srv = str(item.get("server", "")).strip()
                usr = str(item.get("username", "")).strip()
                pwd = str(item.get("password", ""))
                db = str(item.get("database", "")).strip()
                if not (srv and usr and pwd and db):
                    continue
                mode = str(item.get("connection_mode", "auto")).strip().lower()
                if mode not in ("sql", "azure", "auto"):
                    mode = "auto"
                key = (mode, srv.lower(), db.lower())
                if key in seen_keys:
                    continue
                seen_keys.add(key)
                profiles.append(
                    {
                        "id": str(item.get("id") or f"profile_{idx}"),
                        "label": str(item.get("label") or f"{db} ({mode.upper()})"),
                        "server": srv,
                        "username": usr,
                        "password": pwd,
                        "database": db,
                        "connection_mode": mode,
                        "source": "secrets/db_profiles.json",
                    }
                )
        except Exception:
            pass

    azure_txt = root / "Azure.txt"
    if azure_txt.exists():
        try:
            parts = [p.strip() for p in azure_txt.read_text(encoding="utf-8").strip().split(",", 3)]
            if len(parts) == 4 and all(parts):
                srv, usr, pwd, db = parts
                az = AzureSQL(srv, usr, pwd, db, connection_mode="auto")
                mode = "azure" if az.is_azure_mode else "sql"
                key = (mode, srv.lower(), db.lower())
                if key not in seen_keys:
                    mode_name = "Azure SQL Cloud" if mode == "azure" else "SQL Server"
                    profiles.insert(
                        0,
                        {
                            "id": "azure_txt_default",
                            "label": f"{mode_name} — {db}",
                            "server": srv,
                            "username": usr,
                            "password": pwd,
                            "database": db,
                            "connection_mode": mode,
                            "source": "Azure.txt",
                        },
                    )
        except Exception:
            pass

    return profiles


def audit_full_database_baseline(azure: AzureSQL) -> dict[str, Any]:
    """Perform a read-only full row & schema baseline audit across all dbo tables in SQL Server."""
    if getattr(azure, "data_engine", None) is None:
        azure.setup()
    sql_info = inspect_sql_schema(azure)
    schema_audit = compute_excel_schema_audit(sql_info["columns"])

    all_counts: dict[str, int] = {}
    with azure.data_engine.connect() as conn:
        rows = conn.execute(
            text(
                """
                SELECT t.name, CAST(ISNULL(SUM(p.rows), 0) AS BIGINT) AS row_cnt
                FROM sys.tables t
                LEFT JOIN sys.partitions p ON t.object_id = p.object_id AND p.index_id IN (0, 1)
                WHERE SCHEMA_NAME(t.schema_id) = 'dbo'
                GROUP BY t.name
                ORDER BY t.name
                """
            )
        ).fetchall()
        for name, cnt in rows:
            all_counts[str(name)] = int(cnt or 0)

        target_exact: dict[str, int] = {}
        for tbl in TARGET_TABLES + ["UserPreferences"]:
            if tbl in sql_info["columns"]:
                exact = conn.execute(text(f"SELECT COUNT(*) FROM [dbo].[{tbl}]")).scalar()
                target_exact[tbl] = int(exact or 0)
                all_counts[tbl] = target_exact[tbl]

    return {
        "database": azure.mssql_db,
        "server": f"{azure.mssql_host}:{azure.mssql_port}",
        "mode": "Azure SQL Cloud" if azure.is_azure_mode else "Direct / Local SQL Server",
        "audited_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "total_tables": len(all_counts),
        "total_rows": sum(all_counts.values()),
        "target_counts": target_exact,
        "all_table_counts": all_counts,
        "schema_audit": schema_audit,
    }


def _baseline_file_path(db_name: str, out_dir: Path) -> Path:
    safe_db = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(db_name or "default")).strip("_") or "default"
    return Path(out_dir) / f"baseline_{safe_db}.json"


def save_baseline_snapshot(snapshot: dict[str, Any], out_dir: Path) -> Path:
    """Persist pre-migration baseline row counts to Logs/ for later Before-vs-After comparison."""
    import json

    Path(out_dir).mkdir(parents=True, exist_ok=True)
    path = _baseline_file_path(snapshot.get("database", ""), out_dir)
    path.write_text(json.dumps(snapshot, indent=2), encoding="utf-8")
    return path


def load_baseline_snapshot(db_name: str, out_dir: Path) -> dict[str, Any] | None:
    """Load saved pre-migration baseline counts for a database if present."""
    import json

    path = _baseline_file_path(db_name, out_dir)
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def save_baseline_audit_xlsx(snapshot: dict[str, Any], out_path: str) -> str:
    """Export the full 91-table pre-migration SQL database baseline audit to an Excel workbook."""
    import openpyxl
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

    wb = openpyxl.Workbook()
    fill_hdr = PatternFill("solid", fgColor="0B2545")
    fill_ok = PatternFill("solid", fgColor="DCFCE7")
    fill_warn = PatternFill("solid", fgColor="FEF3C7")
    thin = Side(border_style="thin", color="CBD5E1")
    bdr = Border(left=thin, right=thin, top=thin, bottom=thin)

    # Sheet 1: Target Migration Tables + Schema Alignment
    ws1 = wb.active
    ws1.title = "Target Tables Baseline"
    ws1["A1"] = f"Pre-Migration SQL Baseline Audit — {snapshot.get('database', '')}"
    ws1["A1"].font = Font(bold=True, size=14, color="0B2545")
    ws1["A2"] = (
        f"Mode: {snapshot.get('mode', '')}  |  Total Tables: {snapshot.get('total_tables', 0)}  |  "
        f"Total Rows: {snapshot.get('total_rows', 0):,}  |  Audited At (UTC): {snapshot.get('audited_at', '')}"
    )

    h1 = ["Table Name", "Baseline Row Count", "SQL Columns", "Excel Mapped Columns", "Schema Alignment Status"]
    for c, h in enumerate(h1, start=1):
        cell = ws1.cell(4, c, h)
        cell.fill = fill_hdr
        cell.font = Font(bold=True, color="FFFFFF")
        cell.border = bdr
        cell.alignment = Alignment(horizontal="center" if c > 1 else "left")

    audit_map = {a["table"]: a for a in snapshot.get("schema_audit", [])}
    target_counts = snapshot.get("target_counts", {})
    for idx, tbl in enumerate(TARGET_TABLES + ["UserPreferences"], start=5):
        aud = audit_map.get(tbl, {})
        st = str(aud.get("status", "unknown")).upper()
        vals = [
            tbl,
            target_counts.get(tbl, 0),
            aud.get("live_column_count", ""),
            aud.get("excel_column_count", ""),
            st,
        ]
        for c, v in enumerate(vals, start=1):
            cell = ws1.cell(idx, c, v)
            cell.border = bdr
            cell.alignment = Alignment(horizontal="center" if c > 1 else "left")
            if c == 2:
                cell.number_format = "#,##0"
            if c == 5:
                cell.fill = fill_ok if st == "ALIGNED" else fill_warn

    for col, w in [("A", 22), ("B", 20), ("C", 16), ("D", 22), ("E", 24)]:
        ws1.column_dimensions[col].width = w

    # Sheet 2: All SQL Tables (Complete 91-Table Snapshot)
    ws2 = wb.create_sheet("All SQL Tables")
    ws2["A1"] = f"Complete SQL Table Row Inventory ({snapshot.get('total_tables', 0)} Tables)"
    ws2["A1"].font = Font(bold=True, size=13, color="0B2545")
    for c, h in enumerate(["#", "Table Name (dbo)", "Category", "Baseline Row Count"], start=1):
        cell = ws2.cell(3, c, h)
        cell.fill = fill_hdr
        cell.font = Font(bold=True, color="FFFFFF")
        cell.border = bdr
        cell.alignment = Alignment(horizontal="center" if c in (1, 4) else "left")

    target_set = set(TARGET_TABLES + ["UserPreferences"])
    all_counts = snapshot.get("all_table_counts", {})
    for idx, (tbl, cnt) in enumerate(sorted(all_counts.items()), start=4):
        cat = "EmTrack4 Migration Target" if tbl in target_set else "Lookup / System / Auxiliary"
        vals = [idx - 3, tbl, cat, cnt]
        for c, v in enumerate(vals, start=1):
            cell = ws2.cell(idx, c, v)
            cell.border = bdr
            cell.alignment = Alignment(horizontal="center" if c in (1, 4) else "left")
            if c == 4:
                cell.number_format = "#,##0"
        if tbl in target_set:
            ws2.cell(idx, 2).fill = fill_ok

    ws2.cell(len(all_counts) + 4, 2, "TOTAL ACROSS ALL TABLES").font = Font(bold=True)
    tot_cell = ws2.cell(len(all_counts) + 4, 4, sum(all_counts.values()))
    tot_cell.font = Font(bold=True)
    tot_cell.number_format = "#,##0"
    for col, w in [("A", 8), ("B", 34), ("C", 28), ("D", 20)]:
        ws2.column_dimensions[col].width = w

    wb.save(out_path)
    return out_path
