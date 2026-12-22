import os
import sys
import tempfile
import tkinter as tk
import unittest
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parent.parent
if str(REPO_DIR) not in sys.path:
    sys.path.insert(0, str(REPO_DIR))

from otrecodrive.database.AzureSQLServer import AzureSQL
from AccessToCSV import AccessToCSV, _safe_csv_stem
from emtrack_migrator import (
    TARGET_TABLES,
    _insert_rows_with_output,
    _quote_sql_ident,
    list_mdb_tables,
    load_secret_db_profiles,
    make_mdb_reader,
    open_mdb_connection,
    redact_secrets,
    run_schema_migration,
    save_migration_report_xlsx,
    test_sql_connection,
    validate_mdb_path,
    verify_sql_migration,
)
import DatabaseManager


SAMPLE_MDB = r"c:\Users\User\Downloads\MW May 5.25 1 (1)\MW May 5.25.mdb"


class TestDualSqlConnector(unittest.TestCase):
    def test_azure_mode_formats_cloud_host_and_user(self):
        az = AzureSQL("emtrackserver", "em_sadmin", "Pass@123$", "EmTrackDB", connection_mode="azure")
        self.assertEqual(az.mssql_host, "emtrackserver.database.windows.net")
        self.assertEqual(az.mssql_port, 1433)
        self.assertTrue(az.is_azure_mode)
        eng = az.get_connection()
        self.assertEqual(eng.url.username, "em_sadmin@emtrackserver")
        self.assertEqual(eng.url.password, "Pass@123$")
        self.assertEqual(eng.url.host, "emtrackserver.database.windows.net")

    def test_sql_mode_supports_direct_ip_and_local_hostnames(self):
        az_ip = AzureSQL("203.0.113.10,1433", "sql_test_user", "DummyPass@$123", "EmTrack_TestDB", connection_mode="sql")
        self.assertEqual(az_ip.mssql_host, "203.0.113.10")
        self.assertEqual(az_ip.mssql_port, 1433)
        self.assertFalse(az_ip.is_azure_mode)
        eng_ip = az_ip.get_connection()
        self.assertEqual(eng_ip.url.username, "sql_test_user")
        self.assertEqual(eng_ip.url.password, "DummyPass@$123")
        self.assertEqual(eng_ip.url.host, "203.0.113.10")

        az_local = AzureSQL("MYLOCALSQL", "sa", "Secret@1", "EmTrackLocal", connection_mode="sql")
        self.assertEqual(az_local.mssql_host, "MYLOCALSQL")
        self.assertFalse(az_local.is_azure_mode)
        self.assertEqual(az_local.get_connection().url.username, "sa")

    def test_auto_mode_detects_ip_vs_azure_prefix(self):
        az_ip = AzureSQL("203.0.113.10:1433", "sql_test_user", "DummyPass@$123", "EmTrack_TestDB", connection_mode="auto")
        self.assertFalse(az_ip.is_azure_mode)
        self.assertEqual(az_ip.mssql_host, "203.0.113.10")

        az_cloud = AzureSQL("myazuresrv", "admin", "Pwd123", "Db1", connection_mode="auto")
        self.assertTrue(az_cloud.is_azure_mode)
        self.assertEqual(az_cloud.mssql_host, "myazuresrv.database.windows.net")

        az_explicit = AzureSQL("localhost,1433", "sa", "Pwd123", "EmTrackDB_Dev", mssql_driver="pymssql", connection_mode="sql")
        self.assertEqual(az_explicit.get_connection().url.drivername, "mssql+pymssql")


