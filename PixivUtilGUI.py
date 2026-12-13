#!/usr/bin/env python3
"""PixivUtil2 GUI: a Tkinter front-end that runs PixivUtil2.py as a subprocess.

Every menu mode of PixivUtil2 is available. Modes the CLI supports through
`-s <mode>` get their parameters as command-line options; the few that only
work interactively get their answers written to the program's stdin. Any other
prompt can be answered from the console input at the bottom of the window.
"""
import codecs
import configparser
import importlib.util
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import threading
import tkinter as tk
import webbrowser
from contextlib import closing
from pathlib import Path
from queue import Empty, Queue
from tkinter import filedialog, messagebox, scrolledtext, ttk

from PixivUtilGUIHelp import (EXTRA_SETTING_HELP, FIELD_HELP, MODE_HELP, SETTING_NOTES, TAB_HELP,
                              readme_setting_help)

HERE = Path(__file__).resolve().parent
SCRIPT = HERE / "PixivUtil2.py"
CONFIG = HERE / "config.ini"
FFMPEG_DIR = HERE / "tools" / "ffmpeg"  # bundled by build_release.py
FFMPEG_EXE = "ffmpeg.exe" if sys.platform == "win32" else "ffmpeg"
IRFANVIEW_DIR = HERE / "tools" / "IrfanView"  # not bundled: its license forbids redistribution
IRFANVIEW_EXES = ("i_view64.exe", "i_view32.exe")
IRFANVIEW_URL = "https://www.irfanview.com/64bit.htm"
TXT = [("Text files", "*.txt")]
CONSOLE_LINES = 20000  # older console lines are dropped
LIST_TYPES = TXT + [("JSON files", "*.json")]
# config.ini keys that hold paths: (picker kind, file types)
PATH_SETTINGS = {
    "rootDirectory": ("dir", None), "downloadListDirectory": ("dir", None), "IrfanViewPath": ("dir", None),
    "dbPath": ("savefile", [("SQLite database", "*.sqlite")]), "ffmpeg": ("file", [("Programs", "*.exe")]),
    "listPathFanbox": ("file", TXT),
}
ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|\x1b\][^\x07]*\x07")

NOT_LOGGED_IN = 100  # PixivException.NOT_LOGGED_IN, PixivUtil2's exit code
YNO = ["n", "y", "o"]
RANK_CONTENT = ["all", "illust", "ugoira", "manga"]

# name: (label, kind, cli flag or None for a positional arg / stdin answer, default, choices)
# kinds: ids (split on spaces/commas), csv (split on commas), text, check, combo, file, savefile
FIELDS = {
    "ids": ("IDs (space or comma separated)", "ids", None, "", None),
    "member": ("Member ID", "text", None, "", None),
    "tags": ("Tags", "text", None, "", None),
    "tags_csv": ("Tags (comma separated)", "csv", None, "", None),
    "title": ("Title / caption", "text", None, "", None),
    "tag_filter": ("Tag filter (optional)", "text", None, "", None),
    "group": ("Group ID", "text", None, "", None),
    "limit": ("Limit", "text", None, "0", None),
    "external": ("Process external images", "check", None, False, None),
    "post_pages": ("Number of pages", "text", None, "1", None),
    "list_name": ("List file to import", "file", None, "list.txt", TXT),
    "sp": ("Start page", "text", "--sp", "", None),
    "ep": ("End page (0 = no limit)", "text", "--ep", "", None),
    "sketch": ("Include Pixiv Sketch", "check", "--is", False, None),
    "wildcard": ("Partial tag match (wildcard)", "check", "--wt", False, None),
    "tag_sort": ("Sort order", "combo", "--tag_sort_order", "date_d",
                 ["date_d", "date", "popular_d", "popular_male_d", "popular_female_d"]),
    "start_date": ("Start date (YYYY-MM-DD)", "text", "--start_date", "", None),
    "end_date": ("End date (YYYY-MM-DD)", "text", "--end_date", "", None),
    "bcl": ("Minimum bookmark count", "text", "--bcl", "", None),
    "private": ("Private bookmarks (n = no, y = include, o = only)", "combo", "-p", "n", YNO),
    "image_tag": ("Use image tags as filter", "check", "--uit", False, None),
    "list_file": ("List file", "file", "-f", "", TXT),
    "export_file": ("Export filename", "savefile", "--ef", "export.txt", TXT),
    "use_pixiv": ("Pixiv table (n/y/o)", "combo", "--up", "y", YNO),
    "use_fanbox": ("FANBOX table (n/y/o)", "combo", "--uf", "n", YNO),
    "use_sketch": ("Sketch table (n/y/o)", "combo", "--us", "n", YNO),
    "tmf": ("Metadata filter", "combo", "--tmf", "none",
            ["none", "pixpedia", "translation", "pixpedia_or_translation"]),
    "batch_file": ("Batch job file", "file", "--bf", "batch_job.json", [("JSON files", "*.json")]),
    # answered on stdin, in this order
    "rank_mode": ("Ranking mode", "combo", None, "daily",
                  ["daily", "weekly", "monthly", "rookie", "original", "male", "female"]),
    "rank_mode_r18": ("Ranking mode", "combo", None, "daily_r18",
                      ["daily_r18", "weekly_r18", "male_r18", "female_r18"]),
    "rank_content": ("Content type", "combo", None, "all", RANK_CONTENT),
    "rank_date": ("Date (YYYYMMDD, empty = today)", "text", None, "", None),
    "page_from": ("Start page", "text", None, "1", None),
    "page_to": ("End page (0 = no limit)", "text", None, "0", None),
    "new_mode": ("Type", "combo", None, "illust", ["illust", "manga"]),
    "max_page": ("Max page (0 = no limit)", "text", None, "0", None),
}
REQUIRED = {"ids", "member", "tags", "tags_csv", "title", "group", "limit", "post_pages", "list_name"}

