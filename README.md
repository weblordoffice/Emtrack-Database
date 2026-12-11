# EmTrack Database Merger (DataMigration)

Desktop data migration and ETL utility to extract, map, and migrate legacy **Microsoft Access (`.mdb`)** databases (`EmTrack3`) into **CSV**, local **SQLite**, and **Azure SQL Server** (`EmTrack4`).

---

## Quick Start (One-Command Run on Windows)

1. Clone this repository:
   ```powershell
   git clone https://github.com/weblordoffice/Emtrack-Database.git
   cd Emtrack-Database
   ```
2. Run the launcher (or double-click `run.bat` in File Explorer):
   ```powershell
   .\run.bat
   ```

**What `run.bat` does automatically:**
- Checks for **Python 3.11 (64-bit)** (if not installed, installs it automatically via `winget` or the official Python 3.11.9 installer).
- Creates a local virtual environment (`venv311`) and installs dependencies from `requirements.txt`.
- Launches the **Database Manager** GUI (`DatabaseManager.py`).

---

## How to Use the GUI

1. **`Select File(s)...`** — Select one or more `.mdb` (Microsoft Access) database files.
2. **`Export .csv (Full File)`** — Exports all tables (or selected tables via popup) to CSV files inside `Tables/`.
3. **`Export .csv (Single Table)`** — Pick a single table and specific columns to export to CSV inside `Tables/`.
4. **`Add file(s) to Database`** — Dumps the selected `.mdb` tables into a local `Local.sqlite` database.
5. **`Send Local to Azure`** — Uploads a `.sqlite` database to Azure SQL Server (requires `Azure.txt` configuration).

---

## Optional: Azure SQL & Batch Merger Setup

1. Copy `Azure.txt.example` to `Azure.txt` in the project root and add your credentials in a single comma-separated line (no header):
   ```text
   server_name,username,password,database_name
   ```
   *(Enter only the `server_name` prefix; `.database.windows.net` is appended automatically.)*
2. Place `.mdb` files inside the `Databases/` folder and run the automated batch merger:
   ```powershell
   .\run.bat merge
   ```

---

## Troubleshooting / Prerequisites

- **Opening `.mdb` files on a PC without Microsoft Access:** If `pyodbc` reports that `{Microsoft Access Driver (*.mdb, *.accdb)}` is missing, install the **Microsoft Access Database Engine 2016 Redistributable (64-bit)** from Microsoft.
- **Logs:** Runtime errors and session logs are saved inside the `Logs/` directory.
- **Original documentation:** See `README.txt` for detailed descriptions of each Python script and mapping directory.