class TestDesktopUiAndLiveMigration(unittest.TestCase):
    def test_desktop_ui_loads_dotenv_hides_credentials_and_exposes_all_tools(self):
        root = tk.Tk()
        root.withdraw()
        try:
            app = DatabaseManager.App(root)
            # Passwords and raw credential inputs must NOT be exposed on screen
            self.assertFalse(hasattr(app, "ent_pwd"))
            self.assertFalse(hasattr(app, "password_var"))

            self.assertGreaterEqual(len(app.profiles), 1)
            for p in app.profiles:
                self.assertNotIn("client", p["label"].lower())
            prof = app._get_selected_profile()
            self.assertTrue(bool(prof["database"]))
            self.assertEqual(prof["source"], ".env")
            self.assertIn(prof["database"], app.profile_meta_var.get())
            self.assertIsNotNone(app.active_baseline)
            self.assertEqual(app.active_baseline["total_tables"], 91)

            # Verify conditional guided engine locks steps in sequence
            self.assertEqual(str(app.btn_browse["state"]), "normal")
            self.assertEqual(str(app.combo_profile["state"]), "disabled")
            self.assertEqual(str(app.btn_test_conn["state"]), "disabled")
            self.assertEqual(str(app.btn_dry_run["state"]), "disabled")
            self.assertEqual(str(app.btn_migrate["state"]), "disabled")

            # Step 1 done -> unlocks Step 2/3 DB & Test Connection, keeps Preview/Upload locked
            app._step_file_ready = True
            app._refresh_guided_state()
            self.assertEqual(str(app.combo_profile["state"]), "readonly")
            self.assertEqual(str(app.btn_test_conn["state"]), "normal")
            self.assertEqual(str(app.btn_dry_run["state"]), "disabled")
            self.assertEqual(str(app.btn_migrate["state"]), "disabled")

            # Step 3 tested -> unlocks Step 4 Preview, keeps Upload locked
            app._step_conn_tested = True
            app._refresh_guided_state()
            self.assertEqual(str(app.btn_dry_run["state"]), "normal")
            self.assertEqual(str(app.btn_migrate["state"]), "disabled")

            # Changing DB resets connection/preview/upload
            app._on_profile_changed()
            self.assertFalse(app._step_conn_tested)
            self.assertEqual(str(app.btn_dry_run["state"]), "disabled")

            # Step 4 preview done -> unlocks Step 5 Upload
            app._step_conn_tested = True
            app._step_preview_done = True
            app._refresh_guided_state()
            self.assertEqual(str(app.btn_migrate["state"]), "normal")

            gp = app.open_guided_popup()
            self.assertTrue(gp.winfo_exists())
            gp.destroy()

            # Verify CSV and SQLite export controls + optional Choose Tables exist
            self.assertTrue(app.btn_csv_full.winfo_exists())
            self.assertTrue(app.btn_csv_one.winfo_exists())
            self.assertTrue(app.btn_sqlite.winfo_exists())
            self.assertTrue(app.btn_baseline_audit.winfo_exists())
            self.assertTrue(app.btn_choose_tables.winfo_exists())
            self.assertEqual(app.selected_upload_tables, TARGET_TABLES)

            tbl_popup = app.choose_upload_tables()
            self.assertTrue(tbl_popup.popup.winfo_exists())
            for tbl_name, var in tbl_popup.vars:
                var.set(1 if tbl_name in ("ParentAccount", "Location", "Vehicle") else 0)
            tbl_popup.confirm_selection()
            self.assertEqual(app.selected_upload_tables, ["ParentAccount", "Location", "Vehicle"])
            self.assertIn("3 of 8 selected", app.upload_tables_var.get())

            guide1 = app.open_user_guide()
            self.assertTrue(guide1.winfo_exists())
            guide2 = app.open_user_guide()
            self.assertIs(guide1, guide2)
            guide1.destroy()

            # Verify row Info / Why Skipped viewer opens cleanly
            app.last_report = {
                "dry_run": True,
                "server": "127.0.0.1:1433",
                "database": "EmTrackDB_Dev",
                "table_reports": [
                    {
                        "table": "Tire",
                        "ready_count": 600,
                        "skipped_count": 181,
                        "inserted_count": 0,
                        "live_before_count": 0,
                        "live_after_count": 0,
                        "skip_reasons": [{"reason": "Missing required lookup (man=7, size=1456, type=None)", "count": 181, "examples": ["921717-2"]}],
                        "skipped_samples": [{"legacy_id": "1", "label": "921717-2", "reason": "Missing required lookup (man=7, size=1456, type=None)"}],
                    }
                ],
                "schema_audit": [],
                "unmapped_lookups": {"TireType": ["L5 SMO", "RL-4K RETREAD"]},
                "verification": {"table_checks": []},
            }
            app._render_migration_result(app.last_report, is_dry_run=True)
            self.assertEqual(app.kpi_ready_var.get(), "600")
            self.assertEqual(app.kpi_skipped_var.get(), "181")
            self.assertEqual(app.kpi_added_var.get(), "0 (Preview)")
            app.show_tab("review")
            app.show_tab("tools")
            app.show_tab("upload")
            row_vals = app.tree.item(app.tree.get_children()[0], "values")
            self.assertIn("Why Skipped? (181)", row_vals[7])
            self.assertIn("TOTAL", app.tree.item(app.tree.get_children()[-1], "values")[0])
            self.assertIn("Unknown Tire Type", app.inspector_reason_text.get("1.0", "end"))
            self.assertIn("921717-2", app.inspector_sample_text.get("1.0", "end"))
            info_win = app.open_row_info_popup("Tire")
            self.assertTrue(info_win.winfo_exists())
            info_win.destroy()
            greet_win = app.show_upload_success_greeting(app.last_report)
            self.assertTrue(greet_win.winfo_exists())
            greet_win.destroy()

            # Verify glowing progress loader works across all tabs
            app.show_tab("review")
            app._set_busy(True, "Uploading Tire...", theme="emerald")
            self.assertEqual(app.global_loader_bar.winfo_manager(), "pack")
            self.assertTrue(app.glow_global_bar._animating)
            self.assertTrue(app.progress_bar._animating)
            app._set_progress_pct(65)
            self.assertEqual(app.progress_pct_var.get(), 65.0)
            app._set_busy(False, "Upload complete & verified", final_pct=100.0)
            self.assertFalse(app.glow_global_bar._animating)
            self.assertEqual(app.progress_pct_lbl_var.get(), "100%")

            # Verify separate SQL_SERVER_* and AZURE_SQL_* .env loading
            with tempfile.TemporaryDirectory() as tmpd:
                env_file = Path(tmpd) / ".env"
                env_file.write_text(
                    "SQL_SERVER_HOST=10.0.0.5,1433\n"
                    "SQL_SERVER_DATABASE=SqlDb1\n"
                    "SQL_SERVER_USER=sqlu\n"
                    "SQL_SERVER_PASSWORD=sqlp\n"
                    "AZURE_SQL_SERVER=azsrv\n"
                    "AZURE_SQL_DATABASE=AzDb1\n"
                    "AZURE_SQL_USER=azu\n"
                    "AZURE_SQL_PASSWORD=azp\n",
                    encoding="utf-8",
                )
                loaded = load_secret_db_profiles(Path(tmpd))
                self.assertEqual(len(loaded), 2)
                self.assertEqual(loaded[0]["connection_mode"], "sql")
                self.assertEqual(loaded[1]["connection_mode"], "azure")
        finally:
            root.destroy()

    @unittest.skipUnless((REPO_DIR / "Azure.txt").exists() and os.path.exists(SAMPLE_MDB), "Requires Azure.txt and sample MDB")
    def test_live_connection_schema_alignment_and_dry_run(self):
        srv, usr, pwd, db = [p.strip() for p in (REPO_DIR / "Azure.txt").read_text(encoding="utf-8").strip().split(",", 3)]
        info = test_sql_connection(srv, usr, pwd, db, connection_mode="sql")
        self.assertTrue(info["ok"])
        self.assertGreaterEqual(info["table_count"], 90)

        mdb_tbls = list_mdb_tables(SAMPLE_MDB)
        self.assertGreater(len(mdb_tbls), 100)

        az = AzureSQL(srv, usr, pwd, db, connection_mode="sql")
        az.setup()
        conn = open_mdb_connection(SAMPLE_MDB)
        try:
            reader = make_mdb_reader(conn)
            res = run_schema_migration(read_table_fn=reader, azure=az, dry_run=True)
            partial_res = run_schema_migration(
                read_table_fn=reader,
                azure=az,
                dry_run=True,
                selected_tables=["ParentAccount", "Location", "Vehicle"],
            )
        finally:
            conn.close()

        part_map = {r["table"]: r for r in partial_res["table_reports"]}
        self.assertFalse(part_map["Vehicle"]["excluded"])
        self.assertEqual(part_map["Vehicle"]["ready_count"], 40)
        self.assertTrue(part_map["Inspection"]["excluded"])
        self.assertEqual(part_map["Inspection"]["ready_count"], 0)

        self.assertTrue(res["dry_run"])
        self.assertEqual(len(res["schema_audit"]), len(TARGET_TABLES))
        for aud in res["schema_audit"]:
            self.assertEqual(aud["status"], "aligned", f"Table {aud['table']} not aligned: {aud}")
            self.assertEqual(aud["excel_column_count"], aud["live_column_count"], f"Count mismatch on {aud['table']}")
            self.assertEqual(aud["unresolved_excel_columns"], [])
            self.assertEqual(aud["extra_live_columns"], [])

        rep_map = {r["table"]: r for r in res["table_reports"]}
        self.assertEqual(rep_map["Vehicle"]["ready_count"], 40)
        self.assertEqual(rep_map["Inspection"]["ready_count"], 8743)
        self.assertGreater(len(rep_map["Tire"]["skip_reasons"]), 0)
        self.assertGreater(len(rep_map["Rim"]["skip_reasons"]), 0)

        # Also test Excel report export on dry-run result
        with tempfile.TemporaryDirectory() as tmpd:
            xlsx_path = save_migration_report_xlsx(res, str(Path(tmpd) / "report.xlsx"))
            self.assertTrue(Path(xlsx_path).exists())
            self.assertGreater(Path(xlsx_path).stat().st_size, 2000)

    @unittest.skipUnless((REPO_DIR / "Azure.txt").exists() and os.path.exists(SAMPLE_MDB), "Requires Azure.txt and sample MDB")
    def test_live_rolled_back_sql_migration_and_verification(self):
        srv, usr, pwd, db = [p.strip() for p in (REPO_DIR / "Azure.txt").read_text(encoding="utf-8").strip().split(",", 3)]
        az = AzureSQL(srv, usr, pwd, db, connection_mode="sql")
        az.setup()
        before = verify_sql_migration(az)
        before_counts = {c["table"]: c["after_count"] for c in before["table_checks"]}

        conn = open_mdb_connection(SAMPLE_MDB)
        try:
            res = run_schema_migration(
                read_table_fn=make_mdb_reader(conn),
                azure=az,
                dry_run=False,
                rollback_only=True,
            )
        finally:
            conn.close()

        self.assertFalse(res["dry_run"])
        self.assertEqual(res["errors"], [])
        checks = {c["table"]: c for c in res["verification"]["table_checks"]}
        for tbl, chk in checks.items():
            self.assertEqual(chk["status"], "verified", f"Verification failed for {tbl}: {chk}")

        rep_map = {r["table"]: r for r in res["table_reports"]}
        self.assertGreater(rep_map["ParentAccount"]["inserted_count"], 0)
        self.assertEqual(rep_map["Vehicle"]["inserted_count"], 40)
        self.assertEqual(rep_map["Inspection"]["inserted_count"], 8743)

        # Ensure live SQL DB counts were completely unchanged after rollback
        after = verify_sql_migration(az)
        after_counts = {c["table"]: c["after_count"] for c in after["table_checks"]}
        self.assertEqual(before_counts, after_counts)