# (code, label, fields, how). how: "cli" = `-s code` + options, "stdin" = `-s code` + stdin answers,
# "menu" = code is not accepted by `-s`, so it is typed into the main menu.
MODES = [
    ("Pixiv", [
        ("1", "Download by member_id", ["ids", "sp", "ep", "sketch"], "cli"),
        ("2", "Download by image_id", ["ids"], "cli"),
        ("3", "Download by tags", ["tags", "sp", "ep", "wildcard", "tag_sort", "start_date", "end_date", "bcl"], "cli"),
        ("4", "Download from list", ["list_file", "tag_filter", "sketch"], "cli"),
        ("5", "Download from followed artists", ["private", "sp", "ep", "bcl"], "cli"),
        ("6", "Download from bookmarked images", ["tag_filter", "private", "image_tag", "sp", "ep"], "cli"),
        ("7", "Download from tags list", ["list_file", "sp", "ep", "wildcard", "tag_sort", "start_date", "end_date", "bcl"], "cli"),
        ("8", "Download new illusts from followed artists", ["sp", "ep", "bcl"], "cli"),
        ("9", "Download by title/caption", ["title", "sp", "ep", "start_date", "end_date"], "cli"),
        ("10", "Download by tag and member_id", ["member", "tags", "sp", "ep"], "cli"),
        ("11", "Download member bookmarks", ["ids", "sp", "ep"], "cli"),
        ("12", "Download by group id", ["group", "limit", "external"], "cli"),
        ("13", "Download by manga series id", ["ids", "sp", "ep"], "cli"),
        ("14", "Download by novel id", ["ids"], "stdin"),
        ("15", "Download by novel series id", ["ids", "page_from", "page_to"], "stdin"),
        ("16", "Download by ranking", ["rank_mode", "rank_content", "rank_date", "page_from", "page_to"], "stdin"),
        ("17", "Download by R-18 ranking", ["rank_mode_r18", "rank_content", "rank_date", "page_from", "page_to"], "stdin"),
        ("18", "Download new illusts (site-wide)", ["new_mode", "max_page"], "stdin"),
        ("19", "Download by unlisted image_id", ["ids"], "cli"),
    ]),
    ("Metadata", [
        ("m1", "Metadata by member_id", ["ids"], "cli"),
        ("m2", "Metadata by image_id", ["ids"], "cli"),
        ("m3", "Metadata by manga series id", ["ids"], "cli"),
        ("m4", "Metadata by tag", ["tags_csv", "tmf"], "cli"),
    ]),
    ("FANBOX", [
        ("f1", "Download from supporting list", ["sp", "ep"], "cli"),
        ("f2", "Download by creator id", ["ids", "sp", "ep"], "cli"),
        ("f3", "Download by post id", ["ids"], "cli"),
        ("f4", "Download from following list", ["sp", "ep"], "cli"),
        ("f5", "Download from custom list", ["list_file", "sp", "ep"], "cli"),
        ("f6", "Download Pixiv by FANBOX creator id", ["ids", "page_from", "page_to"], "menu"),
        ("f7", "Download latest supporting posts", ["post_pages"], "cli"),
    ]),
    ("Sketch", [
        ("s1", "Download by creator id", ["ids", "sp", "ep"], "cli"),
        ("s2", "Download by post id", ["ids"], "cli"),
    ]),
    ("Batch", [
        ("b", "Batch download from job file", ["batch_file"], "cli"),
    ]),
    ("Export / tools", [
        ("l", "Export local database", ["export_file", "use_pixiv", "use_fanbox", "use_sketch"], "cli"),
        ("e", "Export followed artists", ["export_file", "private"], "cli"),
        ("m", "Export another user's followed artists", ["member", "export_file"], "cli"),
        ("p", "Export bookmarked images", ["tag_filter", "private", "image_tag", "sp", "ep", "export_file"], "cli"),
        ("i", "Import list file into database", ["list_name"], "menu"),
        ("u", "Re-encode ugoira", [], "menu"),
        ("d", "Manage database (interactive)", [], "cli"),
        ("c", "Print config.ini", [], "cli"),
    ]),
]
MODE_BY_CODE = {m[0]: m for _, modes in MODES for m in modes}


def build_command(code, values):
    """Return (PixivUtil2 arguments, stdin lines) for a mode. values: field name -> str/bool."""
    _, _, fields, how = MODE_BY_CODE[code]
    flags, args, answers = [], [], []
    for name in fields:
        flabel, kind, flag, default, _ = FIELDS[name]
        value = values.get(name, default)
        if kind == "check":
            if flag:
                if value:
                    flags.append(flag)
                continue
            value = "y" if value else "n"
        value = str(value).strip()
        if name in REQUIRED and not value:
            raise ValueError(f"{flabel} is required.")
        parts = [p for p in re.split(r"[\s,]+" if kind == "ids" else r"\s*,\s*", value) if p] if kind in ("ids", "csv") else [value]
        if how != "cli":
            answers.append(",".join(parts) if kind in ("ids", "csv") else value)
        elif flag:
            if value:
                flags += [flag, value]
        elif kind in ("ids", "csv"):
            args += parts
        elif value:
            args.append(value)
    if how == "menu":
        return ["-x"], [code] + answers
    # "--" so tags such as "-R-18" are not read as options
    return ["-s", code, "-x", *flags, *(["--", *args] if args else [])], answers


