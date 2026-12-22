"""Modern, non-technical Desktop App for EmTrack (.mdb) -> SQL Server / Azure SQL Upload & CSV/SQLite Export."""

from __future__ import annotations

import datetime as dt
import os
import queue
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from AccessToCSV import AccessToCSV
from emtrack_migrator import (
    TARGET_TABLES,
    audit_full_database_baseline,
    list_mdb_tables,
    load_baseline_snapshot,
    load_secret_db_profiles,
    make_mdb_reader,
    open_mdb_connection,
    redact_secrets,
    run_schema_migration,
    save_baseline_audit_xlsx,
    save_baseline_snapshot,
    save_migration_report_xlsx,
    test_sql_connection,
    verify_sql_migration,
)
from otrecodrive.database.AzureSQLServer import AzureSQL


class TablePopup:
    """Popup window allowing selection of specific Access tables for export."""

    def __init__(self, parent, table_list):
        self.parent = parent
        self.popup = tk.Toplevel(parent.master)
        self.popup.wm_title("Choose Tables")
        self.popup.geometry("420x500")
        self.popup.configure(bg="#F4F6F9")

        tk.Label(
            self.popup,
            text="Select the tables you want to include:",
            font=("Segoe UI", 10, "bold"),
            bg="#F4F6F9",
            fg="#111827",
        ).pack(anchor="w", padx=14, pady=(12, 8))

        btn_row = tk.Frame(self.popup, bg="#F4F6F9")
        btn_row.pack(fill="x", padx=14, pady=(0, 8))
        ttk.Button(btn_row, text="Select All", command=self.select_all).pack(side="left", padx=(0, 6))
        ttk.Button(btn_row, text="Clear All", command=self.select_none).pack(side="left")
        ttk.Button(btn_row, text="Confirm", style="Emerald.TButton", command=self.confirm_database_tables).pack(side="right")

        container = tk.Frame(self.popup, bg="#FFFFFF", highlightbackground="#CBD5E1", highlightthickness=1, bd=0)
        container.pack(fill="both", expand=True, padx=14, pady=(0, 14))

        self.canvas = tk.Canvas(container, bg="#FFFFFF", highlightthickness=0)
        scrollbar = ttk.Scrollbar(container, orient="vertical", command=self.canvas.yview)
        self.scrollable_frame = tk.Frame(self.canvas, bg="#FFFFFF")

        self.scrollable_frame.bind(
            "<Configure>",
            lambda _e: self.canvas.configure(scrollregion=self.canvas.bbox("all")),
        )
        self.canvas.create_window((0, 0), window=self.scrollable_frame, anchor="nw")
        self.canvas.configure(yscrollcommand=scrollbar.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        self.table_vars: list[tuple[str, tk.IntVar]] = []
        for tbl in table_list:
            var = tk.IntVar(value=1)
            cb = tk.Checkbutton(
                self.scrollable_frame,
                text=tbl,
                variable=var,
                bg="#FFFFFF",
                anchor="w",
                font=("Segoe UI", 9),
            )
            cb.pack(fill="x", padx=8, pady=1)
            self.table_vars.append((tbl, var))

    def select_all(self):
        for _, var in self.table_vars:
            var.set(1)

    def select_none(self):
        for _, var in self.table_vars:
            var.set(0)

    def confirm_database_tables(self):
        self.parent.tables = [tbl for tbl, var in self.table_vars if var.get() == 1]
        self.popup.destroy()


class ColumnPopup:
    """Popup window allowing selection of one table and specific columns for CSV export."""

    def __init__(self, parent, table_list, atc):
        self.parent = parent
        self.atc = atc
        self.popup = tk.Toplevel(parent.master)
        self.popup.wm_title("Export One Table to CSV")
        self.popup.geometry("460x520")
        self.popup.configure(bg="#F4F6F9")

        top = tk.Frame(self.popup, bg="#F4F6F9")
        top.pack(fill="x", padx=14, pady=12)
        tk.Label(top, text="Table:", font=("Segoe UI", 10, "bold"), bg="#F4F6F9", fg="#111827").pack(side="left", padx=(0, 8))

        self.selected_table = tk.StringVar(value=table_list[0] if table_list else "")
        combo = ttk.Combobox(top, textvariable=self.selected_table, values=table_list, state="readonly", width=34)
        combo.pack(side="left", fill="x", expand=True)
        combo.bind("<<ComboboxSelected>>", self.populate_columns)

        btn_row = tk.Frame(self.popup, bg="#F4F6F9")
        btn_row.pack(fill="x", padx=14, pady=(0, 8))
        ttk.Button(btn_row, text="Select All", command=self.select_all).pack(side="left", padx=(0, 6))
        ttk.Button(btn_row, text="Clear All", command=self.select_none).pack(side="left")
        ttk.Button(btn_row, text="Save CSV", style="Emerald.TButton", command=self.confirm_database_tables).pack(side="right")

        container = tk.Frame(self.popup, bg="#FFFFFF", highlightbackground="#CBD5E1", highlightthickness=1, bd=0)
        container.pack(fill="both", expand=True, padx=14, pady=(0, 14))

        self.canvas = tk.Canvas(container, bg="#FFFFFF", highlightthickness=0)
        scrollbar = ttk.Scrollbar(container, orient="vertical", command=self.canvas.yview)
        self.scrollable_frame = tk.Frame(self.canvas, bg="#FFFFFF")
        self.scrollable_frame.bind(
            "<Configure>",
            lambda _e: self.canvas.configure(scrollregion=self.canvas.bbox("all")),
        )
        self.canvas.create_window((0, 0), window=self.scrollable_frame, anchor="nw")
        self.canvas.configure(yscrollcommand=scrollbar.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        self.col_vars: list[tuple[str, tk.IntVar]] = []
        if table_list:
            self.populate_columns()

    def populate_columns(self, *_args):
        for w in self.scrollable_frame.winfo_children():
            w.destroy()
        self.col_vars.clear()
        cols = self.atc.generate_column_list(self.selected_table.get())
        for col in cols:
            var = tk.IntVar(value=1)
            cb = tk.Checkbutton(
                self.scrollable_frame,
                text=col,
                variable=var,
                bg="#FFFFFF",
                anchor="w",
                font=("Segoe UI", 9),
            )
            cb.pack(fill="x", padx=8, pady=1)
            self.col_vars.append((col, var))

    def select_all(self):
        for _, var in self.col_vars:
            var.set(1)

    def select_none(self):
        for _, var in self.col_vars:
            var.set(0)

    def confirm_database_tables(self):
        self.parent.table = self.selected_table.get()
        self.parent.columns = [c for c, v in self.col_vars if v.get() == 1]
        self.popup.destroy()


class UploadTablesPopup:
    """Optional popup allowing user to view/select which EmTrack tables to upload."""

    _SOURCE_HINT = {
        "ParentAccount": "from AcctInfo",
        "Location": "from AcctInfo",
        "Vehicle": "from AllVeh",
        "Tire": "from AllTire",
        "Rim": "from AllTire",
        "Inspection": "from TireInsp",
        "VehicleEvents": "from VehHist",
        "TireEvents": "from TireHist",
    }

    def __init__(self, parent, current_selected: list[str], available_mdb_tables: list[str]):
        self.parent = parent
        self.popup = tk.Toplevel(parent.master)
        self.popup.wm_title("Choose Tables to Upload (Optional)")
        self.popup.geometry("480x440")
        self.popup.configure(bg="#F4F6F9")

        tk.Label(
            self.popup,
            text="Select which sections to upload to the database:",
            font=("Segoe UI", 10, "bold"),
            bg="#F4F6F9",
            fg="#111827",
        ).pack(anchor="w", padx=14, pady=(12, 4))

        tk.Label(
            self.popup,
            text="Tip: All 8 are selected by default. Keep ParentAccount, Location, Vehicle & Tire checked if uploading Tires or Inspections.",
            font=("Segoe UI", 9),
            bg="#F4F6F9",
            fg="#475569",
            wraplength=440,
            justify="left",
        ).pack(anchor="w", padx=14, pady=(0, 8))

        btn_row = tk.Frame(self.popup, bg="#F4F6F9")
        btn_row.pack(fill="x", padx=14, pady=(0, 8))
        ttk.Button(btn_row, text="Select All", command=self.select_all).pack(side="left", padx=(0, 6))
        ttk.Button(btn_row, text="Clear All", command=self.select_none).pack(side="left")
        ttk.Button(btn_row, text="Save Selection", style="Emerald.TButton", command=self.confirm_selection).pack(side="right")

        container = tk.Frame(self.popup, bg="#FFFFFF", highlightbackground="#CBD5E1", highlightthickness=1, bd=0)
        container.pack(fill="both", expand=True, padx=14, pady=(0, 14))

        selected_set = set(current_selected)
        mdb_lower = {t.lower() for t in available_mdb_tables}
        self.vars: list[tuple[str, tk.IntVar]] = []
        for tbl in TARGET_TABLES:
            src_hint = self._SOURCE_HINT.get(tbl, "")
            src_name = src_hint.replace("from ", "")
            found_note = ""
            if available_mdb_tables:
                found_note = "  [Found in file]" if src_name.lower() in mdb_lower else "  [Empty / Not in file]"
            var = tk.IntVar(value=1 if tbl in selected_set else 0)
            cb = tk.Checkbutton(
                container,
                text=f"{tbl}  ({src_hint}){found_note}",
                variable=var,
                bg="#FFFFFF",
                anchor="w",
                font=("Segoe UI", 10),
                padx=8,
                pady=4,
            )
            cb.pack(fill="x", padx=6, pady=2)
            self.vars.append((tbl, var))

    def select_all(self):
        for _, v in self.vars:
            v.set(1)

    def select_none(self):
        for _, v in self.vars:
            v.set(0)

    def confirm_selection(self):
        chosen = [t for t, v in self.vars if v.get() == 1]
        if not chosen:
            messagebox.showwarning("No Tables Picked", "Please select at least 1 table to upload.", parent=self.popup)
            return
        self.parent.apply_upload_tables_selection(chosen)
        self.popup.destroy()


class GlowingProgressBar(tk.Canvas):
    """Animated neon-glow Canvas progress bar with sweeping shimmer highlight."""

    _THEMES = {
        "blue": ("#1D4ED8", "#3B82F6", "#93C5FD", "#EFF6FF"),
        "emerald": ("#047857", "#10B981", "#6EE7B7", "#ECFDF5"),
    }

    def __init__(self, parent, height: int = 11, track_bg: str = "#1E293B", variable: tk.DoubleVar | None = None):
        super().__init__(parent, height=height, bg=track_bg, highlightthickness=0, bd=0)
        self._track_bg = track_bg
        self._var = variable
        self._theme = "blue"
        self._target_pct = 0.0
        self._display_pct = 0.0
        self._shimmer_pos = 0.0
        self._animating = False
        self._after_id: str | None = None
        self.bind("<Configure>", lambda _e: self._redraw())
        self._redraw()

    def set_progress(self, pct: float):
        self._target_pct = max(0.0, min(100.0, float(pct)))
        if self._var is not None:
            self._var.set(self._target_pct)
        if not self._animating:
            self._display_pct = self._target_pct
        self._redraw()

    def start_glow(self, theme: str = "blue", initial_pct: float = 6.0):
        self._theme = theme if theme in self._THEMES else "blue"
        self._target_pct = max(0.0, float(initial_pct))
        self._display_pct = self._target_pct
        self._shimmer_pos = 0.0
        self._animating = True
        if self._after_id is None:
            self._tick()

    def stop_glow(self, final_pct: float = 100.0):
        self._animating = False
        if self._after_id is not None:
            try:
                self.after_cancel(self._after_id)
            except tk.TclError:
                pass
            self._after_id = None
        self._target_pct = max(0.0, min(100.0, float(final_pct)))
        self._display_pct = self._target_pct
        if self._var is not None:
            self._var.set(self._target_pct)
        self._redraw()

    def _tick(self):
        if not self._animating or not self.winfo_exists():
            self._after_id = None
            return
        if self._target_pct > self._display_pct:
            self._display_pct += max(0.6, (self._target_pct - self._display_pct) * 0.22)
        elif self._display_pct < min(94.0, self._target_pct + 9.0):
            # Subtle alive creep during long SQL batches so bar never feels frozen
            self._display_pct += 0.12
        self._display_pct = min(100.0, self._display_pct)
        self._shimmer_pos = (self._shimmer_pos + 0.032) % 1.35
        self._redraw()
        self._after_id = self.after(33, self._tick)

    def _redraw(self):
        if not self.winfo_exists():
            return
        self.delete("all")
        w = max(self.winfo_width(), 20)
        h = max(int(self["height"]), 8)
        self.create_rectangle(0, 0, w, h, fill=self._track_bg, outline="")

        pct = max(0.0, min(100.0, self._display_pct))
        if pct <= 0.2:
            return

        fill_w = max(8, int(w * (pct / 100.0)))
        halo_c, fill_c, shimmer_c, orb_c = self._THEMES.get(self._theme, self._THEMES["blue"])

        # Soft outer glow halo + bright core fill
        self.create_rectangle(0, 0, fill_w, h, fill=halo_c, outline="")
        pad_y = 1 if h >= 8 else 0
        self.create_rectangle(0, pad_y, fill_w, h - pad_y, fill=fill_c, outline="")

        # Moving glowing shimmer sweep + leading-edge orb when active
        if self._animating and fill_w > 18:
            band_w = max(28, int(fill_w * 0.28))
            sx = int((fill_w + band_w) * (self._shimmer_pos / 1.35)) - band_w
            x1 = max(0, sx)
            x2 = min(fill_w, sx + band_w)
            if x2 > x1 + 2:
                self.create_rectangle(x1, pad_y, x2, h - pad_y, fill=shimmer_c, outline="")
            orb_x1 = max(0, fill_w - 7)
            self.create_rectangle(orb_x1, pad_y, fill_w, h - pad_y, fill=orb_c, outline="")


class App:
    """Clean, friendly desktop tool for EmTrack (.mdb) uploads and CSV/SQLite exports."""

    def __init__(self, master: tk.Tk):
        self.master = master
        self.master.wm_title("EmTrack Data Migration")
        self.master.geometry("1200x750")
        self.master.minsize(1100, 690)
        self.master.configure(bg="#EEF2F7")

        self.base_dir = Path(__file__).resolve().parent
        self.logs_dir = self.base_dir / "Logs"
        self.azure_cfg_path = self.base_dir / "Azure.txt"

        self.files: list[str] = []
        self.tables: list[str] = []
        self.mdb_tables_found: list[str] = []
        self.selected_upload_tables: list[str] = list(TARGET_TABLES)
        self.table = ""
        self.columns: list[str] = []
        self.profiles: list[dict] = []
        self.active_baseline: dict | None = None
        self.last_report: dict | None = None
        self._busy = False
        self._ui_queue: queue.Queue = queue.Queue()

        self._step_file_ready = False
        self._step_conn_tested = False
        self._step_preview_done = False
        self._step_upload_done = False
        self._guided_popup: tk.Toplevel | None = None

        # Simple, friendly UI labels & KPI counters
        self.file_display_var = tk.StringVar(value="No file picked yet")
        self.file_meta_var = tk.StringVar(value="Click 'Choose File...' to pick your EmTrack (.mdb) file.")
        self.upload_tables_var = tk.StringVar(value=f"Tables: All {len(TARGET_TABLES)} selected (Optional)")
        self.profile_label_var = tk.StringVar(value="")
        self.profile_meta_var = tk.StringVar(value="Pick an Access file in Step 1 first to unlock database selection.")
        self.inline_guide_1_var = tk.StringVar(value="Start here: Click 'Choose File...' to pick your Access (.mdb) file.")
        self.inline_guide_2_var = tk.StringVar(value="Complete Step 1 first to unlock database selection.")
        self.inline_guide_3_var = tk.StringVar(value="Complete Step 2-3 (Test Connection) first to unlock Preview & Upload.")
        self.inline_guide_4_var = tk.StringVar(value="")
        self.review_meta_var = tk.StringVar(value="Run 'Test Connection' or '1. Preview First' to review table counts here.")
        self.conn_badge_var = tk.StringVar(value="Not Connected")
        self.progress_text_var = tk.StringVar(value="Ready")
        self.progress_pct_var = tk.DoubleVar(value=0.0)
        self.progress_pct_lbl_var = tk.StringVar(value="0%")
        self.loader_elapsed_var = tk.StringVar(value="0s")
        self._busy_started_at: float = 0.0
        self._loader_hide_token: int = 0
        self._dot_phase: bool = False
        self.kpi_before_var = tk.StringVar(value="0")
        self.kpi_ready_var = tk.StringVar(value="-")
        self.kpi_skipped_var = tk.StringVar(value="-")
        self.kpi_added_var = tk.StringVar(value="-")

        self._configure_styles()
        self._build_ui()
        self.reload_secret_profiles()
        self.master.after(100, self._poll_queue)
        self.master.after(300, self._show_initial_guide_if_visible)

    def _configure_styles(self):
        style = ttk.Style(self.master)
        try:
            style.theme_use("clam")
        except Exception:
            pass

        style.configure("Treeview", font=("Segoe UI", 10), rowheight=27, background="#FFFFFF", fieldbackground="#FFFFFF", borderwidth=0)
        style.configure("Treeview.Heading", font=("Segoe UI", 9, "bold"), background="#E2E8F0", foreground="#0F172A", relief="flat", padding=(6, 5))
        style.map("Treeview", background=[("selected", "#DBEAFE")], foreground=[("selected", "#1E3A8A")])

        style.configure("Blue.TButton", font=("Segoe UI", 9, "bold"), padding=(12, 7), background="#2563EB", foreground="#FFFFFF", borderwidth=0)
        style.map("Blue.TButton", background=[("active", "#1D4ED8"), ("disabled", "#94A3B8")])

        style.configure("Emerald.TButton", font=("Segoe UI", 9, "bold"), padding=(12, 7), background="#059669", foreground="#FFFFFF", borderwidth=0)
        style.map("Emerald.TButton", background=[("active", "#047857"), ("disabled", "#94A3B8")])

        style.configure("Soft.TButton", font=("Segoe UI", 9), padding=(10, 6), background="#E2E8F0", foreground="#1E293B", borderwidth=0)
        style.map("Soft.TButton", background=[("active", "#CBD5E1"), ("disabled", "#F1F5F9")])

        style.configure("TCombobox", font=("Segoe UI", 10), padding=6)
        style.configure("Horizontal.TProgressbar", troughcolor="#E2E8F0", background="#059669", thickness=8, borderwidth=0)

    _BTN_PALETTES = {
        "blue": ("#2563EB", "#1D4ED8", "#FFFFFF", "bold"),
        "emerald": ("#059669", "#047857", "#FFFFFF", "bold"),
        "soft": ("#E2E8F0", "#CBD5E1", "#0F172A", "normal"),
        "ghost_dark": ("#1E293B", "#334155", "#FFFFFF", "bold"),
    }

    def _make_btn(self, parent, text: str, command, kind: str = "blue", padx: int = 14, pady: int = 7) -> tk.Button:
        bg, hover_bg, fg, weight = self._BTN_PALETTES.get(kind, self._BTN_PALETTES["blue"])
        btn = tk.Button(
            parent,
            text=text,
            command=command,
            font=("Segoe UI", 9, weight),
            bg=bg,
            fg=fg,
            activebackground=hover_bg,
            activeforeground=fg,
            disabledforeground="#94A3B8",
            relief="flat",
            bd=0,
            padx=padx,
            pady=pady,
            cursor="hand2",
        )
        btn._btn_kind = kind
        btn._current_bg = bg
        btn._current_hover = hover_bg
        btn.bind("<Enter>", lambda _e, b=btn: b.configure(bg=b._current_hover) if str(b["state"]) != "disabled" else None)
        btn.bind("<Leave>", lambda _e, b=btn: b.configure(bg=b._current_bg) if str(b["state"]) != "disabled" else None)
        return btn

    def _style_btn(self, btn: tk.Button, enabled: bool, kind: str | None = None):
        k = kind or getattr(btn, "_btn_kind", "soft")
        bg, hover_bg, fg, weight = self._BTN_PALETTES.get(k, self._BTN_PALETTES["soft"])
        btn._btn_kind = k
        if enabled:
            btn._current_bg = bg
            btn._current_hover = hover_bg
            btn.configure(
                state="normal",
                bg=bg,
                fg=fg,
                activebackground=hover_bg,
                activeforeground=fg,
                font=("Segoe UI", 9, weight),
                cursor="hand2",
            )
        else:
            btn._current_bg = "#F1F5F9"
            btn._current_hover = "#F1F5F9"
            btn.configure(
                state="disabled",
                bg="#F1F5F9",
                fg="#94A3B8",
                font=("Segoe UI", 9, "normal"),
                cursor="arrow",
            )

    def _build_ui(self):
        # Top Midnight Header + Subtle Accent Border
        hdr = tk.Frame(self.master, bg="#0F172A", height=54)
        hdr.pack(fill="x")
        hdr.pack_propagate(False)

        brand = tk.Frame(hdr, bg="#0F172A")
        brand.pack(side="left", padx=20)
        badge_dot = tk.Label(brand, text="ET", font=("Segoe UI", 10, "bold"), bg="#10B981", fg="#FFFFFF", padx=8, pady=4)
        badge_dot.pack(side="left", padx=(0, 12))

        title_wrap = tk.Frame(brand, bg="#0F172A")
        title_wrap.pack(side="left")
        tk.Label(
            title_wrap,
            text="EmTrack Data Migration",
            font=("Segoe UI", 14, "bold"),
            bg="#0F172A",
            fg="#FFFFFF",
            anchor="w",
        ).pack(anchor="w")
        tk.Label(
            title_wrap,
            text="Upload Access (.mdb) data to SQL Server / Azure, or export CSV & SQLite",
            font=("Segoe UI", 9),
            bg="#0F172A",
            fg="#94A3B8",
            anchor="w",
        ).pack(anchor="w")

        self.btn_guide = self._make_btn(hdr, "Help Guide", self.open_user_guide, kind="ghost_dark", padx=14, pady=6)
        self.btn_guide.pack(side="right", padx=(0, 20))

        self.conn_badge_lbl = tk.Label(
            hdr,
            textvariable=self.conn_badge_var,
            font=("Segoe UI", 9, "bold"),
            bg="#FEF3C7",
            fg="#92400E",
            padx=12,
            pady=5,
        )
        self.conn_badge_lbl.pack(side="right", padx=(0, 10))

        # Modern Segmented Navigation Bar
        nav_bar = tk.Frame(self.master, bg="#FFFFFF", height=42, highlightbackground="#DCE3EC", highlightthickness=1, bd=0)
        nav_bar.pack(fill="x")
        nav_bar.pack_propagate(False)

        nav_inner = tk.Frame(nav_bar, bg="#FFFFFF")
        nav_inner.pack(side="left", padx=20, fill="y")

        self._nav_buttons: dict[str, tk.Button] = {}
        for key, label in [
            ("upload", "1. Upload Setup"),
            ("review", "2. Review & Results"),
            ("tools", "3. CSV & SQLite Export"),
        ]:
            b = tk.Button(
                nav_inner,
                text=label,
                font=("Segoe UI", 10, "bold"),
                bg="#FFFFFF",
                fg="#64748B",
                activebackground="#EFF6FF",
                activeforeground="#1D4ED8",
                relief="flat",
                bd=0,
                padx=16,
                pady=4,
                cursor="hand2",
                command=lambda k=key: self.show_tab(k),
            )
            b.pack(side="left", padx=(0, 8), pady=4)
            self._nav_buttons[key] = b

        tk.Label(
            nav_bar,
            text="Credentials protected   |   Changes preview safely before upload",
            font=("Segoe UI", 9),
            bg="#FFFFFF",
            fg="#64748B",
        ).pack(side="right", padx=20)

        # Global Glowing Progress Banner (auto-shows on ANY tab while tasks run)
        self.global_loader_bar = tk.Frame(self.master, bg="#0F172A", highlightbackground="#334155", highlightthickness=1, bd=0)
        loader_inner = tk.Frame(self.global_loader_bar, bg="#0F172A")
        loader_inner.pack(fill="x", padx=20, pady=8)

        loader_top = tk.Frame(loader_inner, bg="#0F172A")
        loader_top.pack(fill="x", pady=(0, 5))
        self.loader_dot_lbl = tk.Label(loader_top, text="●", font=("Segoe UI", 11, "bold"), bg="#0F172A", fg="#34D399")
        self.loader_dot_lbl.pack(side="left", padx=(0, 8))
        tk.Label(loader_top, textvariable=self.progress_text_var, font=("Segoe UI", 10, "bold"), bg="#0F172A", fg="#FFFFFF", anchor="w").pack(side="left", fill="x", expand=True)
        tk.Label(loader_top, textvariable=self.loader_elapsed_var, font=("Segoe UI", 9), bg="#0F172A", fg="#94A3B8", padx=10).pack(side="right")
        self.loader_pct_badge = tk.Label(loader_top, textvariable=self.progress_pct_lbl_var, font=("Segoe UI", 9, "bold"), bg="#065F46", fg="#A7F3D0", padx=8, pady=1)
        self.loader_pct_badge.pack(side="right")

        self.glow_global_bar = GlowingProgressBar(loader_inner, height=11, track_bg="#1E293B")
        self.glow_global_bar.pack(fill="x")

        # Workspace Container hosting the 3 views cleanly
        self.workspace = tk.Frame(self.master, bg="#EEF2F7")
        self.workspace.pack(fill="both", expand=True, padx=16, pady=10)
        self.workspace.rowconfigure(0, weight=1)
        self.workspace.columnconfigure(0, weight=1)

        self.tab_upload = tk.Frame(self.workspace, bg="#EEF2F7")
        self.tab_review = tk.Frame(self.workspace, bg="#EEF2F7")
        self.tab_tools = tk.Frame(self.workspace, bg="#EEF2F7")
        self.tab_upload.grid(row=0, column=0, sticky="nsew")
        self.tab_review.grid(row=0, column=0, sticky="nsew")
        self.tab_tools.grid(row=0, column=0, sticky="nsew")

        self._build_upload_tab(self.tab_upload)
        self._build_review_tab(self.tab_review)
        self._build_tools_tab(self.tab_tools)
        self.show_tab("upload")

    def show_tab(self, tab_key: str):
        if tab_key == "tools":
            self.tab_tools.tkraise()
        elif tab_key == "review":
            self.tab_review.tkraise()
        else:
            tab_key = "upload"
            self.tab_upload.tkraise()
        for key, btn in self._nav_buttons.items():
            if key == tab_key:
                btn.configure(bg="#DBEAFE", fg="#1D4ED8")
            else:
                btn.configure(bg="#FFFFFF", fg="#64748B")

    def _make_card(self, parent, title: str, step_badge: str | None = None, badge_bg: str = "#DBEAFE", badge_fg: str = "#1D4ED8", expand: bool = False) -> tk.Frame:
        outer = tk.Frame(parent, bg="#FFFFFF", highlightbackground="#DCE3EC", highlightthickness=1, bd=0)
        outer.pack(fill="both" if expand else "x", expand=expand, pady=(0, 6))
        hdr = tk.Frame(outer, bg="#FFFFFF")
        hdr.pack(fill="x", padx=14, pady=(6, 4))
        badge_lbl = None
        if step_badge:
            badge_lbl = tk.Label(hdr, text=step_badge, font=("Segoe UI", 8, "bold"), bg=badge_bg, fg=badge_fg, padx=8, pady=2)
            badge_lbl.pack(side="left", padx=(0, 8))
        title_lbl = tk.Label(
            hdr,
            text=title,
            font=("Segoe UI", 10, "bold"),
            bg="#FFFFFF",
            fg="#0F172A",
            anchor="w",
        )
        title_lbl.pack(side="left")
        outer._badge_lbl = badge_lbl
        outer._hdr_frame = hdr
        outer._title_lbl = title_lbl
        outer._bg_targets = [outer, hdr, title_lbl]
        return outer

    def _build_upload_tab(self, parent: tk.Frame):
        # Compact 1-Row 5-Step Progress Strip
        guide_bar = tk.Frame(parent, bg="#FFFFFF", highlightbackground="#DCE3EC", highlightthickness=1, bd=0)
        guide_bar.pack(fill="x", pady=(0, 6))

        pills_row = tk.Frame(guide_bar, bg="#FFFFFF")
        pills_row.pack(fill="x", padx=12, pady=5)

        self._step_pills: dict[str, tk.Label] = {}
        step_defs = [
            ("file", "1. Upload File"),
            ("db", "2. Select DB"),
            ("conn", "3. Test Connection"),
            ("preview", "4. Preview First"),
            ("upload", "5. Review & Upload"),
        ]
        for idx, (skey, stext) in enumerate(step_defs):
            if idx > 0:
                tk.Label(pills_row, text="›", font=("Segoe UI", 10, "bold"), bg="#FFFFFF", fg="#94A3B8", padx=3).pack(side="left")
            pill = tk.Label(
                pills_row,
                text=stext,
                font=("Segoe UI", 8, "bold"),
                bg="#F1F5F9",
                fg="#64748B",
                padx=9,
                pady=3,
            )
            pill.pack(side="left")
            pill.bind("<Button-1>", lambda _e, sk=skey: self.open_guided_popup(stage_override=sk))
            pill.configure(cursor="hand2")
            self._step_pills[skey] = pill

        self.btn_what_next = self._make_btn(pills_row, "Step Guide ?", lambda: self.open_guided_popup(), kind="soft", padx=10, pady=2)
        self.btn_what_next.pack(side="right", padx=(6, 0))

        # Top Row: Balanced Step 1 & Step 2 Cards
        top_row = tk.Frame(parent, bg="#EEF2F7")
        top_row.pack(fill="x", pady=(0, 6))
        top_row.columnconfigure(0, weight=1, uniform="topcards")
        top_row.columnconfigure(1, weight=1, uniform="topcards")

        # Card 1: Pick Access File
        self.card_step1 = tk.Frame(top_row, bg="#EFF6FF", highlightbackground="#2563EB", highlightthickness=2, bd=0)
        self.card_step1.grid(row=0, column=0, sticky="nsew", padx=(0, 5))
        c1_hdr = tk.Frame(self.card_step1, bg="#EFF6FF")
        c1_hdr.pack(fill="x", padx=14, pady=(6, 4))
        self.badge_step1 = tk.Label(c1_hdr, text="STEP 1 • NEXT", font=("Segoe UI", 8, "bold"), bg="#2563EB", fg="#FFFFFF", padx=8, pady=2)
        self.badge_step1.pack(side="left", padx=(0, 8))
        c1_title = tk.Label(c1_hdr, text="Pick Your Access File (.mdb)", font=("Segoe UI", 10, "bold"), bg="#EFF6FF", fg="#0F172A")
        c1_title.pack(side="left")

        f_pill = tk.Frame(self.card_step1, bg="#FFFFFF", highlightbackground="#CBD5E1", highlightthickness=1, bd=0)
        f_pill.pack(fill="x", padx=14, pady=(0, 5))
        tk.Label(f_pill, textvariable=self.file_display_var, font=("Segoe UI", 10, "bold"), bg="#FFFFFF", fg="#0F172A", anchor="w").pack(fill="x", padx=10, pady=(3, 0))
        tk.Label(f_pill, textvariable=self.file_meta_var, font=("Segoe UI", 9), bg="#FFFFFF", fg="#64748B", anchor="w").pack(fill="x", padx=10, pady=(0, 3))

        f_btns = tk.Frame(self.card_step1, bg="#EFF6FF")
        f_btns.pack(fill="x", padx=14, pady=(0, 4))
        self.btn_browse = self._make_btn(f_btns, "Choose File...", self.file_select, kind="blue", padx=12, pady=4)
        self.btn_browse.pack(side="left", padx=(0, 8))
        self.btn_choose_tables = self._make_btn(f_btns, "Choose Tables...", self.choose_upload_tables, kind="soft", padx=10, pady=4)
        self.btn_choose_tables.pack(side="left", padx=(0, 8))
        c1_tbl_lbl = tk.Label(f_btns, textvariable=self.upload_tables_var, font=("Segoe UI", 8), bg="#EFF6FF", fg="#475569", anchor="w")
        c1_tbl_lbl.pack(side="left", fill="x", expand=True)

        self.inline_guide_1 = tk.Label(self.card_step1, textvariable=self.inline_guide_1_var, font=("Segoe UI", 8, "bold"), bg="#DBEAFE", fg="#1E3A8A", anchor="w", padx=10, pady=3)
        self.inline_guide_1.pack(fill="x", padx=14, pady=(0, 6))
        self.card_step1._bg_targets = [self.card_step1, c1_hdr, c1_title, f_btns, c1_tbl_lbl]
        self.card_step1._guide_lbl = self.inline_guide_1

        # Card 2: Pick Destination Database & Test Connection
        self.card_step2 = tk.Frame(top_row, bg="#FFFFFF", highlightbackground="#DCE3EC", highlightthickness=1, bd=0)
        self.card_step2.grid(row=0, column=1, sticky="nsew", padx=(5, 0))
        c2_hdr = tk.Frame(self.card_step2, bg="#FFFFFF")
        c2_hdr.pack(fill="x", padx=14, pady=(6, 4))
        self.badge_step2 = tk.Label(c2_hdr, text="STEP 2-3 • LOCKED", font=("Segoe UI", 8, "bold"), bg="#F1F5F9", fg="#64748B", padx=8, pady=2)
        self.badge_step2.pack(side="left", padx=(0, 8))
        c2_title = tk.Label(c2_hdr, text="Destination Database & Connection", font=("Segoe UI", 10, "bold"), bg="#FFFFFF", fg="#0F172A")
        c2_title.pack(side="left")

        d_pill = tk.Frame(self.card_step2, bg="#FFFFFF", highlightbackground="#CBD5E1", highlightthickness=1, bd=0)
        d_pill.pack(fill="x", padx=14, pady=(0, 5))
        self.combo_profile = ttk.Combobox(d_pill, textvariable=self.profile_label_var, state="disabled")
        self.combo_profile.pack(fill="x", padx=8, pady=(4, 2))
        self.combo_profile.bind("<<ComboboxSelected>>", lambda _e: self._on_profile_changed())
        tk.Label(d_pill, textvariable=self.profile_meta_var, font=("Segoe UI", 9), bg="#FFFFFF", fg="#64748B", anchor="w").pack(fill="x", padx=10, pady=(0, 3))

        d_btns = tk.Frame(self.card_step2, bg="#FFFFFF")
        d_btns.pack(fill="x", padx=14, pady=(0, 4))
        self.btn_test_conn = self._make_btn(d_btns, "Test Connection", self.test_connection_action, kind="soft", padx=12, pady=4)
        self.btn_test_conn.pack(side="left")

        self.inline_guide_2 = tk.Label(self.card_step2, textvariable=self.inline_guide_2_var, font=("Segoe UI", 8, "bold"), bg="#F1F5F9", fg="#64748B", anchor="w", padx=10, pady=3)
        self.inline_guide_2.pack(fill="x", padx=14, pady=(0, 6))
        self.card_step2._bg_targets = [self.card_step2, c2_hdr, c2_title, d_btns]
        self.card_step2._guide_lbl = self.inline_guide_2

        # Card 3: Preview, Review & Upload
        self.card_step3 = self._make_card(parent, "Preview, Review & Upload", step_badge="STEP 4-5 • LOCKED", badge_bg="#F1F5F9", badge_fg="#64748B")
        self.badge_step3 = self.card_step3._badge_lbl
        act_row = tk.Frame(self.card_step3, bg="#FFFFFF")
        act_row.pack(fill="x", padx=14, pady=(0, 5))

        self.btn_dry_run = self._make_btn(act_row, "1. Preview First (No Changes)", self.run_dry_run_audit, kind="blue", padx=14, pady=5)
        self.btn_dry_run.pack(side="left", padx=(0, 8))

        self.btn_migrate = self._make_btn(act_row, "2. Upload Data Now", self.run_live_migration, kind="emerald", padx=14, pady=5)
        self.btn_migrate.pack(side="left", padx=(0, 8))

        self.btn_verify = self._make_btn(act_row, "3. Check Live Counts", self.run_verify_only, kind="soft", padx=12, pady=5)
        self.btn_verify.pack(side="left", padx=(0, 8))

        self.btn_export_report = self._make_btn(act_row, "Save Excel Report", self.export_report_action, kind="soft", padx=12, pady=5)
        self.btn_export_report.configure(state="disabled")
        self.btn_export_report.pack(side="right")

        prog_row = tk.Frame(self.card_step3, bg="#FFFFFF")
        prog_row.pack(fill="x", padx=14, pady=(0, 4))
        self.progress_bar = GlowingProgressBar(prog_row, height=10, track_bg="#E2E8F0", variable=self.progress_pct_var)
        self.progress_bar.pack(side="left", fill="x", expand=True, padx=(0, 10))
        c3_pct_lbl = tk.Label(prog_row, textvariable=self.progress_pct_lbl_var, font=("Segoe UI", 9, "bold"), bg="#FFFFFF", fg="#0F172A", width=5, anchor="e")
        c3_pct_lbl.pack(side="right", padx=(0, 4))
        c3_prog_lbl = tk.Label(prog_row, textvariable=self.progress_text_var, font=("Segoe UI", 9, "bold"), bg="#FFFFFF", fg="#334155", width=34, anchor="e")
        c3_prog_lbl.pack(side="right")

        self.inline_guide_3 = tk.Label(self.card_step3, textvariable=self.inline_guide_3_var, font=("Segoe UI", 8, "bold"), bg="#F1F5F9", fg="#64748B", anchor="w", padx=10, pady=3)
        self.inline_guide_3.pack(fill="x", padx=14, pady=(0, 6))
        self.card_step3._bg_targets.extend([act_row, prog_row, c3_pct_lbl, c3_prog_lbl])
        self.card_step3._guide_lbl = self.inline_guide_3

        # Card 4: Live KPI Snapshot + Summary Notes + Jump to Full Review Tab
        self.card_step4 = self._make_card(parent, "Live Snapshot & Notes", step_badge="SUMMARY", badge_bg="#F1F5F9", badge_fg="#334155", expand=True)
        self.badge_step4 = self.card_step4._badge_lbl
        self.inline_guide_4 = tk.Label(self.card_step4._hdr_frame, textvariable=self.inline_guide_4_var, font=("Segoe UI", 8, "bold"), bg="#FFFFFF", fg="#1D4ED8", anchor="e")
        self.inline_guide_4.pack(side="right", padx=(0, 8))
        self.btn_open_review = self._make_btn(self.card_step4._hdr_frame, "Full Review ›", lambda: self.show_tab("review"), kind="blue", padx=12, pady=3)
        self.btn_open_review.pack(side="right")

        # 4 Metric Pills
        kpi_row = tk.Frame(self.card_step4, bg="#FFFFFF")
        kpi_row.pack(fill="x", padx=14, pady=(2, 8))
        self.card_step4._bg_targets.extend([kpi_row, self.inline_guide_4])
        self.card_step4._guide_lbl = None
        for k_idx in range(4):
            kpi_row.columnconfigure(k_idx, weight=1, uniform="kpis")

        kpi_specs = [
            (0, "DATABASE BEFORE", self.kpi_before_var, "#F8FAFC", "#0F172A"),
            (1, "READY TO UPLOAD", self.kpi_ready_var, "#EFF6FF", "#1D4ED8"),
            (2, "SKIPPED (REVIEW)", self.kpi_skipped_var, "#FFFBEB", "#B45309"),
            (3, "UPLOADED / ADDED", self.kpi_added_var, "#ECFDF5", "#047857"),
        ]
        for col_idx, lbl_txt, var, kbg, kfg in kpi_specs:
            box = tk.Frame(kpi_row, bg=kbg, highlightbackground="#E2E8F0", highlightthickness=1, bd=0)
            box.grid(row=0, column=col_idx, sticky="nsew", padx=(0 if col_idx == 0 else 5, 0 if col_idx == 3 else 5))
            tk.Label(box, text=lbl_txt, font=("Segoe UI", 8, "bold"), bg=kbg, fg="#64748B", anchor="w").pack(fill="x", padx=12, pady=(5, 0))
            tk.Label(box, textvariable=var, font=("Segoe UI", 13, "bold"), bg=kbg, fg=kfg, anchor="w").pack(fill="x", padx=12, pady=(1, 6))

        note_box = tk.Frame(self.card_step4, bg="#F8FAFC", highlightbackground="#E2E8F0", highlightthickness=1, bd=0)
        note_box.pack(fill="both", expand=True, padx=14, pady=(0, 10))
        note_hdr = tk.Frame(note_box, bg="#F8FAFC")
        note_hdr.pack(fill="x", padx=10, pady=(6, 0))
        tk.Label(note_hdr, text="Highlights (See '2. Review & Results' tab for the full table & row inspector):", font=("Segoe UI", 9, "bold"), bg="#F8FAFC", fg="#334155", anchor="w").pack(side="left")
        self.summary_text = tk.Text(note_box, height=3, font=("Segoe UI", 9), bg="#F8FAFC", fg="#1E293B", wrap="word", state="disabled", bd=0, padx=10, pady=6)
        self.summary_text.pack(fill="both", expand=True)

    def _build_review_tab(self, parent: tk.Frame):
        # Executive Top Bar inside Review & Results
        top_card = tk.Frame(parent, bg="#FFFFFF", highlightbackground="#DCE3EC", highlightthickness=1, bd=0)
        top_card.pack(fill="x", pady=(0, 6))
        top_inner = tk.Frame(top_card, bg="#FFFFFF")
        top_inner.pack(fill="x", padx=14, pady=8)

        left_meta = tk.Frame(top_inner, bg="#FFFFFF")
        left_meta.pack(side="left", fill="x", expand=True)
        hdr_line = tk.Frame(left_meta, bg="#FFFFFF")
        hdr_line.pack(fill="x")
        self.review_badge_lbl = tk.Label(hdr_line, text="REVIEW & RESULTS", font=("Segoe UI", 8, "bold"), bg="#DBEAFE", fg="#1D4ED8", padx=8, pady=2)
        self.review_badge_lbl.pack(side="left", padx=(0, 8))
        tk.Label(hdr_line, text="Detailed Table Review", font=("Segoe UI", 11, "bold"), bg="#FFFFFF", fg="#0F172A").pack(side="left")
        tk.Label(left_meta, textvariable=self.review_meta_var, font=("Segoe UI", 8), bg="#FFFFFF", fg="#475569", anchor="w").pack(fill="x", pady=(2, 0))

        right_acts = tk.Frame(top_inner, bg="#FFFFFF")
        right_acts.pack(side="right")
        self.btn_review_back = self._make_btn(right_acts, "‹ Setup", lambda: self.show_tab("upload"), kind="soft", padx=10, pady=5)
        self.btn_review_back.pack(side="left", padx=(0, 6))
        self.btn_review_upload = self._make_btn(right_acts, "2. Upload Data Now", self.run_live_migration, kind="emerald", padx=12, pady=5)
        self.btn_review_upload.pack(side="left", padx=(0, 6))
        self.btn_review_verify = self._make_btn(right_acts, "3. Check Counts", self.run_verify_only, kind="soft", padx=10, pady=5)
        self.btn_review_verify.pack(side="left", padx=(0, 6))
        self.btn_review_export = self._make_btn(right_acts, "Save Excel (.xlsx)", self.export_report_action, kind="soft", padx=10, pady=5)
        self.btn_review_export.pack(side="left")

        # 4 Large Executive KPI Cards with Accent Top Stripes
        kpi_row = tk.Frame(parent, bg="#EEF2F7")
        kpi_row.pack(fill="x", pady=(0, 6))
        for k_idx in range(4):
            kpi_row.columnconfigure(k_idx, weight=1, uniform="rev_kpis")

        rev_kpis = [
            (0, "#334155", "DATABASE BEFORE", self.kpi_before_var, "Starting SQL row total", "#0F172A"),
            (1, "#2563EB", "READY TO UPLOAD", self.kpi_ready_var, "Validated rows ready to insert", "#1D4ED8"),
            (2, "#D97706", "SKIPPED RECORDS", self.kpi_skipped_var, "Click any row below to inspect why", "#B45309"),
            (3, "#059669", "UPLOADED / ADDED", self.kpi_added_var, "Confirmed inserted records", "#047857"),
        ]
        for col_idx, stripe, title_t, var, sub_t, fg_c in rev_kpis:
            card = tk.Frame(kpi_row, bg="#FFFFFF", highlightbackground="#DCE3EC", highlightthickness=1, bd=0)
            card.grid(row=0, column=col_idx, sticky="nsew", padx=(0 if col_idx == 0 else 5, 0 if col_idx == 3 else 5))
            tk.Frame(card, bg=stripe, height=3).pack(fill="x")
            tk.Label(card, text=title_t, font=("Segoe UI", 8, "bold"), bg="#FFFFFF", fg="#64748B", anchor="w").pack(fill="x", padx=12, pady=(5, 0))
            tk.Label(card, textvariable=var, font=("Segoe UI", 14, "bold"), bg="#FFFFFF", fg=fg_c, anchor="w").pack(fill="x", padx=12, pady=(0, 0))
            tk.Label(card, text=sub_t, font=("Segoe UI", 8), bg="#FFFFFF", fg="#94A3B8", anchor="w").pack(fill="x", padx=12, pady=(0, 5))

        # Large Spacious Results Table Card
        tbl_card = tk.Frame(parent, bg="#FFFFFF", highlightbackground="#DCE3EC", highlightthickness=1, bd=0)
        tbl_card.pack(fill="both", expand=True, pady=(0, 6))

        tbl_hdr = tk.Frame(tbl_card, bg="#FFFFFF")
        tbl_hdr.pack(fill="x", padx=14, pady=(6, 4))
        tk.Label(tbl_hdr, text="Table-by-Table Comparison", font=("Segoe UI", 10, "bold"), bg="#FFFFFF", fg="#0F172A").pack(side="left")
        tk.Label(tbl_hdr, text="Click any row to inspect reasons below, or double-click for the full 50-row popup", font=("Segoe UI", 8), bg="#FFFFFF", fg="#64748B").pack(side="left", padx=(10, 0))
        self._make_btn(tbl_hdr, "Open Selected Row Popup", self.open_selected_row_info, kind="soft", padx=10, pady=2).pack(side="right")

        cols = ("table", "before", "ready", "skipped", "inserted", "after", "status", "info")
        tree_frame = tk.Frame(tbl_card, bg="#FFFFFF", highlightbackground="#CBD5E1", highlightthickness=1, bd=0)
        tree_frame.pack(fill="both", expand=True, padx=14, pady=(0, 8))

        self.tree = ttk.Treeview(tree_frame, columns=cols, show="headings", height=7)
        col_specs = [
            ("table", "Database Section", 140, "w"),
            ("before", "Before", 90, "center"),
            ("ready", "Ready to Add", 95, "center"),
            ("skipped", "Skipped", 80, "center"),
            ("inserted", "Added", 85, "center"),
            ("after", "Current Total", 100, "center"),
            ("status", "Verification Status", 160, "center"),
            ("info", "Info / Why?", 135, "center"),
        ]
        for key, title, width, anchor in col_specs:
            self.tree.heading(key, text=title)
            self.tree.column(key, width=width, anchor=anchor)

        tree_scroll = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=tree_scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        tree_scroll.pack(side="right", fill="y")

        self.tree.tag_configure("ok", background="#ECFDF5", foreground="#065F46")
        self.tree.tag_configure("warn", background="#FFFBEB", foreground="#92400E")
        self.tree.tag_configure("err", background="#FEF2F2", foreground="#991B1B")
        self.tree.tag_configure("muted", background="#F1F5F9", foreground="#64748B")
        self.tree.tag_configure("total", background="#E2E8F0", foreground="#0F172A", font=("Segoe UI", 10, "bold"))
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self._on_tree_select())
        self.tree.bind("<Double-1>", self._on_tree_double_click)
        self.tree.bind("<ButtonRelease-1>", self._on_tree_single_click)

        # Bottom Split Live Row Inspector Panel
        insp_card = tk.Frame(parent, bg="#FFFFFF", highlightbackground="#DCE3EC", highlightthickness=1, bd=0)
        insp_card.pack(fill="x")

        insp_grid = tk.Frame(insp_card, bg="#FFFFFF")
        insp_grid.pack(fill="x", padx=12, pady=6)
        insp_grid.columnconfigure(0, weight=1, uniform="insp")
        insp_grid.columnconfigure(1, weight=1, uniform="insp")

        left_box = tk.Frame(insp_grid, bg="#F8FAFC", highlightbackground="#E2E8F0", highlightthickness=1, bd=0)
        left_box.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        self.insp_left_hdr = tk.Label(left_box, text="SELECTED ROW EXPLANATION (Click any row above)", font=("Segoe UI", 8, "bold"), bg="#F8FAFC", fg="#334155", anchor="w")
        self.insp_left_hdr.pack(fill="x", padx=10, pady=(5, 2))
        self.inspector_reason_text = tk.Text(left_box, height=4, font=("Segoe UI", 9), bg="#F8FAFC", fg="#1E293B", wrap="word", state="disabled", bd=0, padx=10, pady=3)
        self.inspector_reason_text.pack(fill="both", expand=True)

        right_box = tk.Frame(insp_grid, bg="#F8FAFC", highlightbackground="#E2E8F0", highlightthickness=1, bd=0)
        right_box.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        self.insp_right_hdr = tk.Label(right_box, text="SAMPLE RECORD IDS / LEGACY DETAILS", font=("Segoe UI", 8, "bold"), bg="#F8FAFC", fg="#334155", anchor="w")
        self.insp_right_hdr.pack(fill="x", padx=10, pady=(5, 2))
        self.inspector_sample_text = tk.Text(right_box, height=4, font=("Segoe UI", 9), bg="#F8FAFC", fg="#1E293B", wrap="word", state="disabled", bd=0, padx=10, pady=3)
        self.inspector_sample_text.pack(fill="both", expand=True)

    def _build_tools_tab(self, parent: tk.Frame):
        # Selected File Reminder Bar
        top = self._make_card(parent, "Selected Access File (.mdb / .accdb)", step_badge="SOURCE FILE", badge_bg="#DBEAFE", badge_fg="#1D4ED8")
        row = tk.Frame(top, bg="#FFFFFF")
        row.pack(fill="x", padx=14, pady=(0, 12))
        self.btn_browse_tab2 = self._make_btn(row, "Choose File...", self.file_select, kind="blue", padx=14, pady=6)
        self.btn_browse_tab2.pack(side="left", padx=(0, 12))
        tk.Label(row, textvariable=self.file_display_var, font=("Segoe UI", 10, "bold"), bg="#FFFFFF", fg="#0F172A").pack(side="left", padx=(0, 12))
        tk.Label(row, textvariable=self.file_meta_var, font=("Segoe UI", 9), bg="#FFFFFF", fg="#64748B").pack(side="left")

        # 3 Feature Cards with Colored Accent Top Bars
        grid = tk.Frame(parent, bg="#EEF2F7")
        grid.pack(fill="x", pady=(2, 10))
        for col in (0, 1, 2):
            grid.columnconfigure(col, weight=1, uniform="toolcards")

        def _tool_card(col_idx: int, accent: str, tag_txt: str, title: str, desc: str, btn_text: str, cmd, btn_kind: str = "blue"):
            c = tk.Frame(grid, bg="#FFFFFF", highlightbackground="#DCE3EC", highlightthickness=1, bd=0)
            c.grid(row=0, column=col_idx, sticky="nsew", padx=(0 if col_idx == 0 else 6, 0 if col_idx == 2 else 6))
            tk.Frame(c, bg=accent, height=4).pack(fill="x")
            tk.Label(c, text=tag_txt, font=("Segoe UI", 8, "bold"), bg="#FFFFFF", fg=accent, anchor="w").pack(fill="x", padx=16, pady=(12, 2))
            tk.Label(c, text=title, font=("Segoe UI", 11, "bold"), bg="#FFFFFF", fg="#0F172A", anchor="w").pack(fill="x", padx=16, pady=(0, 6))
            tk.Label(c, text=desc, font=("Segoe UI", 9), bg="#FFFFFF", fg="#475569", anchor="w", justify="left", wraplength=270).pack(fill="x", padx=16, pady=(0, 16))
            b = self._make_btn(c, btn_text, cmd, kind=btn_kind, padx=16, pady=8)
            b.pack(fill="x", padx=16, pady=(0, 16))
            return b

        self.btn_csv_full = _tool_card(
            0,
            "#2563EB",
            "FULL EXPORT",
            "Export All Tables to CSV",
            "Convert all tables (or chosen tables) from your Access file into easy-to-open CSV spreadsheets inside the Tables folder.",
            "Export All to CSV",
            self.full_to_csv,
        )
        self.btn_csv_one = _tool_card(
            1,
            "#4F46E5",
            "SINGLE TABLE",
            "Export One Table to CSV",
            "Pick one specific table and choose only the columns you need, then save as a clean CSV file.",
            "Choose 1 Table (CSV)",
            self.table_to_csv,
        )
        self.btn_sqlite = _tool_card(
            2,
            "#059669",
            "OFFLINE COPY",
            "Save as Local SQLite File",
            "Save your Access file into a single offline Local.sqlite database file on your computer.",
            "Save Local.sqlite",
            self.add_to_database,
            btn_kind="emerald",
        )

        # Extra Utilities Card
        extra = self._make_card(parent, "Backup Counts, Settings & Saved Reports", step_badge="UTILITIES", badge_bg="#F1F5F9", badge_fg="#334155")
        ex_row = tk.Frame(extra, bg="#FFFFFF")
        ex_row.pack(fill="x", padx=14, pady=(2, 14))

        self.btn_baseline_audit = self._make_btn(ex_row, "Save Full Database Count (.xlsx)", self.run_full_baseline_audit, kind="emerald", padx=14, pady=7)
        self.btn_baseline_audit.pack(side="left", padx=(0, 10))

        self.btn_reload_cfg = self._make_btn(ex_row, "Reload Database Settings", self.reload_secret_profiles, kind="soft", padx=14, pady=7)
        self.btn_reload_cfg.pack(side="left", padx=(0, 10))

        self._make_btn(ex_row, "Open Reports & Logs Folder", self._open_logs_folder, kind="soft", padx=14, pady=7).pack(side="left")

        self._action_buttons = [
            self.btn_browse,
            self.btn_choose_tables,
            self.btn_browse_tab2,
            self.combo_profile,
            self.btn_test_conn,
            self.btn_baseline_audit,
            self.btn_reload_cfg,
            self.btn_dry_run,
            self.btn_migrate,
            self.btn_verify,
            self.btn_review_upload,
            self.btn_review_verify,
            self.btn_csv_full,
            self.btn_csv_one,
            self.btn_sqlite,
        ]

    def _set_summary(self, lines: list[str]):
        self.summary_text.configure(state="normal")
        self.summary_text.delete("1.0", "end")
        self.summary_text.insert("1.0", "\n".join(lines))
        self.summary_text.configure(state="disabled")

    def _style_card(self, card: tk.Frame, badge: tk.Label | None, state: str, badge_text: str):
        if state == "active":
            card_bg = "#EFF6FF"
            border_c = "#2563EB"
            border_w = 2
            guide_bg, guide_fg = "#DBEAFE", "#1E3A8A"
            if badge is not None:
                badge.configure(text=badge_text, bg="#2563EB", fg="#FFFFFF")
        elif state == "active_emerald":
            card_bg = "#ECFDF5"
            border_c = "#059669"
            border_w = 2
            guide_bg, guide_fg = "#D1FAE5", "#065F46"
            if badge is not None:
                badge.configure(text=badge_text, bg="#059669", fg="#FFFFFF")
        elif state == "done":
            card_bg = "#FFFFFF"
            border_c = "#10B981"
            border_w = 1
            guide_bg, guide_fg = "#ECFDF5", "#065F46"
            if badge is not None:
                badge.configure(text=badge_text, bg="#D1FAE5", fg="#065F46")
        else:
            card_bg = "#FFFFFF"
            border_c = "#DCE3EC"
            border_w = 1
            guide_bg, guide_fg = "#F1F5F9", "#64748B"
            if badge is not None:
                badge.configure(text=badge_text, bg="#F1F5F9", fg="#64748B")

        card.configure(highlightbackground=border_c, highlightthickness=border_w)
        for w in getattr(card, "_bg_targets", []):
            w.configure(bg=card_bg)
        glbl = getattr(card, "_guide_lbl", None)
        if glbl is not None:
            glbl.configure(bg=guide_bg, fg=guide_fg)

    def _current_guide_stage(self) -> str:
        if not self._step_file_ready:
            return "file"
        if not self.profiles:
            return "db"
        if not self._step_conn_tested:
            return "conn"
        if not self._step_preview_done:
            return "preview"
        if not self._step_upload_done:
            return "upload"
        return "done"

    def _refresh_guided_state(self):
        if self._busy:
            return

        has_profiles = bool(self.profiles)
        can_db = self._step_file_ready and has_profiles
        can_conn = can_db
        can_preview = can_conn and self._step_conn_tested
        can_upload = can_preview and self._step_preview_done
        can_verify = can_conn and self._step_conn_tested
        stage = self._current_guide_stage()

        # Conditional activation + primary CTA highlighting
        self._style_btn(self.btn_browse, True, kind="blue" if stage == "file" else "soft")
        self._style_btn(self.btn_choose_tables, self._step_file_ready, kind="soft")
        self.combo_profile.configure(state="readonly" if can_db else "disabled")
        self._style_btn(self.btn_test_conn, can_conn, kind="blue" if stage in ("db", "conn") else "soft")
        self._style_btn(self.btn_dry_run, can_preview, kind="blue" if stage == "preview" else "soft")
        self._style_btn(self.btn_migrate, can_upload, kind="emerald" if stage == "upload" else "soft")
        self._style_btn(self.btn_verify, can_verify, kind="blue" if stage == "done" else "soft")
        self._style_btn(self.btn_export_report, self.last_report is not None, kind="emerald" if (stage == "done" and self.last_report is not None) else "soft")

        # Sync Review & Results tab toolbar buttons & badge
        self._style_btn(self.btn_review_upload, can_upload, kind="emerald" if stage == "upload" else "soft")
        self._style_btn(self.btn_review_verify, can_verify, kind="blue" if stage == "done" else "soft")
        self._style_btn(self.btn_review_export, self.last_report is not None, kind="emerald" if (stage == "done" and self.last_report is not None) else "soft")
        self._style_btn(self.btn_open_review, True, kind="blue" if stage in ("upload", "done") else "soft")

        if stage == "upload":
            self.review_badge_lbl.configure(text="PREVIEW READY • STEP 5", bg="#D1FAE5", fg="#065F46")
            self._nav_buttons["review"].configure(text="2. Review & Results (Ready)")
        elif stage == "done":
            self.review_badge_lbl.configure(text="UPLOAD VERIFIED ✓", bg="#059669", fg="#FFFFFF")
            self._nav_buttons["review"].configure(text="2. Review & Results ✓")
        else:
            self.review_badge_lbl.configure(text="REVIEW & RESULTS", bg="#DBEAFE", fg="#1D4ED8")
            self._nav_buttons["review"].configure(text="2. Review & Results")

        # Keep Tab 2 tools enabled when idle
        for tb in (self.btn_browse_tab2, self.btn_baseline_audit, self.btn_reload_cfg, self.btn_csv_full, self.btn_csv_one, self.btn_sqlite):
            self._style_btn(tb, True)

        # Full-section highlights + inline per-section guide text
        if stage == "file":
            self._style_card(self.card_step1, self.badge_step1, "active", "STEP 1 • START HERE")
            self._style_card(self.card_step2, self.badge_step2, "locked", "STEP 2-3 • LOCKED")
            self._style_card(self.card_step3, self.badge_step3, "locked", "STEP 4-5 • LOCKED")
            self._style_card(self.card_step4, self.badge_step4, "locked", "OVERVIEW")
            self.inline_guide_1_var.set("Next: Click 'Choose File...' to pick your Access (.mdb) file.")
            self.inline_guide_2_var.set("Locked — Complete Step 1 first to choose database & test connection.")
            self.inline_guide_3_var.set("Locked — Complete Step 2-3 first to unlock Preview & Upload.")
            self.inline_guide_4_var.set("")
            if has_profiles:
                prof = self._get_selected_profile()
                mode_lbl = "Azure Cloud" if prof["connection_mode"] == "azure" else "SQL Server"
                self.profile_meta_var.set(f"Step 1 first -> Ready for {prof['database']} ({mode_lbl})")
        elif stage in ("db", "conn"):
            self._style_card(self.card_step1, self.badge_step1, "done", "STEP 1 • DONE ✓")
            self.inline_guide_1_var.set("✓ Access file loaded (you can pick tables via 'Choose Tables...' anytime).")
            if not has_profiles:
                self._style_card(self.card_step2, self.badge_step2, "active", "STEP 2 • SETUP NEEDED")
                self.inline_guide_2_var.set("Ask your administrator to configure destination database settings, then click Reload.")
            else:
                self._style_card(self.card_step2, self.badge_step2, "active", "STEP 2-3 • DO THIS NEXT")
                prof = self._get_selected_profile()
                mode_lbl = "Azure Cloud" if prof["connection_mode"] == "azure" else "SQL Server"
                self.profile_meta_var.set(f"Selected: {prof['database']} ({mode_lbl})")
                self.inline_guide_2_var.set("Next: Confirm destination database above, then click 'Test Connection'.")
            self._style_card(self.card_step3, self.badge_step3, "locked", "STEP 4-5 • LOCKED")
            self._style_card(self.card_step4, self.badge_step4, "locked", "OVERVIEW")
            self.inline_guide_3_var.set("Locked — Click 'Test Connection' in Step 2-3 first.")
            self.inline_guide_4_var.set("")
        elif stage == "preview":
            self._style_card(self.card_step1, self.badge_step1, "done", "STEP 1 • DONE ✓")
            self._style_card(self.card_step2, self.badge_step2, "done", "STEP 2-3 • CONNECTED ✓")
            self._style_card(self.card_step3, self.badge_step3, "active", "STEP 4 • DO THIS NEXT")
            self._style_card(self.card_step4, self.badge_step4, "locked", "OVERVIEW")
            self.inline_guide_1_var.set("✓ File loaded cleanly.")
            self.inline_guide_2_var.set("✓ Database connected and ready.")
            self.inline_guide_3_var.set("Next: Click '1. Preview First (No Changes)' to scan records safely before upload.")
            self.inline_guide_4_var.set("")
        elif stage == "upload":
            self._style_card(self.card_step1, self.badge_step1, "done", "STEP 1 • DONE ✓")
            self._style_card(self.card_step2, self.badge_step2, "done", "STEP 2-3 • CONNECTED ✓")
            self._style_card(self.card_step3, self.badge_step3, "active_emerald", "STEP 5 • UPLOAD READY")
            self._style_card(self.card_step4, self.badge_step4, "active", "REVIEW RESULTS BELOW")
            self.inline_guide_1_var.set("✓ File loaded cleanly.")
            self.inline_guide_2_var.set("✓ Database connected and ready.")
            self.inline_guide_3_var.set("Next: Review Ready vs Skipped counts below, then click '2. Upload Data Now'.")
            self.inline_guide_4_var.set("Click any row's 'Info / Why?' to inspect skipped records")
        else:
            self._style_card(self.card_step1, self.badge_step1, "done", "STEP 1 • DONE ✓")
            self._style_card(self.card_step2, self.badge_step2, "done", "STEP 2-3 • CONNECTED ✓")
            self._style_card(self.card_step3, self.badge_step3, "done", "UPLOAD COMPLETE ✓")
            self._style_card(self.card_step4, self.badge_step4, "done", "VERIFIED ✓")
            self.inline_guide_1_var.set("✓ File loaded cleanly.")
            self.inline_guide_2_var.set("✓ Database connected.")
            self.inline_guide_3_var.set("✓ All done! Use '3. Check Live Counts' or 'Save Excel Report' anytime.")
            self.inline_guide_4_var.set("All uploaded counts verified")

        # Update top 5-step pills
        done_map = {
            "file": self._step_file_ready,
            "db": self._step_file_ready and has_profiles,
            "conn": self._step_conn_tested,
            "preview": self._step_preview_done,
            "upload": self._step_upload_done,
        }
        active_key = stage
        for key, pill in self._step_pills.items():
            if done_map.get(key) and key != active_key:
                pill.configure(bg="#D1FAE5", fg="#065F46")
            elif key == active_key:
                bg_c = "#059669" if key == "upload" else "#2563EB"
                pill.configure(bg=bg_c, fg="#FFFFFF")
            elif done_map.get(key):
                pill.configure(bg="#D1FAE5", fg="#065F46")
            else:
                pill.configure(bg="#F1F5F9", fg="#94A3B8")

    def _set_progress_pct(self, pct: float):
        clamped = max(0.0, min(100.0, float(pct)))
        self.glow_global_bar.set_progress(clamped)
        self.progress_bar.set_progress(clamped)
        self.progress_pct_lbl_var.set(f"{int(round(self.glow_global_bar._display_pct))}%")

    def _schedule_hide_loader(self, delay_ms: int = 1600):
        self._loader_hide_token += 1
        token = self._loader_hide_token

        def _hide():
            if token == self._loader_hide_token and not self._busy and self.global_loader_bar.winfo_manager() == "pack":
                self.global_loader_bar.pack_forget()

        self.master.after(delay_ms, _hide)

    def _set_busy(self, busy: bool, status_text: str | None = None, theme: str = "blue", final_pct: float = 100.0):
        self._busy = busy
        if busy:
            self._loader_hide_token += 1
            self._busy_started_at = time.time()
            self.loader_elapsed_var.set("0s")
            self.progress_pct_lbl_var.set("6%")
            if theme == "emerald":
                self.loader_pct_badge.configure(bg="#065F46", fg="#A7F3D0")
                self.loader_dot_lbl.configure(fg="#34D399")
            else:
                self.loader_pct_badge.configure(bg="#1E3A8A", fg="#93C5FD")
                self.loader_dot_lbl.configure(fg="#60A5FA")
            if self.global_loader_bar.winfo_manager() != "pack":
                self.global_loader_bar.pack(fill="x", before=self.workspace)
            self.glow_global_bar.start_glow(theme=theme, initial_pct=6.0)
            self.progress_bar.start_glow(theme=theme, initial_pct=6.0)
            for b in self._action_buttons:
                if b is self.combo_profile:
                    b.configure(state="disabled")
                else:
                    self._style_btn(b, False)
            self._style_btn(self.btn_export_report, False)
            self._style_btn(self.btn_review_export, False)
        else:
            self.glow_global_bar.stop_glow(final_pct=final_pct)
            self.progress_bar.stop_glow(final_pct=final_pct)
            self.progress_pct_lbl_var.set(f"{int(round(final_pct))}%")
            self._refresh_guided_state()
            if final_pct >= 99.0:
                self._schedule_hide_loader(1600)
            else:
                self.global_loader_bar.pack_forget()
        if status_text is not None:
            self.progress_text_var.set(status_text)

    def _poll_queue(self):
        try:
            while True:
                kind, payload = self._ui_queue.get_nowait()
                if kind == "progress":
                    pct, msg = payload
                    self._set_progress_pct(pct)
                    self.progress_text_var.set(msg)
                elif kind == "done":
                    callback, result = payload
                    self._set_busy(False, final_pct=100.0)
                    callback(result)
                elif kind == "error":
                    title, err_msg = payload
                    self._set_busy(False, "Could not finish", final_pct=0.0)
                    self._set_summary([f"Something went wrong: {err_msg}"])
                    messagebox.showerror(title, err_msg)
        except queue.Empty:
            pass
        if self._busy:
            elapsed = max(0, int(time.time() - self._busy_started_at))
            self.loader_elapsed_var.set(f"{elapsed}s")
            self.progress_pct_lbl_var.set(f"{int(round(self.glow_global_bar._display_pct))}%")
            self._dot_phase = not self._dot_phase
            if self.glow_global_bar._theme == "emerald":
                self.loader_dot_lbl.configure(fg="#A7F3D0" if self._dot_phase else "#10B981")
            else:
                self.loader_dot_lbl.configure(fg="#93C5FD" if self._dot_phase else "#3B82F6")
        self.master.after(100, self._poll_queue)

    def _active_secret_values(self) -> list[str]:
        vals: list[str] = []
        for p in self.profiles:
            for k in ("password", "username", "server"):
                v = str(p.get(k, "") or "")
                if v:
                    vals.append(v)
        return vals

    def _run_bg(self, status_text: str, worker_fn, on_success, err_title: str = "Error", theme: str = "blue"):
        if self._busy:
            messagebox.showinfo("Please Wait", "Another task is currently running. Please wait until it finishes.")
            return
        self._set_busy(True, status_text, theme=theme)
        secret_snapshot = self._active_secret_values()

        def _runner():
            try:
                res = worker_fn()
                self._ui_queue.put(("done", (on_success, res)))
            except Exception as exc:
                safe_msg = redact_secrets(str(exc), secret_snapshot)
                self._ui_queue.put(("error", (err_title, safe_msg)))

        threading.Thread(target=_runner, daemon=True).start()

    def reload_secret_profiles(self):
        self.profiles = load_secret_db_profiles(self.base_dir)
        labels = [p["label"] for p in self.profiles]
        self.combo_profile.configure(values=labels)
        if labels:
            if self.profile_label_var.get() not in labels:
                self.profile_label_var.set(labels[0])
            self._on_profile_changed()
        else:
            self._step_conn_tested = False
            self._step_preview_done = False
            self._step_upload_done = False
            self.profile_label_var.set("No destination database configured")
            self.profile_meta_var.set("Please ask your administrator to configure database connections.")
            self._set_summary(["No database connections found. Check your configuration, then click 'Reload Database Settings'."])
            self._refresh_guided_state()

    def _get_selected_profile(self) -> dict:
        if not self.profiles:
            raise ValueError("No destination database is configured.")
        lbl = self.profile_label_var.get()
        for p in self.profiles:
            if p["label"] == lbl:
                return p
        return self.profiles[0]

    def _on_profile_changed(self):
        if not self.profiles:
            return
        prof = self._get_selected_profile()
        mode_lbl = "Azure Cloud" if prof["connection_mode"] == "azure" else "SQL Server"
        self.profile_meta_var.set(f"Ready: {prof['database']} ({mode_lbl}) — Credentials protected")
        self._step_conn_tested = False
        self._step_preview_done = False
        self._step_upload_done = False
        self.conn_badge_var.set("Not Checked")
        self.conn_badge_lbl.configure(bg="#FEF3C7", fg="#92400E")

        self.active_baseline = load_baseline_snapshot(prof["database"], self.logs_dir)
        if self.active_baseline:
            self._populate_baseline_counts(self.active_baseline)
            tot_rows = self.active_baseline.get("total_rows", 0)
            self._set_summary([
                f"Selected database: {prof['database']} ({mode_lbl}). Saved starting count loaded ({tot_rows:,} total records).",
                "Next: Pick your .mdb file in Step 1, then click 'Test Connection' in Step 2.",
            ])
        else:
            for item in self.tree.get_children():
                self.tree.delete(item)
            self._set_summary([
                f"Selected database: {prof['database']} ({mode_lbl}).",
                "Pick your .mdb file in Step 1, then click 'Test Connection' to verify the database.",
            ])
        self._refresh_guided_state()

    def _populate_baseline_counts(self, snapshot: dict):
        for item in self.tree.get_children():
            self.tree.delete(item)
        counts = snapshot.get("target_counts", {})
        total_before = sum(int(v or 0) for v in counts.values())
        self.kpi_before_var.set(f"{total_before:,}")
        self.kpi_ready_var.set("-")
        self.kpi_skipped_var.set("-")
        self.kpi_added_var.set("-")
        for tbl, cnt in counts.items():
            self.tree.insert(
                "",
                "end",
                values=(tbl, f"{cnt:,}", "-", "-", "-", f"{cnt:,}", "Current Count Loaded", "View Details"),
                tags=("ok",),
            )
        if counts:
            self.tree.insert(
                "",
                "end",
                values=(f"TOTAL ({len(counts)} Sections)", f"{total_before:,}", "-", "-", "-", f"{total_before:,}", "Starting Baseline", "—"),
                tags=("total",),
            )
        db_name = snapshot.get("database", "Database")
        self.review_meta_var.set(f"Database: {db_name}  |  Starting baseline loaded ({total_before:,} rows). Run '1. Preview First' to inspect Access file records.")
        self._set_inspector_text(
            "Baseline counts loaded cleanly.\nClick '1. Preview First (No Changes)' in Setup to analyze Access (.mdb) records.",
            "No skipped record samples yet (run Preview first).",
        )

    def test_connection_action(self):
        try:
            prof = self._get_selected_profile()
        except Exception as exc:
            messagebox.showwarning("Missing Settings", str(exc))
            return

        def _work():
            self._ui_queue.put(("progress", (30, f"Connecting to {prof['database']}...")))
            info = test_sql_connection(
                prof["server"], prof["username"], prof["password"], prof["database"], connection_mode=prof["connection_mode"]
            )
            base = load_baseline_snapshot(prof["database"], self.logs_dir)
            if base is None:
                self._ui_queue.put(("progress", (65, "Saving starting record counts...")))
                az = AzureSQL(prof["server"], prof["username"], prof["password"], prof["database"], connection_mode=prof["connection_mode"])
                az.setup()
                try:
                    base = audit_full_database_baseline(az)
                    save_baseline_snapshot(base, self.logs_dir)
                finally:
                    if getattr(az, "data_engine", None) is not None:
                        az.data_engine.dispose()
            return info, base

        def _done(payload):
            info, baseline = payload
            self.active_baseline = baseline
            self._step_conn_tested = True
            self._step_preview_done = False
            self._step_upload_done = False
            self.progress_pct_var.set(100)
            self.progress_text_var.set("Connected cleanly")
            self.conn_badge_var.set(f"Connected: {info['database']}")
            self.conn_badge_lbl.configure(bg="#ECFDF5", fg="#065F46")
            self._populate_baseline_counts(baseline)
            self._set_summary([
                f"Connected cleanly to {info['database']}!",
                "Next: Click '1. Preview First (No Changes)' in Step 4 to check your data safely.",
            ])
            self._refresh_guided_state()

        self._run_bg("Checking connection...", _work, _done, err_title="Connection Failed")

    def run_full_baseline_audit(self):
        try:
            prof = self._get_selected_profile()
        except Exception as exc:
            messagebox.showwarning("Missing Settings", str(exc))
            return

        def _work():
            self._ui_queue.put(("progress", (30, f"Counting all tables in {prof['database']}...")))
            az = AzureSQL(prof["server"], prof["username"], prof["password"], prof["database"], connection_mode=prof["connection_mode"])
            az.setup()
            try:
                snap = audit_full_database_baseline(az)
                save_baseline_snapshot(snap, self.logs_dir)
                xlsx_path = save_baseline_audit_xlsx(
                    snap,
                    str(self.logs_dir / f"Database_Count_{prof['database']}_{dt.datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"),
                )
                return snap, str(xlsx_path)
            finally:
                if getattr(az, "data_engine", None) is not None:
                    az.data_engine.dispose()

        def _done(payload):
            snap, xlsx_path = payload
            self.active_baseline = snap
            self.progress_pct_var.set(100)
            self.progress_text_var.set("Excel count saved")
            self._populate_baseline_counts(snap)
            self._set_summary([f"Saved complete {snap['total_tables']}-table count ({snap['total_rows']:,} records) to: {xlsx_path}"])
            messagebox.showinfo(
                "Count Saved",
                f"Database: {snap['database']}\n"
                f"Tables Counted: {snap['total_tables']}\n"
                f"Total Records: {snap['total_rows']:,}\n\n"
                f"Saved Excel file:\n{xlsx_path}",
            )

        self._run_bg("Saving full database count...", _work, _done, err_title="Could Not Count Database")

    def file_select(self):
        selected = filedialog.askopenfilenames(
            filetypes=(("Access Database Files", "*.mdb *.accdb"), ("All files", "*.*"))
        )
        if not selected:
            return
        self.files = list(selected)
        first = self.files[0]
        extra = f" (+{len(self.files) - 1} more)" if len(self.files) > 1 else ""
        self.file_display_var.set(f"{os.path.basename(first)}{extra}")
        self.file_meta_var.set("Reading file...")

        def _work():
            return list_mdb_tables(first)

        def _done(tbls: list[str]):
            self.mdb_tables_found = tbls
            self._step_file_ready = True
            self._step_preview_done = False
            self._step_upload_done = False
            self.progress_pct_var.set(100)
            self.progress_text_var.set("File ready")
            self.file_meta_var.set(f"Ready ({len(tbls)} tables found inside)")
            self._refresh_guided_state()

        self._run_bg("Reading Access file...", _work, _done, err_title="Cannot Open File")

    def apply_upload_tables_selection(self, chosen: list[str]):
        self.selected_upload_tables = [t for t in TARGET_TABLES if t in set(chosen)]
        self._step_preview_done = False
        self._step_upload_done = False
        if len(self.selected_upload_tables) == len(TARGET_TABLES):
            self.upload_tables_var.set(f"Tables: All {len(TARGET_TABLES)} selected (Optional)")
        else:
            self.upload_tables_var.set(
                f"Tables: {len(self.selected_upload_tables)} of {len(TARGET_TABLES)} selected ({', '.join(self.selected_upload_tables)})"
            )
        self._refresh_guided_state()

    def choose_upload_tables(self):
        popup = UploadTablesPopup(self, self.selected_upload_tables, self.mdb_tables_found)
        return popup

    def _require_mdb_and_profile(self) -> tuple[str, dict]:
        if not self.files:
            raise ValueError("Please click 'Choose File...' first and select your .mdb file.")
        return self.files[0], self._get_selected_profile()

    def run_dry_run_audit(self):
        try:
            mdb_path, prof = self._require_mdb_and_profile()
        except Exception as exc:
            messagebox.showwarning("Step Missing", str(exc))
            return

        chosen_tables = list(self.selected_upload_tables)

        def _work():
            az = AzureSQL(prof["server"], prof["username"], prof["password"], prof["database"], connection_mode=prof["connection_mode"])
            az.setup()
            try:
                conn = open_mdb_connection(mdb_path)
                try:
                    reader = make_mdb_reader(conn)
                    res = run_schema_migration(
                        read_table_fn=reader,
                        azure=az,
                        dry_run=True,
                        selected_tables=chosen_tables,
                        progress_cb=lambda step, total, _m: self._ui_queue.put(
                            ("progress", (max(8, int((step / max(1, total)) * 96)), _m or "Checking data safely (no changes)..."))
                        ),
                    )
                finally:
                    conn.close()
                snap = load_baseline_snapshot(prof["database"], self.logs_dir)
                if snap is None:
                    snap = audit_full_database_baseline(az)
                    save_baseline_snapshot(snap, self.logs_dir)
                return res, snap
            finally:
                if getattr(az, "data_engine", None) is not None:
                    az.data_engine.dispose()

        def _done(payload):
            res, snap = payload
            self.active_baseline = snap
            self.last_report = res
            self._step_preview_done = True
            self._step_upload_done = False
            self.progress_pct_var.set(100)
            self.progress_text_var.set("Preview done (0 records changed)")
            self._render_migration_result(res, is_dry_run=True)
            self._refresh_guided_state()
            total_ready = sum(r["ready_count"] for r in res["table_reports"])
            total_skip = sum(r["skipped_count"] for r in res["table_reports"])
            self.progress_text_var.set(f"Preview ready: {total_ready:,} ready, {total_skip:,} skipped")
            self.show_tab("review")

        self._run_bg("Checking file safely...", _work, _done, err_title="Preview Failed")

    def run_live_migration(self):
        try:
            mdb_path, prof = self._require_mdb_and_profile()
        except Exception as exc:
            messagebox.showwarning("Step Missing", str(exc))
            return

        if not self._step_preview_done:
            ok_no_preview = messagebox.askyesno(
                "Preview Recommended",
                "You have not run '1. Preview First' yet.\n\n"
                "Do you want to upload anyway without previewing?",
            )
            if not ok_no_preview:
                return

        confirm = messagebox.askyesno(
            "Confirm Upload",
            f"Upload data from '{os.path.basename(mdb_path)}' into:\n"
            f"Database: {prof['database']}?\n\n"
            "If any problem happens during upload, all changes undo automatically.",
        )
        if not confirm:
            return

        chosen_tables = list(self.selected_upload_tables)

        def _work():
            az = AzureSQL(prof["server"], prof["username"], prof["password"], prof["database"], connection_mode=prof["connection_mode"])
            az.setup()
            try:
                snap = load_baseline_snapshot(prof["database"], self.logs_dir)
                if snap is None:
                    snap = audit_full_database_baseline(az)
                    save_baseline_snapshot(snap, self.logs_dir)

                conn = open_mdb_connection(mdb_path)
                try:
                    reader = make_mdb_reader(conn)
                    res = run_schema_migration(
                        read_table_fn=reader,
                        azure=az,
                        dry_run=False,
                        rollback_only=False,
                        selected_tables=chosen_tables,
                        progress_cb=lambda step, total, _m: self._ui_queue.put(
                            ("progress", (max(8, int((step / max(1, total)) * 96)), _m or "Uploading & verifying records..."))
                        ),
                    )
                finally:
                    conn.close()
                return res, snap
            finally:
                if getattr(az, "data_engine", None) is not None:
                    az.data_engine.dispose()

        def _done(payload):
            res, snap = payload
            self.active_baseline = snap
            self.last_report = res
            self._step_upload_done = True
            self.progress_pct_var.set(100)
            self.progress_text_var.set("Upload complete & verified")
            self._render_migration_result(res, is_dry_run=False)
            self._refresh_guided_state()
            self.show_tab("review")
            if self.master.winfo_viewable():
                self.show_upload_success_greeting(res)

        self._run_bg("Uploading data safely...", _work, _done, err_title="Upload Failed", theme="emerald")

    def run_verify_only(self):
        try:
            prof = self._get_selected_profile()
        except Exception as exc:
            messagebox.showwarning("Missing Settings", str(exc))
            return

        def _work():
            self._ui_queue.put(("progress", (40, f"Checking live counts in {prof['database']}...")))
            az = AzureSQL(prof["server"], prof["username"], prof["password"], prof["database"], connection_mode=prof["connection_mode"])
            az.setup()
            try:
                baseline = load_baseline_snapshot(prof["database"], self.logs_dir)
                before_counts = baseline.get("target_counts", {}) if baseline else None
                ver = verify_sql_migration(az, before_counts=before_counts)

                table_reports = []
                for chk in ver["table_checks"]:
                    b_val = chk["before_count"] if chk["before_count"] is not None else chk["after_count"]
                    a_val = chk["after_count"]
                    table_reports.append(
                        {
                            "table": chk["table"],
                            "ready_count": 0,
                            "skipped_count": 0,
                            "inserted_count": max(0, a_val - b_val),
                            "live_before_count": b_val,
                            "live_after_count": a_val,
                        }
                    )
                report = {
                    "dry_run": False,
                    "verify_only": True,
                    "server": ver["server"],
                    "database": ver["database"],
                    "table_reports": table_reports,
                    "schema_audit": ver["schema_audit"],
                    "unmapped_lookups": {},
                    "verification": ver,
                }
                return report, baseline
            finally:
                if getattr(az, "data_engine", None) is not None:
                    az.data_engine.dispose()

        def _done(payload):
            res, baseline = payload
            self.active_baseline = baseline
            self.last_report = res
            self.progress_pct_var.set(100)
            self.progress_text_var.set("Live counts checked")
            self._render_migration_result(res, is_dry_run=False)
            self.show_tab("review")

        self._run_bg("Checking live database counts...", _work, _done, err_title="Check Failed")

    def _render_migration_result(self, res: dict, is_dry_run: bool):
        for item in self.tree.get_children():
            self.tree.delete(item)

        self.conn_badge_var.set(f"Connected: {res['database']}")
        self.conn_badge_lbl.configure(bg="#ECFDF5", fg="#065F46")

        verify_map = {v["table"]: v for v in res.get("verification", {}).get("table_checks", [])}
        baseline_counts = (self.active_baseline or {}).get("target_counts", {})

        total_ins = 0
        total_ready = 0
        total_skip = 0

        for rep in res.get("table_reports", []):
            tbl = rep["table"]
            ver = verify_map.get(tbl, {})
            before_val = baseline_counts.get(tbl, rep.get("live_before_count", 0))
            after_val = rep.get("live_after_count", before_val)
            delta_val = after_val - before_val

            total_ins += rep.get("inserted_count", 0)
            total_ready += rep.get("ready_count", 0)
            total_skip += rep.get("skipped_count", 0)

            if rep.get("excluded"):
                st_txt = "Not Selected (0 changed)"
                tag = "muted"
                info_txt = "Excluded by User"
            elif res.get("verify_only"):
                st_txt = f"Matched (+{delta_val:,})" if delta_val > 0 else "Matched (No new rows)"
                tag = "ok"
                info_txt = "View Details"
            elif is_dry_run:
                st_txt = "Ready (No changes yet)" if rep["skipped_count"] == 0 else "Ready (Some skipped)"
                tag = "ok" if rep["skipped_count"] == 0 else "warn"
                info_txt = f"Why Skipped? ({rep['skipped_count']:,})" if rep["skipped_count"] > 0 else "All Good (View)"
            else:
                st_txt = f"Verified (+{rep.get('inserted_count', 0):,})" if ver.get("status") == "verified" else "Check Needed"
                tag = "ok" if ver.get("status") == "verified" else "err"
                if rep.get("skipped_count", 0) > 0:
                    info_txt = f"Why Skipped? ({rep['skipped_count']:,})"
                elif tag == "err":
                    info_txt = "View Error Info"
                else:
                    info_txt = "All Good (View)"

            self.tree.insert(
                "",
                "end",
                values=(
                    tbl,
                    f"{before_val:,}",
                    "-" if res.get("verify_only") else f"{rep.get('ready_count', 0):,}",
                    "-" if res.get("verify_only") else f"{rep.get('skipped_count', 0):,}",
                    "-" if is_dry_run else f"{rep.get('inserted_count', 0):,}",
                    f"{after_val:,}",
                    st_txt,
                    info_txt,
                ),
                tags=(tag,),
            )

        notes = []
        total_before_sum = sum(
            baseline_counts.get(r["table"], r.get("live_before_count", 0))
            for r in res.get("table_reports", [])
        )
        total_after_sum = sum(r.get("live_after_count", baseline_counts.get(r["table"], r.get("live_before_count", 0))) for r in res.get("table_reports", []))
        self.kpi_before_var.set(f"{total_before_sum:,}")
        self.kpi_ready_var.set("-" if res.get("verify_only") else f"{total_ready:,}")
        self.kpi_skipped_var.set("-" if res.get("verify_only") else f"{total_skip:,}")

        sec_cnt = len(res.get("table_reports", []))
        if sec_cnt > 0:
            self.tree.insert(
                "",
                "end",
                values=(
                    f"TOTAL ({sec_cnt} Sections)",
                    f"{total_before_sum:,}",
                    "-" if res.get("verify_only") else f"{total_ready:,}",
                    "-" if res.get("verify_only") else f"{total_skip:,}",
                    "-" if is_dry_run else f"{total_ins:,}",
                    f"{total_after_sum:,}",
                    "Preview Summary" if is_dry_run else ("Live Check Summary" if res.get("verify_only") else "Verified Summary"),
                    "—",
                ),
                tags=("total",),
            )

        src_name = os.path.basename(self.files[0]) if self.files else "Access Database"
        if res.get("verify_only"):
            total_net = sum(r["live_after_count"] - baseline_counts.get(r["table"], r.get("live_before_count", 0)) for r in res["table_reports"])
            self.kpi_added_var.set(f"+{total_net:,}")
            notes.append(f"Live Check Complete: Database '{res['database']}' has +{total_net:,} new records compared to the starting count.")
            self.review_meta_var.set(f"Database: {res['database']}  |  Mode: Live Verification  |  Net Change: +{total_net:,}")
        elif is_dry_run:
            self.kpi_added_var.set("0 (Preview)")
            notes.append(f"Preview Complete (0 changes made): {total_ready:,} records are ready to upload, {total_skip:,} skipped.")
            self.review_meta_var.set(f"Database: {res['database']}  |  Source: {src_name}  |  Mode: Safe Preview (0 changes written yet)")
        else:
            self.kpi_added_var.set(f"+{total_ins:,}")
            notes.append(f"Upload Complete: {total_ins:,} new records added to '{res['database']}' ({total_skip:,} skipped).")
            self.review_meta_var.set(f"Database: {res['database']}  |  Source: {src_name}  |  Mode: Upload Complete (+{total_ins:,} verified)")

        unmapped = res.get("unmapped_lookups") or {}
        for k, vals in unmapped.items():
            notes.append(f"Note — Unknown {k} names ({len(vals)}): {', '.join(vals[:12])}")
        if not unmapped and is_dry_run:
            notes.append("All column names and reference lists matched cleanly.")

        self._set_summary(notes)

        # Auto-select first row with skips (or first row) to populate Live Row Inspector immediately
        children = self.tree.get_children()
        if children:
            pick_id = children[0]
            for cid in children:
                cvals = self.tree.item(cid, "values")
                if cvals and not str(cvals[0]).startswith("TOTAL") and str(cvals[3]) not in ("0", "-"):
                    pick_id = cid
                    break
            self.tree.selection_set(pick_id)
            self._on_tree_select()

    def _set_inspector_text(self, reason_text: str, sample_text: str):
        for widget, content in ((self.inspector_reason_text, reason_text), (self.inspector_sample_text, sample_text)):
            widget.configure(state="normal")
            widget.delete("1.0", "end")
            widget.insert("1.0", content)
            widget.configure(state="disabled")

    def _on_tree_select(self):
        sel = self.tree.selection()
        if not sel:
            return
        vals = self.tree.item(sel[0], "values")
        if not vals:
            return
        tbl = str(vals[0])
        if tbl.startswith("TOTAL"):
            self.insp_left_hdr.configure(text="OVERALL SUMMARY ACROSS ALL SECTIONS")
            self.insp_right_hdr.configure(text="NEXT ACTIONS")
            self._set_inspector_text(
                f"Totals: Before {vals[1]}  |  Ready {vals[2]}  |  Skipped {vals[3]}  |  Added {vals[4]}  |  After {vals[5]}",
                "Click any individual table row above to inspect specific skip reasons or sample legacy IDs.",
            )
            return

        self.insp_left_hdr.configure(text=f"{tbl.upper()} — EXPLANATION & COLUMN CHECK")
        self.insp_right_hdr.configure(text=f"{tbl.upper()} — SAMPLE RECORDS / DETAILS")

        rep = None
        audit_info = None
        unmapped = {}
        if self.last_report:
            unmapped = self.last_report.get("unmapped_lookups") or {}
            rep = next((r for r in self.last_report.get("table_reports", []) if r.get("table") == tbl), None)
            audit_info = next((a for a in self.last_report.get("schema_audit", []) if a.get("table") == tbl), None)

        reason_lines: list[str] = []
        if audit_info:
            reason_lines.append(f"Column Alignment: {audit_info.get('excel_column_count', '-')} / {audit_info.get('live_column_count', '-')} ({str(audit_info.get('status', 'ok')).upper()})")
        if rep:
            if rep.get("excluded"):
                reason_lines.append("Excluded by user via 'Choose Tables...' (0 records touched).")
            elif rep.get("skipped_count", 0) > 0:
                reason_lines.append(f"{rep['skipped_count']:,} record(s) skipped:")
                for item in (rep.get("skip_reasons") or [])[:4]:
                    friendly = self._explain_skip_reason(item["reason"], unmapped)
                    reason_lines.append(f"• {item['count']:,}: {friendly}")
            else:
                reason_lines.append("All valid records in this section matched cleanly with 0 skips!")
        else:
            reason_lines.append(f"Current database count: {vals[1]} (Run '1. Preview First' to check Access file records).")

        sample_lines: list[str] = []
        if rep and (rep.get("skipped_samples") or []):
            samples = rep.get("skipped_samples") or []
            for s in samples[:8]:
                lbl = s.get("label") or s.get("legacy_id") or "(blank)"
                sample_lines.append(f"• {lbl}  ->  {s.get('reason', '')}")
            if len(samples) > 8:
                sample_lines.append(f"... +{len(samples) - 8} more (click 'Open Selected Row Popup' above to view all).")
        elif rep and rep.get("skipped_count", 0) > 0:
            sample_lines.append("Double-click this row or click 'Open Selected Row Popup' to view full skip details.")
        else:
            sample_lines.append("No skipped records for this section.")

        self._set_inspector_text("\n".join(reason_lines), "\n".join(sample_lines))

    def _on_tree_double_click(self, event):
        row_id = self.tree.identify_row(event.y)
        if not row_id:
            return
        vals = self.tree.item(row_id, "values")
        if vals and not str(vals[0]).startswith("TOTAL"):
            self.open_row_info_popup(str(vals[0]))

    def _on_tree_single_click(self, event):
        col = self.tree.identify_column(event.x)
        row_id = self.tree.identify_row(event.y)
        if col == "#8" and row_id:
            vals = self.tree.item(row_id, "values")
            if vals and not str(vals[0]).startswith("TOTAL"):
                self.open_row_info_popup(str(vals[0]))

    def open_selected_row_info(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("Pick a Row First", "Click any row in the Results table first, then click 'Open Selected Row Popup'.")
            return None
        vals = self.tree.item(sel[0], "values")
        if not vals or str(vals[0]).startswith("TOTAL"):
            messagebox.showinfo("Pick a Section Row", "Please select a specific database table row (not the TOTAL row).")
            return None
        return self.open_row_info_popup(str(vals[0]))

    def show_upload_success_greeting(self, res: dict):
        """Show a polished celebratory greeting modal after a successful live upload."""
        win = tk.Toplevel(self.master)
        win.wm_title("Upload Successful — Congratulations!")
        win.geometry("480x310")
        win.resizable(False, False)
        win.configure(bg="#FFFFFF")
        win.transient(self.master)

        total_ins = sum(r.get("inserted_count", 0) for r in res.get("table_reports", []))
        total_skip = sum(r.get("skipped_count", 0) for r in res.get("table_reports", []))
        verified_cnt = sum(
            1 for v in res.get("verification", {}).get("table_checks", []) if v.get("status") == "verified"
        )
        total_tables = len(res.get("table_reports", []))
        src_name = os.path.basename(self.files[0]) if self.files else "your Access file"

        hero = tk.Frame(win, bg="#059669", height=74)
        hero.pack(fill="x")
        hero.pack_propagate(False)
        tk.Label(hero, text="✓", font=("Segoe UI", 18, "bold"), bg="#FFFFFF", fg="#059669", width=3, pady=2).pack(side="left", padx=(18, 12))
        hero_txt = tk.Frame(hero, bg="#059669")
        hero_txt.pack(side="left", fill="x", expand=True)
        tk.Label(hero_txt, text="Upload Complete & Verified!", font=("Segoe UI", 14, "bold"), bg="#059669", fg="#FFFFFF", anchor="w").pack(fill="x")
        tk.Label(hero_txt, text="All changes verified safely against live database counts.", font=("Segoe UI", 9), bg="#D1FAE5", fg="#065F46", padx=6, pady=1, anchor="w").pack(anchor="w", pady=(2, 0))

        body = tk.Frame(win, bg="#FFFFFF")
        body.pack(fill="both", expand=True, padx=20, pady=14)
        tk.Label(
            body,
            text=f"Great job! Data from '{src_name}' was uploaded cleanly to '{res['database']}'.",
            font=("Segoe UI", 10),
            bg="#FFFFFF",
            fg="#1E293B",
            anchor="w",
            justify="left",
            wraplength=436,
        ).pack(fill="x", pady=(0, 14))

        stats = tk.Frame(body, bg="#FFFFFF")
        stats.pack(fill="x", pady=(0, 10))
        for col_i in (0, 1, 2):
            stats.columnconfigure(col_i, weight=1, uniform="gstats")

        tiles = [
            (0, "NEW RECORDS ADDED", f"+{total_ins:,}", "#ECFDF5", "#047857"),
            (1, "SECTIONS VERIFIED", f"{verified_cnt} / {total_tables}", "#EFF6FF", "#1D4ED8"),
            (2, "SKIPPED RECORDS", f"{total_skip:,}", "#FFFBEB" if total_skip else "#F8FAFC", "#B45309" if total_skip else "#475569"),
        ]
        for c_i, t_lbl, t_val, t_bg, t_fg in tiles:
            tile = tk.Frame(stats, bg=t_bg, highlightbackground="#E2E8F0", highlightthickness=1, bd=0)
            tile.grid(row=0, column=c_i, sticky="nsew", padx=(0 if c_i == 0 else 5, 0 if c_i == 2 else 5))
            tk.Label(tile, text=t_lbl, font=("Segoe UI", 7, "bold"), bg=t_bg, fg="#64748B", anchor="w").pack(fill="x", padx=10, pady=(6, 0))
            tk.Label(tile, text=t_val, font=("Segoe UI", 14, "bold"), bg=t_bg, fg=t_fg, anchor="w").pack(fill="x", padx=10, pady=(2, 8))

        ftr = tk.Frame(win, bg="#F8FAFC", height=48, highlightbackground="#E2E8F0", highlightthickness=1, bd=0)
        ftr.pack(fill="x", side="bottom")
        ftr.pack_propagate(False)

        def _export_and_stay():
            self.export_report_action()

        def _review_close():
            win.destroy()
            self.show_tab("review")

        self._make_btn(ftr, "Save Excel Report (.xlsx)", _export_and_stay, kind="soft", padx=12, pady=5).pack(side="left", padx=16, pady=8)
        self._make_btn(ftr, "Done & Review Results ›", _review_close, kind="emerald", padx=14, pady=5).pack(side="right", padx=16, pady=8)

        win.bind("<Escape>", lambda _e: win.destroy())
        win.lift()
        return win

    @staticmethod
    def _explain_skip_reason(reason: str, unmapped: dict) -> str:
        low = reason.lower()
        if "type=none" in low and "missing required lookup" in low:
            unknown_types = ", ".join(unmapped.get("TireType", []))
            extra = f" Unknown names: {unknown_types}." if unknown_types else ""
            return f"Unknown Tire Type in the Access file (not found in SQL TireType master list).{extra}"
        if "missing required lookup" in low:
            return "Tire Manufacturer, Tire Size, or Tire Type in the Access file could not be matched to SQL master lists."
        if "missing rim lookup" in low:
            return "No Rim Make or Rim Size data entered for these records in the Access file (required by SQL Rim table)."
        if "missing recdate" in low:
            return "Inspection Date (RecDate), Action, or Vehicle ID is empty/missing in the Access file."
        if "missing date>1980" in low:
            return "Event Date is missing or invalid (before 1980), or Action / Vehicle ID is missing in the Access file."
        if "parent tireid was skipped" in low:
            return "Skipped automatically because the parent Tire record was skipped (no TireType match)."
        if "vehicleid/locationid not mapped" in low:
            return "Skipped because the linked Vehicle or Location could not be matched."
        return reason

    def open_row_info_popup(self, table_name: str):
        """Show plain-English skip reasons, errors, and sample skipped records for a single table."""
        rep = None
        audit_info = None
        verify_info = None
        unmapped = {}
        if self.last_report:
            unmapped = self.last_report.get("unmapped_lookups") or {}
            for r in self.last_report.get("table_reports", []):
                if r.get("table") == table_name:
                    rep = r
                    break
            for a in self.last_report.get("schema_audit", []):
                if a.get("table") == table_name:
                    audit_info = a
                    break
            for v in self.last_report.get("verification", {}).get("table_checks", []):
                if v.get("table") == table_name:
                    verify_info = v
                    break

        win = tk.Toplevel(self.master)
        win.wm_title(f"{table_name} — Info & Skip Reasons")
        win.geometry("680x500")
        win.minsize(560, 420)
        win.configure(bg="#F4F6F9")

        top = tk.Frame(win, bg="#111827", height=48)
        top.pack(fill="x")
        top.pack_propagate(False)
        tk.Label(
            top,
            text=f"{table_name} — Row Details & Skip Reasons",
            font=("Segoe UI", 12, "bold"),
            bg="#111827",
            fg="#FFFFFF",
        ).pack(side="left", padx=16)

        body = tk.Frame(win, bg="#F4F6F9")
        body.pack(fill="both", expand=True, padx=14, pady=12)

        # Stats summary card
        stats_card = tk.Frame(body, bg="#FFFFFF", highlightbackground="#E2E8F0", highlightthickness=1, bd=0)
        stats_card.pack(fill="x", pady=(0, 10))
        if rep:
            ready_c = rep.get("ready_count", 0)
            skip_c = rep.get("skipped_count", 0)
            ins_c = rep.get("inserted_count", 0)
            before_c = rep.get("live_before_count", 0)
            after_c = rep.get("live_after_count", before_c)
            summary_txt = f"Before: {before_c:,}   |   Ready to Add: {ready_c:,}   |   Skipped: {skip_c:,}   |   Added: {ins_c:,}   |   Current Total: {after_c:,}"
        else:
            cnt = (self.active_baseline or {}).get("target_counts", {}).get(table_name, 0)
            summary_txt = f"Current Database Count: {cnt:,}  (Run '1. Preview First' to inspect Access file records)"
        tk.Label(stats_card, text=summary_txt, font=("Segoe UI", 10, "bold"), bg="#FFFFFF", fg="#111827", padx=12, pady=10, anchor="w").pack(fill="x")

        # Main explanation + sample list
        detail_card = tk.Frame(body, bg="#FFFFFF", highlightbackground="#E2E8F0", highlightthickness=1, bd=0)
        detail_card.pack(fill="both", expand=True)

        txt = tk.Text(detail_card, font=("Segoe UI", 10), bg="#FFFFFF", fg="#1E293B", wrap="word", bd=0, padx=14, pady=12)
        scroll = ttk.Scrollbar(detail_card, orient="vertical", command=txt.yview)
        txt.configure(yscrollcommand=scroll.set)

        lines: list[str] = []
        if audit_info:
            lines.append(f"Column Check: {audit_info.get('excel_column_count', '-')} / {audit_info.get('live_column_count', '-')} columns ({str(audit_info.get('status', 'ok')).upper()})")
            if audit_info.get("unresolved_excel_columns"):
                lines.append(f"Unresolved Columns: {', '.join(audit_info['unresolved_excel_columns'])}")
            lines.append("")

        if verify_info and verify_info.get("status") not in (None, "verified"):
            lines.append(f"Verification Warning: Status is '{verify_info.get('status')}'")
            lines.append("")

        if rep and rep.get("excluded"):
            lines.append("Status: Not selected for upload (excluded via 'Choose Tables...').")
        elif rep and rep.get("skipped_count", 0) > 0:
            reasons = rep.get("skip_reasons") or []
            lines.append(f"WHY WERE {rep['skipped_count']:,} RECORDS SKIPPED?\n" + "=" * 50)
            if reasons:
                for idx, item in enumerate(reasons, start=1):
                    friendly = self._explain_skip_reason(item["reason"], unmapped)
                    ex_txt = ", ".join(item.get("examples", [])[:6])
                    lines.append(f"{idx}. {item['count']:,} record(s): {friendly}")
                    lines.append(f"   Technical detail: {item['reason']}")
                    if ex_txt:
                        lines.append(f"   Example IDs / Names: {ex_txt}")
                    lines.append("")
            samples = rep.get("skipped_samples") or []
            if samples:
                lines.append(f"SAMPLE SKIPPED RECORDS (First {len(samples)}):\n" + "-" * 50)
                for s in samples:
                    lbl = s.get("label") or s.get("legacy_id") or "(blank)"
                    lines.append(f"  • {lbl}  ->  {s.get('reason', '')}")
        elif rep:
            lines.append("No skipped records or errors for this table! Every valid record is ready / verified cleanly.")
        else:
            lines.append("No preview or upload run yet. Click '1. Preview First (No Changes)' on the main screen.")

        txt.insert("1.0", "\n".join(lines))
        txt.configure(state="disabled")
        txt.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

        foot = tk.Frame(win, bg="#F4F6F9")
        foot.pack(fill="x", padx=14, pady=(0, 12))
        ttk.Button(foot, text="Close", style="Blue.TButton", command=win.destroy).pack(side="right")
        return win

    def export_report_action(self):
        if not self.last_report:
            messagebox.showinfo("No Results Yet", "Please run Preview, Upload, or Check Live Counts first.")
            return
        default_name = f"EmTrack_Report_{dt.datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
        out = filedialog.asksaveasfilename(
            defaultextension=".xlsx",
            initialdir=str(self.logs_dir),
            initialfile=default_name,
            filetypes=(("Excel File", "*.xlsx"), ("All files", "*.*")),
        )
        if not out:
            return
        save_migration_report_xlsx(self.last_report, out)
        messagebox.showinfo("Report Saved", f"Excel report saved cleanly:\n{out}")

    def full_to_csv(self):
        if not self.files:
            messagebox.showwarning("Pick a File First", "Click 'Choose File...' to pick an .mdb file first.")
            return
        select_tables = messagebox.askquestion("Choose Specific Tables?", "Do you want to pick specific tables? (Click No to export all tables.)")
        chosen_files = list(self.files)

        selected_tables = None
        if select_tables == "yes":
            atc_tmp = AccessToCSV(chosen_files[0])
            try:
                popup = TablePopup(self, atc_tmp.get_table_list())
                self.master.wait_window(popup.popup)
            finally:
                atc_tmp.close()
            selected_tables = list(self.tables)
            if not selected_tables:
                return

        def _work():
            for idx, mdb_path in enumerate(chosen_files, start=1):
                self._ui_queue.put(("progress", (int((idx / len(chosen_files)) * 90), f"Saving CSV from {os.path.basename(mdb_path)}...")))
                atc = AccessToCSV(mdb_path)
                try:
                    atc.dump_database_to_csv(selected_tables)
                finally:
                    atc.close()
            return str(self.base_dir / "Tables")

        def _done(out_dir: str):
            self.progress_pct_var.set(100)
            self.progress_text_var.set("CSV export done")
            messagebox.showinfo("CSV Saved", f"CSV files saved cleanly inside:\n{out_dir}")

        self._run_bg("Exporting CSV files...", _work, _done, err_title="CSV Export Failed")

    def table_to_csv(self):
        if not self.files:
            messagebox.showwarning("Pick a File First", "Click 'Choose File...' to pick an .mdb file first.")
            return
        mdb_path = self.files[0]
        atc = AccessToCSV(mdb_path)
        try:
            popup = ColumnPopup(self, atc.get_table_list(), atc)
            self.master.wait_window(popup.popup)
        finally:
            atc.close()
        if not self.table or not self.columns:
            return
        tbl_name = self.table
        col_names = list(self.columns)

        def _work():
            self._ui_queue.put(("progress", (50, f"Saving {tbl_name} to CSV...")))
            worker_atc = AccessToCSV(mdb_path)
            try:
                worker_atc.dump_table_to_csv(tbl_name, col_names)
            finally:
                worker_atc.close()
            return tbl_name

        def _done(tname: str):
            self.progress_pct_var.set(100)
            self.progress_text_var.set(f"Saved {tname}.csv")
            messagebox.showinfo("CSV Saved", f"Exported '{tname}' into:\n{self.base_dir / 'Tables'}")

        self._run_bg(f"Exporting {tbl_name}...", _work, _done, err_title="Export Failed")

    def add_to_database(self):
        if not self.files:
            messagebox.showwarning("Pick a File First", "Click 'Choose File...' to pick an .mdb file first.")
            return
        db_path = filedialog.asksaveasfilename(
            defaultextension=".sqlite",
            initialdir=str(self.base_dir),
            initialfile="Local.sqlite",
            filetypes=(("SQLite File", "*.sqlite"), ("All files", "*.*")),
        )
        if not db_path:
            return

        select_tables = messagebox.askquestion("Choose Specific Tables?", "Pick specific tables? (Click No to save all tables.)")
        chosen_files = list(self.files)
        selected_tables = None
        if select_tables == "yes":
            atc_tmp = AccessToCSV(chosen_files[0])
            try:
                popup = TablePopup(self, atc_tmp.get_table_list())
                self.master.wait_window(popup.popup)
            finally:
                atc_tmp.close()
            selected_tables = list(self.tables)
            if not selected_tables:
                return

        def _work():
            for idx, mdb_path in enumerate(chosen_files, start=1):
                self._ui_queue.put(("progress", (int((idx / len(chosen_files)) * 90), f"Saving {os.path.basename(mdb_path)} to SQLite...")))
                atc = AccessToCSV(mdb_path)
                try:
                    atc.add_database_to_local(db_path, selected_tables)
                finally:
                    atc.close()
            return db_path

        def _done(out_db: str):
            self.progress_pct_var.set(100)
            self.progress_text_var.set("Local.sqlite saved")
            messagebox.showinfo("SQLite Saved", f"Saved cleanly:\n{out_db}")

        self._run_bg("Saving Local.sqlite...", _work, _done, err_title="Save Failed")

    def _show_initial_guide_if_visible(self):
        try:
            seen_marker = self.logs_dir / ".welcome_guide_seen"
            if self.master.winfo_viewable() and not seen_marker.exists() and not self._step_file_ready:
                try:
                    self.logs_dir.mkdir(parents=True, exist_ok=True)
                    seen_marker.write_text("seen\n", encoding="utf-8")
                except Exception:
                    pass
                self.open_guided_popup(stage_override="file")
        except tk.TclError:
            pass

    def open_guided_popup(self, stage_override: str | None = None, details: list[str] | None = None):
        """Show a tiny guide popup (auto-opens once on first launch, or on demand via Step Guide ?)."""
        stage = stage_override or self._current_guide_stage()
        specs = {
            "file": (
                "QUICK START",
                "#1D4ED8",
                "Follow the Highlighted Section",
                "Each step unlocks and lights up automatically:\nPick File -> Select DB & Test -> Preview -> Upload.",
            ),
            "db": (
                "STEP 2/5",
                "#1D4ED8",
                "Select Database",
                "Choose your destination database in Step 2, then click 'Test Connection'.",
            ),
            "conn": (
                "STEP 2-3/5",
                "#1D4ED8",
                "Test Connection",
                "Pick your destination database in Step 2, then click 'Test Connection' to unlock Preview.",
            ),
            "preview": (
                "STEP 4/5",
                "#1D4ED8",
                "Preview First (Safe)",
                "Click '1. Preview First (No Changes)' to check Ready vs Skipped rows safely before upload.",
            ),
            "upload": (
                "STEP 5/5",
                "#059669",
                "Review & Upload",
                "Check the counts below. When ready, click '2. Upload Data Now'.",
            ),
            "done": (
                "DONE",
                "#059669",
                "Upload Verified!",
                "Data uploaded & verified cleanly. Use '3. Check Live Counts' or 'Save Excel Report' anytime.",
            ),
        }
        badge_txt, hdr_color, title_txt, msg_txt = specs.get(stage, specs["file"])

        if getattr(self, "_guided_popup", None) is not None and self._guided_popup.winfo_exists():
            try:
                self._guided_popup.destroy()
            except tk.TclError:
                pass

        win = tk.Toplevel(self.master)
        win.wm_title(f"{badge_txt} — {title_txt}")
        win.resizable(False, False)
        win.configure(bg="#FFFFFF")
        win.transient(self.master)
        self._guided_popup = win

        top = tk.Frame(win, bg=hdr_color, height=34)
        top.pack(fill="x")
        top.pack_propagate(False)
        tk.Label(top, text=badge_txt, font=("Segoe UI", 8, "bold"), bg="#FFFFFF", fg=hdr_color, padx=6, pady=1).pack(side="left", padx=(10, 8))
        tk.Label(top, text=title_txt, font=("Segoe UI", 10, "bold"), bg=hdr_color, fg="#FFFFFF", anchor="w").pack(side="left", fill="x", expand=True)

        body = tk.Frame(win, bg="#FFFFFF")
        body.pack(fill="both", expand=True, padx=14, pady=10)
        tk.Label(body, text=msg_txt, font=("Segoe UI", 9), bg="#FFFFFF", fg="#1E293B", anchor="w", justify="left", wraplength=320).pack(fill="x")

        if details:
            compact_status = "  •  ".join(details)
            tk.Label(
                body,
                text=compact_status,
                font=("Segoe UI", 8, "bold"),
                bg="#ECFDF5",
                fg="#065F46",
                anchor="w",
                justify="left",
                wraplength=310,
                padx=8,
                pady=4,
            ).pack(fill="x", pady=(8, 0))

        ftr = tk.Frame(win, bg="#F8FAFC", height=36, highlightbackground="#E2E8F0", highlightthickness=1, bd=0)
        ftr.pack(fill="x", side="bottom")
        ftr.pack_propagate(False)

        self._make_btn(ftr, "Got It", win.destroy, kind="emerald" if stage in ("upload", "done") else "blue", padx=12, pady=3).pack(side="right", padx=10, pady=4)

        win.update_idletasks()
        w = max(348, win.winfo_reqwidth())
        h = win.winfo_reqheight()
        if self.master.winfo_viewable():
            px = self.master.winfo_rootx() + max(16, self.master.winfo_width() - w - 24)
            py = self.master.winfo_rooty() + max(16, self.master.winfo_height() - h - 24)
            win.geometry(f"{w}x{h}+{px}+{py}")
        else:
            win.geometry(f"{w}x{h}")

        win.bind("<Escape>", lambda _e: win.destroy())
        win.lift()
        return win

    def open_user_guide(self):
        """Open a plain-language Help Guide window for non-technical users."""
        if getattr(self, "_guide_win", None) is not None and self._guide_win.winfo_exists():
            self._guide_win.lift()
            self._guide_win.focus_force()
            return self._guide_win

        win = tk.Toplevel(self.master)
        win.wm_title("Help Guide — EmTrack Data Migration")
        win.geometry("740x520")
        win.minsize(620, 440)
        win.configure(bg="#F4F6F9")
        self._guide_win = win

        top = tk.Frame(win, bg="#111827", height=48)
        top.pack(fill="x")
        top.pack_propagate(False)
        tk.Label(
            top,
            text="Help Guide — How to Use This App",
            font=("Segoe UI", 12, "bold"),
            bg="#111827",
            fg="#FFFFFF",
        ).pack(side="left", padx=16)

        nb = ttk.Notebook(win)
        nb.pack(fill="both", expand=True, padx=14, pady=12)

        sections = [
            (
                "1. How to Upload Data",
                (
                    "GUIDED 5-STEP DATABASE UPLOAD\n"
                    "======================================================\n\n"
                    "Each step unlocks automatically as you finish the previous step:\n\n"
                    "Step 1 — Upload Access File (.mdb)\n"
                    "  • Click 'Choose File...' and select the .mdb or .accdb file.\n"
                    "  • Your original .mdb file is never changed.\n\n"
                    "Step 2 & 3 — Pick Destination Database & Test Connection\n"
                    "  • Once your file is ready, choose SQL Server or Azure Cloud.\n"
                    "  • Click 'Test Connection' to make sure the database is reachable.\n\n"
                    "Step 4 — Preview First (No Changes)\n"
                    "  • Click '1. Preview First (No Changes)' to scan every row safely.\n"
                    "  • Writes 0 records; shows Ready vs Skipped counts.\n\n"
                    "Step 5 — Review & Upload Data Now\n"
                    "  • Review any skipped notes, then click '2. Upload Data Now'.\n"
                    "  • Afterwards click '3. Check Live Counts' or 'Save Excel Report'.\n"
                ),
            ),
            (
                "2. CSV & SQLite Export",
                (
                    "SAVING FILES LOCALLY (CSV & SQLITE)\n"
                    "======================================================\n\n"
                    "Switch to the 'CSV & SQLite Export' tab anytime:\n\n"
                    "  • Export All Tables to CSV:\n"
                    "    Creates CSV spreadsheets inside the 'Tables' folder.\n\n"
                    "  • Export One Table to CSV:\n"
                    "    Lets you pick 1 table and choose exact columns to save.\n\n"
                    "  • Save as Local SQLite File:\n"
                    "    Creates a single 'Local.sqlite' copy on your computer.\n\n"
                    "  • Save Full Database Count (.xlsx):\n"
                    "    Saves an Excel sheet showing exact row counts of every table\n"
                    "    in the database before or after upload.\n"
                ),
            ),
            (
                "3. Security & Privacy",
                (
                    "HOW PASSWORDS ARE KEPT SAFE\n"
                    "======================================================\n\n"
                    "  • Database usernames and passwords are never shown inside the app.\n"
                    "  • All connection settings are protected safely in the background.\n"
                    "  • If an administrator updates the connection list, open the\n"
                    "    'CSV & SQLite Export' tab and click 'Reload Database Settings'\n"
                    "    to refresh the dropdown immediately.\n"
                ),
            ),
        ]

        for tab_title, content in sections:
            tab = tk.Frame(nb, bg="#FFFFFF")
            nb.add(tab, text=tab_title)
            txt = tk.Text(
                tab,
                font=("Segoe UI", 10),
                bg="#FFFFFF",
                fg="#1E293B",
                wrap="word",
                bd=0,
                padx=16,
                pady=14,
            )
            scroll = ttk.Scrollbar(tab, orient="vertical", command=txt.yview)
            txt.configure(yscrollcommand=scroll.set)
            txt.insert("1.0", content)
            txt.configure(state="disabled")
            txt.pack(side="left", fill="both", expand=True)
            scroll.pack(side="right", fill="y")

        foot = tk.Frame(win, bg="#F4F6F9")
        foot.pack(fill="x", padx=14, pady=(0, 12))
        ttk.Button(foot, text="Close Guide", style="Blue.TButton", command=win.destroy).pack(side="right")
        return win

    def _open_logs_folder(self):
        self.logs_dir.mkdir(exist_ok=True)
        os.startfile(str(self.logs_dir))

    def EmTrack_database_merger(self):
        """Batch CLI compatibility for EmTrackMerger.py using the default .env profile."""
        db_dir = self.base_dir / "Databases"
        mdb_files = sorted(db_dir.glob("*.mdb")) + sorted(db_dir.glob("*.accdb"))
        if not mdb_files:
            print("No .mdb/.accdb files found in Databases/")
            return
        prof = self._get_selected_profile()
        az = AzureSQL(prof["server"], prof["username"], prof["password"], prof["database"], connection_mode=prof["connection_mode"])
        az.setup()
        for mdb in mdb_files:
            conn = open_mdb_connection(str(mdb))
            try:
                res = run_schema_migration(read_table_fn=make_mdb_reader(conn), azure=az, dry_run=False)
                print(f"Completed {mdb.name}: inserted={sum(r['inserted_count'] for r in res['table_reports'])}")
            finally:
                conn.close()


if __name__ == "__main__":
    root = tk.Tk()
    app = App(root)
    root.mainloop()
