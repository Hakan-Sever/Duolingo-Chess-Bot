import json
import os
import sys
import threading
import tkinter as tk
from PIL import Image, ImageTk
from bot import run_bot

if getattr(sys, "frozen", False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

STATS_FILE = os.path.join(BASE_DIR, "stats.json")


def format_duration(seconds):
    hrs, rem = divmod(int(seconds), 3600)
    mins, secs = divmod(rem, 60)
    return f"{hrs:02d}:{mins:02d}:{secs:02d}"


class ChessBotGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("Chess Bot")

        res_dir = getattr(sys, "_MEIPASS", BASE_DIR)
        ico_path = os.path.join(res_dir, "icon.ico")
        png_path = os.path.join(res_dir, "logo.png")

        if os.path.exists(ico_path):
            try:
                self.root.iconbitmap(ico_path)
            except Exception:
                pass

        if os.path.exists(png_path):
            try:
                base_img = Image.open(png_path).convert("RGBA")
                self._icons = [
                    ImageTk.PhotoImage(base_img.resize((sz, sz), Image.Resampling.LANCZOS))
                    for sz in (48, 32, 16)
                ]
                self.root.iconphoto(True, *self._icons)
            except Exception:
                pass

        self.root.geometry("340x340")
        self.root.resizable(False, False)
        self.root.configure(bg="#18181b")
        self.root.attributes("-topmost", True)

        self.stop_event = threading.Event()
        self.worker = None
        self.running = False
        self.expanded = False

        self.session_seconds = 0
        self.session_played = 0
        self.session_won = 0
        self.stats = self._load_stats()

        self.white_castle = tk.BooleanVar(value=True)
        self.black_castle = tk.BooleanVar(value=True)
        self.auto_next = tk.BooleanVar(value=True)

        self._build_ui()
        self._refresh_stats_labels()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self._tick()

    def _load_stats(self):
        default = {"total_seconds": 0, "total_played": 0, "total_won": 0}
        if not os.path.exists(STATS_FILE):
            return default
        try:
            with open(STATS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                default.update({k: int(data.get(k, 0)) for k in default})
        except Exception:
            pass
        return default

    def _save_stats(self):
        try:
            with open(STATS_FILE, "w", encoding="utf-8") as f:
                json.dump(self.stats, f, indent=2)
        except Exception:
            pass

    def _build_ui(self):
        bg = "#18181b"
        card = "#27272a"
        fg = "#f4f4f5"
        muted = "#a1a1aa"

        # Top header with live session timer
        top = tk.Frame(self.root, bg=bg)
        top.pack(fill="x", padx=14, pady=(12, 6))

        tk.Label(
            top, text="Chess Bot", font=("Segoe UI", 12, "bold"), bg=bg, fg=fg
        ).pack(side="left")

        self.status_lbl = tk.Label(
            top,
            text="OFF",
            font=("Consolas", 8, "bold"),
            bg="#3f3f46",
            fg=fg,
            padx=6,
            pady=2,
        )
        self.status_lbl.pack(side="right")

        self.timer_lbl = tk.Label(
            top,
            text="00:00:00",
            font=("Consolas", 10, "bold"),
            bg=bg,
            fg="#38bdf8",
        )
        self.timer_lbl.pack(side="right", padx=(0, 8))

        # Compact options row
        opts = tk.Frame(self.root, bg=bg)
        opts.pack(fill="x", padx=12, pady=(0, 6))

        cb_cfg = {
            "bg": bg,
            "fg": muted,
            "selectcolor": card,
            "activebackground": bg,
            "activeforeground": fg,
            "font": ("Segoe UI", 8),
            "bd": 0,
            "highlightthickness": 0,
        }
        tk.Checkbutton(opts, text="W-Castle", variable=self.white_castle, **cb_cfg).pack(
            side="left"
        )
        tk.Checkbutton(opts, text="B-Castle", variable=self.black_castle, **cb_cfg).pack(
            side="left", padx=8
        )
        tk.Checkbutton(opts, text="Auto-Next", variable=self.auto_next, **cb_cfg).pack(
            side="right"
        )

        # Start / Stop toggle button
        self.toggle_btn = tk.Button(
            self.root,
            text="Start",
            font=("Segoe UI", 10, "bold"),
            bg="#22c55e",
            fg="#09090b",
            activebackground="#16a34a",
            activeforeground="#09090b",
            relief="flat",
            cursor="hand2",
            pady=6,
            command=self.toggle_bot,
        )
        self.toggle_btn.pack(fill="x", padx=14, pady=(0, 8))

        # Log console right below the button
        log_wrap = tk.Frame(self.root, bg=card, padx=1, pady=1)
        log_wrap.pack(fill="x", padx=14)

        self.log_box = tk.Text(
            log_wrap,
            height=11,
            bg="#09090b",
            fg="#d4d4d8",
            font=("Consolas", 8),
            relief="flat",
            state="disabled",
            wrap="word",
            padx=6,
            pady=5,
        )
        self.log_box.pack(fill="both")

        # Bottom details toggle button
        self.details_btn = tk.Button(
            self.root,
            text="Details ▾",
            font=("Segoe UI", 8, "bold"),
            bg=card,
            fg=muted,
            activebackground="#3f3f46",
            activeforeground=fg,
            relief="flat",
            cursor="hand2",
            pady=3,
            command=self.toggle_details,
        )
        self.details_btn.pack(fill="x", padx=14, pady=(8, 0))

        # Expandable stats panel (hidden when collapsed)
        self.details_frame = tk.Frame(self.root, bg=card, padx=10, pady=8)

        tk.Label(
            self.details_frame,
            text="CURRENT SESSION",
            font=("Segoe UI", 7, "bold"),
            bg=card,
            fg="#38bdf8",
        ).pack(anchor="w")

        self.sess_stats_lbl = tk.Label(
            self.details_frame,
            text="",
            font=("Consolas", 8),
            bg=card,
            fg=fg,
            justify="left",
        )
        self.sess_stats_lbl.pack(anchor="w", pady=(2, 8))

        tk.Frame(self.details_frame, bg="#3f3f46", height=1).pack(fill="x", pady=(0, 6))

        tk.Label(
            self.details_frame,
            text="ALL-TIME TOTAL",
            font=("Segoe UI", 7, "bold"),
            bg=card,
            fg="#22c55e",
        ).pack(anchor="w")

        self.total_stats_lbl = tk.Label(
            self.details_frame,
            text="",
            font=("Consolas", 8),
            bg=card,
            fg=fg,
            justify="left",
        )
        self.total_stats_lbl.pack(anchor="w", pady=(2, 0))

    def toggle_details(self):
        self.expanded = not self.expanded
        if self.expanded:
            self.root.geometry("340x485")
            self.details_btn.configure(text="Details ▴")
            self.details_frame.pack(fill="x", padx=14, pady=(6, 10))
        else:
            self.details_frame.pack_forget()
            self.details_btn.configure(text="Details ▾")
            self.root.geometry("340x340")

    def _refresh_stats_labels(self):
        self.timer_lbl.configure(text=format_duration(self.session_seconds))
        self.sess_stats_lbl.configure(
            text=(
                f"Active Time : {format_duration(self.session_seconds)}\n"
                f"Matches     : {self.session_played} played / {self.session_won} won"
            )
        )
        self.total_stats_lbl.configure(
            text=(
                f"Total Time  : {format_duration(self.stats['total_seconds'])}\n"
                f"Matches     : {self.stats['total_played']} played / {self.stats['total_won']} won"
            )
        )

    def _tick(self):
        if self.running:
            self.session_seconds += 1
            self.stats["total_seconds"] += 1
            self._refresh_stats_labels()
            if self.session_seconds % 15 == 0:
                self._save_stats()
        self.root.after(1000, self._tick)

    def log(self, msg):
        def _append():
            self.log_box.configure(state="normal")
            self.log_box.insert("end", msg + "\n")
            if int(self.log_box.index("end-1c").split(".")[0]) > 300:
                self.log_box.delete("1.0", "50.0")
            self.log_box.see("end")
            self.log_box.configure(state="disabled")

        self.root.after(0, _append)

    def set_status(self, text, color="#3f3f46"):
        self.root.after(0, lambda: self.status_lbl.configure(text=text, bg=color))

    def record_match(self, won):
        def _update():
            self.session_played += 1
            self.stats["total_played"] += 1
            if won:
                self.session_won += 1
                self.stats["total_won"] += 1
            self._refresh_stats_labels()
            self._save_stats()

        self.root.after(0, _update)

    def toggle_bot(self):
        if self.worker and self.worker.is_alive():
            self.stop_event.set()
            self.toggle_btn.configure(state="disabled", text="Stopping...")
            return

        self.session_seconds = 0
        self.session_played = 0
        self.session_won = 0
        self._refresh_stats_labels()

        self.stop_event.clear()
        self.running = True
        self.toggle_btn.configure(
            text="Stop",
            bg="#ef4444",
            fg="#ffffff",
            activebackground="#dc2626",
            activeforeground="#ffffff",
        )

        self.worker = threading.Thread(
            target=self._run_worker,
            args=(
                self.white_castle.get(),
                self.black_castle.get(),
                self.auto_next.get(),
            ),
            daemon=True,
        )
        self.worker.start()

    def _run_worker(self, w_castle, b_castle, auto_next):
        try:
            run_bot(
                white_castle=w_castle,
                black_castle=b_castle,
                auto_next=auto_next,
                stop_event=self.stop_event,
                on_log=self.log,
                on_status=self.set_status,
                on_match_end=self.record_match,
            )
        finally:
            self.root.after(0, self._reset_ui)

    def _reset_ui(self):
        self.running = False
        self._save_stats()
        self.set_status("OFF", "#3f3f46")
        self.toggle_btn.configure(
            state="normal",
            text="Start",
            bg="#22c55e",
            fg="#09090b",
            activebackground="#16a34a",
            activeforeground="#09090b",
        )

    def _on_close(self):
        self.stop_event.set()
        self._save_stats()
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    app = ChessBotGUI(root)
    root.mainloop()