class TestSecurityAndOptimization(unittest.TestCase):
    def test_secret_redaction_and_input_validation(self):
        masked = redact_secrets(
            "Failed connecting mssql+pymssql://em_user:SuperSecret!9@10.0.0.5:1433/Db PWD=SuperSecret!9",
            ["SuperSecret!9", "em_user", "10.0.0.5"],
        )
        self.assertNotIn("SuperSecret!9", masked)
        self.assertNotIn("em_user", masked)
        self.assertNotIn("10.0.0.5", masked)

        self.assertEqual(_quote_sql_ident("Weird]Table"), "[Weird]]Table]")
        self.assertEqual(_safe_csv_stem("../../Orders/2026:Q1"), "Orders_2026_Q1")

        with self.assertRaises(ValueError):
            validate_mdb_path("C:/bad/file.mdb;Inject=1")
        with self.assertRaises(ValueError):
            validate_mdb_path("C:/not_an_access_file.txt")
        with self.assertRaises(ValueError):
            _insert_rows_with_output(None, "sys.tables", [{"x": 1}])

    @unittest.skipUnless(os.path.exists(SAMPLE_MDB), "Requires sample MDB")
    def test_access_to_csv_and_sqlite_resource_cleanup(self):
        atc = AccessToCSV(SAMPLE_MDB)
        try:
            cols = atc.generate_column_list("AcctInfo")
            self.assertIn("AcctName", cols)
            with tempfile.TemporaryDirectory() as tmpd:
                sqlite_path = str(Path(tmpd) / "test_export.sqlite")
                atc.add_database_to_local(sqlite_path, tables=["AcctInfo"])
                self.assertTrue(Path(sqlite_path).exists())
                self.assertGreater(Path(sqlite_path).stat().st_size, 1024)
        finally:
            atc.close()
        self.assertIsNone(atc.connection)


if __name__ == "__main__":
    unittest.main()
