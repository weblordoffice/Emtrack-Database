# EmTrack Database Merger (DataMigration)

Modern **Flutter Web + FastAPI** data migration platform (with legacy Python Tkinter fallback) to inspect, export, stage, and migrate **Microsoft Access (`.mdb` / `.accdb`)** databases (`EmTrack3`) into **CSV**, local **SQLite**, and **Azure SQL Server** (`EmTrack4`).

---

## Quick Start (Flutter Web + FastAPI Backend)

1. Clone this repository:
   ```powershell
   git clone https://github.com/weblordoffice/Emtrack-Database.git
   cd Emtrack-Database
   ```
2. Run the Web App + Backend launcher (or double-click `run_web.bat`):
   ```powershell
   .\run_web.bat
   ```
   This sets up `venv311`, installs `requirements.txt`, builds `emtrack_flutter/build/web` if needed, starts FastAPI on `http://localhost:8080`, and opens the app in your browser.

   *(Default plant sign-in from `USERS`: `Admin` / `first` or `Administrator` / `first`.)*

---

## Key Features in the Web Workspace

1. **Upload `.mdb`:** Select or upload an Access database; the backend scans all tables and row counts automatically.
2. **Export Reports & Local Files:**
   - **Export CSV Bundle (.zip)** — Search/pick tables in 1 click and download all CSVs as a ZIP.
   - **Export Single Table** — Pick a table and specific columns to download CSV.
   - **Build & Download `Local.sqlite`** — Stage selected tables into a local SQLite database.
3. **1-Click Azure Cloud Upload:**
   - Uses server-side credentials (`Azure.txt` or `AZURE_SQL_*` environment variables) — never exposed to end users.
4. **Interactive Guided Tour & Output Panel:**
   - First-time spotlight walkthrough (`Guide` button to replay anytime), live progress bar, table previews, and skipped-view diagnostics.

---

## Server-Side Azure Configuration

Copy `Azure.txt.example` to `Azure.txt` in the project root (excluded from Git via `.gitignore`) with a single comma-separated line:
```text
server_name,username,password,database_name
```
*(Or set `AZURE_SQL_SERVER`, `AZURE_SQL_USER`, `AZURE_SQL_PASSWORD`, and `AZURE_SQL_DATABASE` environment variables on your server.)*

---

## Legacy Desktop GUI (Optional)

To run the original Tkinter desktop utility instead of the Web app:
```powershell
.\run.bat
```
For automated batch merging using `Databases\`:
```powershell
.\run.bat merge
```

---

## Troubleshooting

- **Windows `.mdb` ODBC Driver:** If `pyodbc` reports `{Microsoft Access Driver (*.mdb, *.accdb)}` is missing, install **Microsoft Access Database Engine 2016 Redistributable (64-bit)**.
- **Linux VPS:** Install `mdbtools` (`apt install mdbtools`); `backend_api.py` automatically falls back to `mdbtools` when Windows Access ODBC is absent.
