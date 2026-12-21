"""Lightweight Windows/Desktop launcher for Colab MATLAB Interface.

Provides:
1. Interactive Colab login/start button (opens colab_launcher.ipynb in browser)
2. Standalone app-window connection to a Colab Cloudflare tunnel URL
3. Optional local mode (Demo Mode or local MATLAB Engine)
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
import time
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import messagebox

DEFAULT_COLAB_NOTEBOOK_URL = (
    "https://colab.research.google.com/github/IsurangaCooray/"
    "colab-matlab-interface/blob/main/colab_launcher.ipynb"
)
CONFIG_PATH = Path.home() / ".colab_matlab_launcher.json"


def load_config() -> dict[str, str]:
    if CONFIG_PATH.exists():
        try:
            return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def save_config(data: dict[str, str]) -> None:
    try:
        CONFIG_PATH.write_text(json.dumps(data, indent=2), encoding="utf-8")
    except Exception:
        pass


def find_app_browser() -> str | None:
    """Locate Edge or Chrome on Windows/Linux/macOS for standalone --app= mode."""
    candidates = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    ]
    for path in candidates:
        if os.path.exists(path):
            return path
    for cmd in ("msedge", "google-chrome", "chromium", "chrome"):
        found = shutil.which(cmd)
        if found:
            return found
    return None


def open_standalone_window(url: str) -> None:
    """Open URL in a minimal app-mode window (no browser tabs), or default browser."""
    browser = find_app_browser()
    if browser:
        subprocess.Popen([browser, f"--app={url}"])
    else:
        webbrowser.open(url)


class LauncherApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Colab MATLAB Launcher")
        self.root.geometry("540x360")
        self.root.resizable(False, False)
        self.local_proc: subprocess.Popen | None = None

        cfg = load_config()

        pad = {"padx": 14, "pady": 6}

        tk.Label(
            root,
            text="Colab MATLAB Lightweight Interface",
            font=("Segoe UI", 13, "bold"),
        ).pack(pady=(14, 4))

        tk.Label(
            root,
            text="Step 1: Open Google Colab in your browser to sign in and start the VM.",
            fg="#475569",
        ).pack(**pad)

        colab_frame = tk.Frame(root)
        colab_frame.pack(fill="x", **pad)
        self.colab_url_var = tk.StringVar(
            value=cfg.get("colab_url", DEFAULT_COLAB_NOTEBOOK_URL)
        )
        tk.Entry(colab_frame, textvariable=self.colab_url_var).pack(
            side="left", fill="x", expand=True, padx=(0, 8)
        )
        tk.Button(
            colab_frame,
            text="Open Colab in Browser",
            command=self.open_colab,
            bg="#2563eb",
            fg="white",
            relief="flat",
            padx=10,
            pady=4,
        ).pack(side="right")

        tk.Label(
            root,
            text="Step 2: Paste the trycloudflare.com URL printed by Colab and launch:",
            fg="#475569",
        ).pack(pady=(14, 4), padx=14)

        tunnel_frame = tk.Frame(root)
        tunnel_frame.pack(fill="x", **pad)
        self.tunnel_url_var = tk.StringVar(value=cfg.get("tunnel_url", ""))
        tk.Entry(tunnel_frame, textvariable=self.tunnel_url_var).pack(
            side="left", fill="x", expand=True, padx=(0, 8)
        )
        tk.Button(
            tunnel_frame,
            text="Connect App Window",
            command=self.connect_tunnel,
            bg="#16a34a",
            fg="white",
            relief="flat",
            padx=10,
            pady=4,
        ).pack(side="right")

        tk.Frame(root, height=1, bg="#cbd5e1").pack(fill="x", padx=14, pady=14)

        tk.Label(
            root,
            text="Or run locally on this PC (Demo Mode / Local MATLAB):",
            fg="#475569",
        ).pack(**pad)

        tk.Button(
            root,
            text="Launch Local Mode (127.0.0.1:8000)",
            command=self.launch_local,
            bg="#334155",
            fg="white",
            relief="flat",
            padx=14,
            pady=6,
        ).pack(pady=4)

        self.status_var = tk.StringVar(value="Ready.")
        tk.Label(root, textvariable=self.status_var, fg="#64748b").pack(pady=(10, 0))

        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    def _save_urls(self) -> None:
        save_config(
            {
                "colab_url": self.colab_url_var.get().strip(),
                "tunnel_url": self.tunnel_url_var.get().strip(),
            }
        )

    def open_colab(self) -> None:
        url = self.colab_url_var.get().strip()
        if not url.startswith("http"):
            messagebox.showerror("Invalid URL", "Please enter a valid Colab URL.")
            return
        self._save_urls()
        webbrowser.open(url)
        self.status_var.set("Opened Colab in browser. Run cells 1-4A, then paste tunnel URL.")

    def connect_tunnel(self) -> None:
        url = self.tunnel_url_var.get().strip()
        if not url.startswith("http"):
            messagebox.showerror(
                "Missing Tunnel URL",
                "Paste the https://...trycloudflare.com URL printed by Colab cell 4A.",
            )
            return
        self._save_urls()
        open_standalone_window(url)
        self.status_var.set("Launched standalone IDE window connected to Colab.")

    def launch_local(self) -> None:
        if self.local_proc is None or self.local_proc.poll() is not None:
            app_root = Path(__file__).resolve().parent
            if not (app_root / "app" / "server.py").exists():
                messagebox.showerror(
                    "Local Server Not Found",
                    "Place the .exe in the project folder to run Local Mode, "
                    "or use Connect App Window with a Colab URL.",
                )
                return
            self.status_var.set("Starting local server...")

            def _start() -> None:
                self.local_proc = subprocess.Popen(
                    [sys.executable, "-m", "uvicorn", "app.server:app", "--host", "127.0.0.1", "--port", "8000"],
                    cwd=str(app_root),
                )
                time.sleep(2)
                open_standalone_window("http://127.0.0.1:8000")
                self.status_var.set("Local IDE running at http://127.0.0.1:8000")

            threading.Thread(target=_start, daemon=True).start()
        else:
            open_standalone_window("http://127.0.0.1:8000")

    def on_close(self) -> None:
        if self.local_proc is not None and self.local_proc.poll() is None:
            self.local_proc.terminate()
        self.root.destroy()


def main() -> None:
    root = tk.Tk()
    LauncherApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