class ScrollFrame(ttk.Frame):
    """A frame whose content scrolls vertically (mouse wheel too)."""

    def __init__(self, parent):
        super().__init__(parent)
        canvas = tk.Canvas(self, highlightthickness=0)
        bar = ttk.Scrollbar(self, orient="vertical", command=canvas.yview)
        self.inner = ttk.Frame(canvas)
        self.inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=self.inner, anchor="nw")
        canvas.configure(yscrollcommand=bar.set)
        canvas.pack(side="left", fill="both", expand=True)
        bar.pack(side="right", fill="y")
        wheel = lambda e: canvas.yview_scroll(int(-e.delta / 120) or (-1 if e.delta > 0 or e.num == 4 else 1), "units")
        self.bind("<Enter>", lambda e: [canvas.bind_all(s, wheel) for s in ("<MouseWheel>", "<Button-4>", "<Button-5>")])
        self.bind("<Leave>", lambda e: [canvas.unbind_all(s) for s in ("<MouseWheel>", "<Button-4>", "<Button-5>")])


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("PixivUtil2 GUI")
        self.geometry("1150x820")
        try:
            self.iconbitmap(str(HERE / "icon2.ico"))
        except tk.TclError:
            pass  # .ico is Windows-only
        ttk.Style(self).theme_use("clam" if sys.platform != "win32" else "vista")

        self.proc = None
        self.queue = Queue()
        self.pending = ""
        self.mode_vars = {}
        self.list_path = None

        panes = ttk.PanedWindow(self, orient="vertical")
        panes.pack(fill="both", expand=True, padx=6, pady=6)
        tabs = ttk.Notebook(panes)
        console = ttk.Frame(panes)
        panes.add(tabs, weight=3)
        panes.add(console, weight=2)

        self.build_console(console)  # first: the other tabs log to it while being built
        for text, builder in (("Download", self.build_download), ("Settings", self.build_settings),
                              ("Database", self.build_database), ("List files", self.build_lists)):
            frame = ttk.Frame(tabs, padding=8)
            tabs.add(frame, text=text)
            builder(frame)
        self.after(50, self.poll_output)
        self.protocol("WM_DELETE_WINDOW", self.on_close)

    # ---------------------------------------------------------------- Download
    def build_download(self, parent):
        left = ttk.Frame(parent)
        left.pack(side="left", fill="y")
        tree = ttk.Treeview(left, show="tree", selectmode="browse", height=20)
        tree.column("#0", width=330)
        bar = ttk.Scrollbar(left, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=bar.set)
        tree.pack(side="left", fill="y")
        bar.pack(side="left", fill="y")
        for group, modes in MODES:
            node = tree.insert("", "end", text=group, open=True)
            for code, label, _, _ in modes:
                tree.insert(node, "end", iid=code, text=f"{code:>3}.  {label}")
        tree.bind("<<TreeviewSelect>>", lambda e: tree.selection() and tree.selection()[0] in MODE_BY_CODE
                  and self.show_mode(tree.selection()[0]))

        right = ttk.Frame(parent, padding=(12, 0, 0, 0))
        right.pack(side="left", fill="both", expand=True)
        header = ttk.Frame(right)
        header.pack(anchor="w")
        self.mode_title = ttk.Label(header, font=("TkDefaultFont", 12, "bold"))
        self.mode_title.pack(side="left")
        help_button(header, lambda: (self.mode_title.cget("text"), MODE_HELP[self.mode])).pack(side="left", padx=8)
        self.mode_hint = ttk.Label(right, foreground="gray", wraplength=600, justify="left")
        self.mode_hint.pack(anchor="w", pady=(2, 8))
        self.mode_form = ttk.Frame(right)
        self.mode_form.pack(fill="x", anchor="n")
        buttons = ttk.Frame(right)
        buttons.pack(fill="x", pady=12)
        self.run_btn = ttk.Button(buttons, text="▶ Run", command=self.run_mode)
        self.run_btn.pack(side="left")
        ttk.Button(buttons, text="Open download folder", command=self.open_download_folder).pack(side="left", padx=8)
        tree.selection_set("1")
        self.show_mode("1")

    def show_mode(self, code):
        self.mode = code
        _, label, fields, how = MODE_BY_CODE[code]
        self.mode_title.configure(text=f"{code}. {label}")
        hint = "" if how == "cli" else "Parameters are sent as answers to the program's prompts."
        extra = " This mode asks questions: answer them in the console below." if code in ("d", "u") else ""
        self.mode_hint.configure(text=(hint + extra).strip() or "Leave a field empty to use the config.ini default.")
        for child in self.mode_form.winfo_children():
            child.destroy()
        if not fields:
            ttk.Label(self.mode_form, text="No parameters.").grid(row=0, column=1, sticky="w")
        for row, name in enumerate(fields):
            label, kind, _, default, choices = FIELDS[name]
            if name not in self.mode_vars:  # shared between modes, so typed IDs survive switching modes
                self.mode_vars[name] = tk.BooleanVar(value=default) if kind == "check" else tk.StringVar(value=default)
            var = self.mode_vars[name]
            help_button(self.mode_form, (label, FIELD_HELP[name])).grid(row=row, column=0, padx=(0, 6), pady=3)
            if kind == "check":
                ttk.Checkbutton(self.mode_form, text=label, variable=var).grid(row=row, column=2, sticky="w", pady=3)
                continue
            ttk.Label(self.mode_form, text=label + ("  *" if name in REQUIRED else "")).grid(row=row, column=1, sticky="w", padx=(0, 10), pady=3)
            if kind == "combo":
                ttk.Combobox(self.mode_form, textvariable=var, values=choices, state="readonly", width=28).grid(row=row, column=2, sticky="w")
            else:
                ttk.Entry(self.mode_form, textvariable=var, width=60).grid(row=row, column=2, sticky="we")
            if kind in ("file", "savefile"):
                ttk.Button(self.mode_form, text="Browse…", command=lambda v=var, k=kind, t=choices: self.browse(v, k, t)
                           ).grid(row=row, column=3, padx=4)

    def browse(self, var, kind, filetypes=None, keep_portable=False):
        path = ask_path(self, kind, var.get(), filetypes)
        if path:  # Download tab paths stay absolute: PixivUtil2 resolves some relative ones against other folders
            var.set(portable(path) if keep_portable else str(Path(path)))

    def run_mode(self):
        values = {name: var.get() for name, var in self.mode_vars.items()}
        try:
            args, answers = build_command(self.mode, values)
        except ValueError as ex:
            messagebox.showwarning("Missing parameter", str(ex), parent=self)
            return
        if not SCRIPT.exists():
            messagebox.showerror("PixivUtil2 not found", f"{SCRIPT} does not exist.", parent=self)
            return
        self.run_process([sys.executable, "-u", str(SCRIPT), *args], answers)

    def open_download_folder(self):
        cp = read_config()
        folder = HERE / cp.get("Settings", "rootDirectory", fallback=".").strip()
        open_path(folder if folder.exists() else HERE)

    # ---------------------------------------------------------------- Settings
    def build_settings(self, parent):
        try:
            from common.PixivConfig import PixivConfig
        except ImportError as ex:
            ttk.Label(parent, text=f"Could not load PixivUtil2's config module: {ex}\n"
                                   "Install the requirements, then restart the GUI.").pack(pady=20)
            ttk.Button(parent, text="Install requirements",
                       command=lambda: self.run_process([sys.executable, "-m", "pip", "install", "-r",
                                                         str(HERE / "requirements.txt")])).pack()
            return
        # PixivUtil2's own list of every config key with its section, default and validation
        self.cfg_items = PixivConfig._PixivConfig__items
        self.cfg_vars = {}

        bar = ttk.Frame(parent)
        bar.pack(fill="x", pady=(0, 6))
        ttk.Button(bar, text="Save", command=self.settings_save).pack(side="left")
        ttk.Button(bar, text="Reload", command=self.settings_load).pack(side="left", padx=6)
        ttk.Button(bar, text="Open config.ini in editor", command=lambda: open_path(CONFIG)).pack(side="left")
        ttk.Button(bar, text="Log in to Pixiv (browser)…", command=lambda: self.login("pixiv")).pack(side="left", padx=(18, 0))
        ttk.Button(bar, text="Log in to Pixiv + FANBOX (browser)…",
                   command=lambda: self.login("pixiv", "fanbox")).pack(side="left", padx=6)
        help_button(bar, ("Log in with the browser", TAB_HELP["Login"])).pack(side="left")
        try:
            docs = readme_setting_help((HERE / "README.md").read_text(encoding="utf-8"))
        except OSError:
            docs = {}
        ttk.Label(bar, text=str(CONFIG), foreground="gray").pack(side="right")

        sections = ttk.Notebook(parent)
        sections.pack(fill="both", expand=True)
        frames = {}
        for item in self.cfg_items:
            if item.section not in frames:
                scroll = ScrollFrame(sections)
                sections.add(scroll, text=item.section)
                frames[item.section] = scroll.inner
            frame = frames[item.section]
            row = frame.grid_size()[1]
            text = docs.get(item.option.lower()) or EXTRA_SETTING_HELP.get(item.option, "No description available.")
            if item.option in SETTING_NOTES:
                text += "\n\n" + SETTING_NOTES[item.option]
            help_button(frame, (item.option, f"[{item.section}] {item.option}   (default: {item.default!r})\n\n{text}")
                        ).grid(row=row, column=0, padx=(4, 6), pady=2)
            if isinstance(item.default, bool):
                var = tk.BooleanVar()
                ttk.Checkbutton(frame, text=item.option, variable=var).grid(row=row, column=2, sticky="w", pady=2)
            else:
                var = tk.StringVar()
                ttk.Label(frame, text=item.option).grid(row=row, column=1, sticky="w", padx=(0, 12), pady=2)
                ttk.Entry(frame, textvariable=var, width=90,
                          show="*" if item.option == "password" else "").grid(row=row, column=2, sticky="we", pady=2)
                if item.option in PATH_SETTINGS:
                    kind, types = PATH_SETTINGS[item.option]
                    ttk.Button(frame, text="Browse…", command=lambda v=var, k=kind, t=types: self.browse(v, k, t, True)
                               ).grid(row=row, column=3, padx=4)
                    if kind == "dir":
                        ttk.Button(frame, text="Open", command=lambda v=var: open_path(HERE / v.get().strip())
                                   ).grid(row=row, column=4)
            self.cfg_vars[item.option] = var

        self.tool_labels = {}
        for option, section in (("ffmpeg", "FFmpeg"), ("IrfanViewPath", "IrfanView")):
            box = ttk.Frame(frames[section])
            box.grid(row=frames[section].grid_size()[1], column=0, columnspan=5, sticky="w", padx=4, pady=(14, 0))
            ttk.Button(box, text="Detect", command=self.detect_tools).pack(side="left")
            if option == "IrfanViewPath":
                ttk.Button(box, text="Get IrfanView…", command=lambda: webbrowser.open(IRFANVIEW_URL)).pack(side="left", padx=6)
                ttk.Label(frames[section], foreground="gray", text="IrfanView's license does not allow bundling it. Install it, "
                          f"or unzip the portable 64-bit zip into {portable(IRFANVIEW_DIR)}, then click Detect."
                          ).grid(row=frames[section].grid_size()[1], column=0, columnspan=5, sticky="w", padx=4)
            self.tool_labels[option] = ttk.Label(box)
            self.tool_labels[option].pack(side="left", padx=8)
            self.cfg_vars[option].trace_add("write", lambda *_: self.check_tools())
        self.settings_load()
        if self.check_tools(fix=True):  # a broken ffmpeg/IrfanView path with a working one found elsewhere
            self.settings_save()

    def check_tools(self, fix=False):
        """Show whether ffmpeg and IrfanView are found; with fix, replace broken settings by detected ones."""
        changed = False
        for option, (resolve, detect) in {"ffmpeg": (resolve_ffmpeg, detect_ffmpeg),
                                          "IrfanViewPath": (resolve_irfanview, detect_irfanview)}.items():
            var = self.cfg_vars[option]
            found = resolve(var.get())
            if not found and fix and (detected := detect()):
                self.log(f"[GUI] {option}: '{var.get()}' not found, using detected '{detected}'\n")
                var.set(detected)
                found, changed = resolve(detected), True
            spaces = option == "ffmpeg" and " " in var.get().strip().strip('"')
            self.tool_labels[option].configure(
                text=("✗ Not found" if not found else f"✓ Found: {found}") +
                     ("  —  PixivUtil2 cannot run an ffmpeg path with spaces; copy ffmpeg.exe into "
                      f"{portable(FFMPEG_DIR)} and set this to {FFMPEG_EXE}" if spaces else ""),
                foreground="red" if not found or spaces else "green")
        return changed

    def detect_tools(self):
        if self.check_tools(fix=True):
            self.settings_save()

    def settings_load(self):
        cp = read_config()
        for item in self.cfg_items:
            raw = cp.get(item.section, item.option, fallback=None)
            var = self.cfg_vars[item.option]
            if isinstance(item.default, bool):
                var.set(item.default if raw is None else raw.strip().lower() in ("1", "yes", "true", "on"))
            else:
                var.set(item.default if raw is None else raw)
        self.cfg_loaded = {option: var.get() for option, var in self.cfg_vars.items()}
        if hasattr(self, "tool_labels"):
            self.check_tools()

    def settings_save(self):
        # PixivUtil2 only converts animations when createUgoira is on (README: createGif etc.)
        formats = [o for o in ("createGif", "createWebm", "createWebp", "createMkv", "createApng", "createAvif")
                   if self.cfg_vars[o].get()]
        if formats and not self.cfg_vars["createUgoira"].get() and messagebox.askyesno(
                "createUgoira is off", f"{', '.join(formats)} only work when createUgoira is on: animations are "
                "otherwise saved as .zip and never converted.\n\nTurn createUgoira on?", parent=self):
            self.cfg_vars["createUgoira"].set(True)
        gui = {option: var.get() for option, var in self.cfg_vars.items()}
        cp = configparser.RawConfigParser()
        cp.optionxform = str
        for item, value in merged_settings(self.cfg_items, gui, self.cfg_loaded, read_config()).items():
            try:
                typed = int(value) if type(item.default) is int else value
                if item.restriction and not item.restriction(typed):
                    raise ValueError(item.error_message or "invalid value")
            except Exception as ex:
                messagebox.showerror("Invalid setting", f"[{item.section}] {item.option} = {value!r}\n{ex}", parent=self)
                return False
            if not cp.has_section(item.section):
                cp.add_section(item.section)
            cp.set(item.section, item.option, str(value))
        if CONFIG.exists():
            shutil.copy2(CONFIG, CONFIG.with_name("config.ini.bak"))
        tmp = CONFIG.with_name("config.ini.tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            cp.write(f)
        os.replace(tmp, CONFIG)
        self.settings_load()  # show what is in the file now, including changes made outside the GUI
        self.log(f"\n[GUI] Saved {CONFIG} (previous version in config.ini.bak)\n")
        return True

    def login(self, *targets):
        if importlib.util.find_spec("webview") is None:
            if messagebox.askyesno("Embedded browser needed", "Signing in through the built-in browser needs the "
                                   "'pywebview' package. Install it now?", parent=self):
                self.run_process([sys.executable, "-m", "pip", "install", "pywebview"])
            return
        self.log(f"\n[GUI] Opening the login browser ({' + '.join(targets)}). Sign in there; it closes by itself.\n")

        def worker():
            result = subprocess.run([sys.executable, str(HERE / "PixivLoginBrowser.py"), *targets], cwd=HERE,
                                    capture_output=True, text=True, encoding="utf-8", errors="replace",
                                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            self.queue.put(lambda: self.login_done(result))
        threading.Thread(target=worker, daemon=True).start()

    def login_done(self, result):
        try:
            found = json.loads(result.stdout.strip().splitlines()[-1])
        except (IndexError, ValueError):
            found = {}
        keys = [k for k in found if k != "useragent" and k in self.cfg_vars]
        if not keys:
            self.log(f"[GUI] No login captured. {result.stderr.strip()[-800:]}\n")
            return
        for key in keys:
            self.cfg_vars[key].set(found[key])
        if "cookieFanbox" in found or "cf_clearance" in found:
            # Cloudflare only accepts cf_clearance from the user agent (and TLS fingerprint) that earned it
            self.cfg_vars["useragent"].set(found["useragent"])
            self.cfg_vars["userAgentImpersonation"].set(impersonation_for(found["useragent"]))
            keys += ["useragent", "userAgentImpersonation"]
        if self.settings_save():
            self.log(f"[GUI] Signed in. Updated in config.ini: {', '.join(keys)}\n")
        else:
            self.log("[GUI] Signed in, but config.ini was NOT saved: correct the setting shown, then click Save.\n")

    # ---------------------------------------------------------------- Database
    def build_database(self, parent):
        bar = ttk.Frame(parent)
        bar.pack(fill="x", pady=(0, 6))
        ttk.Label(bar, text="Table").pack(side="left")
        self.db_table = ttk.Combobox(bar, state="readonly", width=28)
        self.db_table.pack(side="left", padx=6)
        self.db_table.bind("<<ComboboxSelected>>", lambda e: self.db_query())
        ttk.Label(bar, text="Search").pack(side="left")
        self.db_search = ttk.Entry(bar, width=30)
        self.db_search.pack(side="left", padx=6)
        self.db_search.bind("<Return>", lambda e: self.db_query())
        ttk.Button(bar, text="Search", command=self.db_query).pack(side="left")
        ttk.Button(bar, text="Reload tables", command=self.db_load_tables).pack(side="left", padx=6)
        help_button(bar, ("Database", TAB_HELP["Database"])).pack(side="right", padx=(6, 0))
        ttk.Button(bar, text="Database manager (interactive)…",
                   command=lambda: self.run_process([sys.executable, "-u", str(SCRIPT), "-s", "d", "-x"])).pack(side="right")
        self.db_status = ttk.Label(parent, foreground="gray")
        self.db_status.pack(anchor="w")

        frame = ttk.Frame(parent)
        frame.pack(fill="both", expand=True)
        self.db_tree = ttk.Treeview(frame, show="headings")
        ys = ttk.Scrollbar(frame, orient="vertical", command=self.db_tree.yview)
        xs = ttk.Scrollbar(frame, orient="horizontal", command=self.db_tree.xview)
        self.db_tree.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
        self.db_tree.grid(row=0, column=0, sticky="nsew")
        ys.grid(row=0, column=1, sticky="ns")
        xs.grid(row=1, column=0, sticky="ew")
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)
        self.db_load_tables()

    def db_path(self):
        return HERE / (read_config().get("Settings", "dbPath", fallback="").strip() or "db.sqlite")

    def db_connect(self):
        # read-only: edits go through PixivUtil2's own database manager
        return sqlite3.connect(self.db_path().resolve().as_uri() + "?mode=ro", uri=True)

    def db_load_tables(self):
        if not self.db_path().exists():
            self.db_status.configure(text=f"No database yet at {self.db_path()} (created on first download).")
            return
        try:
            with closing(self.db_connect()) as con:
                names = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
        except sqlite3.Error as ex:
            self.db_status.configure(text=f"Database error: {ex}")
            return
        self.db_table.configure(values=names)
        if names and self.db_table.get() not in names:
            self.db_table.set("pixiv_master_member" if "pixiv_master_member" in names else names[0])
        self.db_query()

    def db_query(self):
        table = self.db_table.get()
        if not table:
            return
        quoted = '"' + table.replace('"', '""') + '"'
        term = self.db_search.get().strip()
        try:
            with closing(self.db_connect()) as con:
                cols = [r[1] for r in con.execute(f"PRAGMA table_info({quoted})")]
                where, params = "", []
                if term:
                    where = " WHERE " + " OR ".join(f'CAST("{c}" AS TEXT) LIKE ?' for c in cols)
                    params = [f"%{term}%"] * len(cols)
                total = con.execute(f"SELECT COUNT(*) FROM {quoted}{where}", params).fetchone()[0]
                rows = con.execute(f"SELECT * FROM {quoted}{where} LIMIT 1000", params).fetchall()
        except sqlite3.Error as ex:
            self.db_status.configure(text=f"Database error: {ex}")
            return
        self.db_tree.delete(*self.db_tree.get_children())
        self.db_tree.configure(columns=cols)
        for c in cols:
            self.db_tree.heading(c, text=c)
            self.db_tree.column(c, width=140, stretch=False)
        for r in rows:
            self.db_tree.insert("", "end", values=["" if v is None else v for v in r])
        self.db_status.configure(text=f"{self.db_path()} — {total} row(s)" + (", showing first 1000" if total > 1000 else ""))

    # ---------------------------------------------------------------- List files
    def build_lists(self, parent):
        bar = ttk.Frame(parent)
        bar.pack(fill="x", pady=(0, 6))
        for name in ("list.txt", "tags.txt", "listfanbox.txt", "batch_job.json"):
            ttk.Button(bar, text=name, command=lambda n=name: self.list_open(HERE / n)).pack(side="left", padx=(0, 4))
        ttk.Button(bar, text="Open other…", command=lambda: (p := ask_path(self, "file", str(self.list_path or ""), LIST_TYPES))
                   and self.list_open(Path(p))).pack(side="left", padx=8)
        help_button(bar, ("List files", TAB_HELP["List files"])).pack(side="right", padx=(6, 0))
        ttk.Button(bar, text="Save", command=self.list_save).pack(side="right")
        self.list_label = ttk.Label(parent, foreground="gray",
                                    text="Pick a file. list.txt: one member id per line; tags.txt: one tag per line.")
        self.list_label.pack(anchor="w")
        self.list_text = scrolledtext.ScrolledText(parent, undo=True, font=("Consolas", 10))
        self.list_text.pack(fill="both", expand=True)

    def list_open(self, path):
        if self.list_text.edit_modified() and not messagebox.askyesno(
                "Unsaved changes", f"Discard unsaved changes to {self.list_path}?", parent=self):
            return
        self.list_path = path
        self.list_text.delete("1.0", "end")
        if path.exists():
            self.list_text.insert("1.0", path.read_text(encoding="utf-8-sig", errors="replace"))
        self.list_text.edit_modified(False)
        self.list_label.configure(text=str(path) + ("" if path.exists() else "  (new file)"))

    def list_save(self):
        if self.list_path is None:
            path = ask_path(self, "savefile", "list.txt", LIST_TYPES)
            if not path:
                return
            self.list_path = Path(path)
        self.list_path.write_text(self.list_text.get("1.0", "end-1c"), encoding="utf-8")
        self.list_text.edit_modified(False)
        self.list_label.configure(text=f"{self.list_path}  (saved)")

    # ---------------------------------------------------------------- Console
    def build_console(self, parent):
        bar = ttk.Frame(parent)
        bar.pack(fill="x")
        self.status = ttk.Label(bar, text="Idle")
        self.status.pack(side="left")
        help_button(bar, ("Console", TAB_HELP["Console"])).pack(side="right", padx=(6, 0))
        ttk.Button(bar, text="Save log…", command=self.save_log).pack(side="right")
        ttk.Button(bar, text="Clear", command=lambda: self.out.delete("1.0", "end")).pack(side="right", padx=4)
        self.stop_btn = ttk.Button(bar, text="■ Stop", command=self.stop, state="disabled")
        self.stop_btn.pack(side="right")
        self.out = scrolledtext.ScrolledText(parent, height=12, bg="#1e1e1e", fg="#d4d4d4",
                                             insertbackground="white", font=("Consolas", 10), wrap="char")
        self.out.pack(fill="both", expand=True, pady=4)
        row = ttk.Frame(parent)
        row.pack(fill="x")
        ttk.Label(row, text="Input ▸").pack(side="left")
        self.input = ttk.Entry(row)
        self.input.pack(side="left", fill="x", expand=True, padx=4)
        self.input.bind("<Return>", lambda e: self.send_input())
        ttk.Button(row, text="Send", command=self.send_input).pack(side="left")

    def run_process(self, argv, answers=()):
        if self.proc and self.proc.poll() is None:
            messagebox.showwarning("Busy", "A task is already running. Stop it first.", parent=self)
            return
        env = child_env()
        self.log(f"\n> {subprocess.list2cmdline(argv)}\n")
        try:
            self.proc = subprocess.Popen(argv, cwd=HERE, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                         stderr=subprocess.STDOUT,
                                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except OSError as ex:
            self.log(f"[GUI] Could not start: {ex}\n")
            return
        for line in answers:
            self.write_stdin(line)
        threading.Thread(target=self.pump, args=(self.proc,), daemon=True).start()
        self.status.configure(text="Running…", foreground="blue")
        self.run_btn.configure(state="disabled")
        self.stop_btn.configure(state="normal")
        self.input.focus_set()

    def pump(self, proc):
        decoder = codecs.getincrementaldecoder("utf-8")("replace")
        for chunk in iter(lambda: proc.stdout.read1(4096), b""):
            self.queue.put(decoder.decode(chunk))
        self.queue.put((proc.wait(),))  # tuple = finished, with exit code

    def poll_output(self):
        try:
            while True:
                item = self.queue.get_nowait()
                if isinstance(item, tuple):
                    self.finished(item[0])
                elif callable(item):
                    item()
                else:
                    self.log(item)
        except Empty:
            pass
        self.after(50, self.poll_output)

    def log(self, text):
        text = ANSI.sub("", self.pending + text).replace("\r\n", "\n").replace("\x0c", "")
        self.pending = ""
        if text.endswith("\r"):  # may be the first half of "\r\n" split across reads
            text, self.pending = text[:-1], "\r"
        for i, part in enumerate(text.split("\r")):
            if i:  # carriage return: progress bars redraw the current line
                self.out.delete("end-1c linestart", "end-1c")
            self.out.insert("end", part)
        self.out.delete("1.0", f"end-{CONSOLE_LINES}l")  # long runs print hundreds of thousands of lines
        self.out.see("end")

    def finished(self, code):
        self.log(f"\n[GUI] Finished with exit code {code}\n")
        self.status.configure(text=f"Idle — last exit code {code}", foreground="green" if code == 0 else "red")
        self.run_btn.configure(state="normal")
        self.stop_btn.configure(state="disabled")
        if hasattr(self, "db_table"):
            self.db_load_tables()
        if code == NOT_LOGGED_IN and hasattr(self, "cfg_vars") and messagebox.askyesno(
                "Not logged in", "PixivUtil2 could not log in. Sign in with the built-in browser now?", parent=self):
            self.login("pixiv")

    def write_stdin(self, line):
        try:
            self.proc.stdin.write((line + "\n").encode("utf-8"))
            self.proc.stdin.flush()
        except (OSError, AttributeError):
            self.log("[GUI] The program is not accepting input.\n")

    def send_input(self):
        line = self.input.get()
        self.input.delete(0, "end")
        if not self.proc or self.proc.poll() is not None:
            self.log("[GUI] Nothing is running.\n")
            return
        self.log(line + "\n")
        self.write_stdin(line)

    def stop(self):
        if self.proc and self.proc.poll() is None:
            kill_tree(self.proc)
            self.log("\n[GUI] Stopped by user.\n")

    def save_log(self):
        path = ask_path(self, "savefile", "PixivUtil2-log.txt", TXT)
        if path:
            Path(path).write_text(self.out.get("1.0", "end-1c"), encoding="utf-8")

    def on_close(self):
        running = self.proc and self.proc.poll() is None
        if running and not messagebox.askyesno("Quit", "A task is still running. Stop it and quit?", parent=self):
            return
        if hasattr(self, "list_text") and self.list_text.edit_modified() and not messagebox.askyesno(
                "Quit", f"Discard unsaved changes to {self.list_path}?", parent=self):
            return
        if running:  # only after every question: a "no" must leave the task running
            kill_tree(self.proc)
        self.destroy()


def impersonation_for(useragent, targets=None):
    """The curl_cffi Chrome target closest to (not newer than) the browser's Chrome version."""
    if targets is None:
        from curl_cffi.requests import BrowserType
        targets = [b.value for b in BrowserType]
    versions = sorted(int(t[6:]) for t in targets if re.fullmatch(r"chrome\d+", t))
    match = re.search(r"Chrome/(\d+)", useragent or "")
    if not match or not versions:
        return "chrome"
    older = [v for v in versions if v <= int(match.group(1))]
    return f"chrome{(older or versions[:1])[-1]}"


def help_button(parent, title_text):
    """A small '?' button showing (title, text); title_text may be a function returning it, read on click."""
    return ttk.Button(parent, text="?", width=2,
                      command=lambda: show_help(parent, *(title_text() if callable(title_text) else title_text)))


def show_help(parent, title, text):
    win = tk.Toplevel(parent.winfo_toplevel())
    win.title(f"Help – {title}")
    win.transient(parent.winfo_toplevel())
    lines = sum(len(line) // 80 + 1 for line in text.splitlines())
    box = scrolledtext.ScrolledText(win, wrap="word", width=82, height=min(28, max(4, lines + 1)), relief="flat",
                                    font=("Segoe UI", 10) if sys.platform == "win32" else None)
    box.insert("1.0", text)
    box.configure(state="disabled")
    box.pack(fill="both", expand=True, padx=12, pady=(12, 0))
    close = ttk.Button(win, text="Close", command=win.destroy)
    close.pack(pady=10)
    win.bind("<Escape>", lambda e: win.destroy())
    close.focus_set()


def child_env():
    """Environment for PixivUtil2: the bundled ffmpeg goes first on PATH, so the default 'ffmpeg.exe' setting finds it."""
    return dict(os.environ, PATH=os.pathsep.join([str(FFMPEG_DIR), os.environ.get("PATH", "")]),
                PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")


def portable(path):
    """The path relative to the app folder when it is inside it, so the folder still works after moving it."""
    path = Path(path).resolve()
    try:
        return str(path.relative_to(HERE))
    except ValueError:
        return str(path)


def resolve_ffmpeg(value):
    """Full path of the ffmpeg the setting points to, as PixivUtil2 started by the GUI finds it, or None."""
    value = value.strip().strip('"')
    if not value:
        return None
    if os.path.dirname(value):
        exe = HERE / os.path.expanduser(value)
        return str(exe) if exe.is_file() else None
    return shutil.which(value, path=child_env()["PATH"])


def detect_ffmpeg():
    """A working value for the ffmpeg setting, or None."""
    if resolve_ffmpeg(FFMPEG_EXE):  # bundled copy, or on PATH
        return FFMPEG_EXE
    for folder in (Path("C:/ffmpeg/bin"), Path.home() / "scoop" / "shims", Path("C:/ProgramData/chocolatey/bin")):
        if (folder / FFMPEG_EXE).is_file():
            return str(folder / FFMPEG_EXE)
    return None


def resolve_irfanview(value):
    """Full path of the IrfanView program in the folder the setting points to, or None."""
    folder = HERE / os.path.expanduser(value.strip().strip('"')) if value.strip() else None
    return next((str(folder / exe) for exe in IRFANVIEW_EXES if folder and (folder / exe).is_file()), None)


def detect_irfanview():
    """A working value for the IrfanViewPath setting, or None."""
    folders = [IRFANVIEW_DIR]
    if sys.platform == "win32":
        import winreg
        for exe in IRFANVIEW_EXES:  # the installer registers its program here
            for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
                try:
                    folders.append(Path(winreg.QueryValue(hive, rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{exe}").strip('"')).parent)
                except OSError:
                    pass
        folders += [Path(os.environ[v]) / "IrfanView" for v in ("ProgramW6432", "ProgramFiles", "ProgramFiles(x86)") if v in os.environ]
    return next((portable(f) for f in folders if resolve_irfanview(str(f))), None)


def ask_path(parent, kind, current, filetypes=None):
    """Open the picker for kind (file, savefile or dir) at the current value. Returns '' when cancelled."""
    path = HERE / os.path.expanduser(current.strip().strip('"')) if current.strip() else HERE
    folder = path if path.is_dir() else path.parent
    while not folder.exists() and folder != folder.parent:
        folder = folder.parent
    if kind == "dir":
        return filedialog.askdirectory(parent=parent, initialdir=folder, mustexist=False)
    types = [*(filetypes or []), ("All files", "*.*")]
    name = "" if path.is_dir() else path.name
    if kind == "savefile":
        return filedialog.asksaveasfilename(parent=parent, initialdir=folder, initialfile=name, filetypes=types,
                                            defaultextension=types[0][1][1:] if filetypes else "")
    return filedialog.askopenfilename(parent=parent, initialdir=folder, initialfile=name, filetypes=types)


def merged_settings(items, gui, loaded, current):
    """{item: value to write}. Settings changed in the GUI since loading win; for the rest the file's current
    value is kept, so what PixivUtil2 (e.g. a refreshed cookie) or a text editor wrote meanwhile survives."""
    merged = {}
    for item in items:
        value = gui[item.option]
        if value == loaded.get(item.option):
            value = current.get(item.section, item.option, fallback=value)
        merged[item] = value
    return merged


def kill_tree(proc):
    """End the process and what it started (ffmpeg), not only Python."""
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True,
                       creationflags=subprocess.CREATE_NO_WINDOW)
    else:
        proc.terminate()


def read_config():
    cp = configparser.RawConfigParser()
    if CONFIG.exists():
        cp.read(CONFIG, encoding="utf-8-sig")
    return cp


def open_path(path):
    if not Path(path).exists():
        messagebox.showinfo("Not found", f"{path} does not exist yet.")
        return
    if sys.platform == "win32":
        os.startfile(path)
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(path)])


if __name__ == "__main__":
    App().mainloop()
