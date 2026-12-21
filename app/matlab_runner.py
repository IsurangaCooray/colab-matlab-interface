"""Backend runner wrapping MATLAB Engine for Python with headless figure capture."""

from __future__ import annotations

import io
import os
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

try:
    import matlab.engine  # type: ignore

    HAS_MATLAB_ENGINE = True
except ImportError:
    matlab = None  # type: ignore
    HAS_MATLAB_ENGINE = False


@dataclass
class ExecutionResult:
    """Result of executing a MATLAB script or command."""

    success: bool
    stdout: str
    stderr: str
    elapsed_ms: float
    plots: list[str] = field(default_factory=list)
    workspace: list[dict[str, Any]] = field(default_factory=list)
    mode: str = "matlab"


class MatlabRunner:
    """Manages a MATLAB Engine session (or demo fallback) for the web IDE."""

    def __init__(self, workspace_dir: Path, plots_dir: Path) -> None:
        self.workspace_dir = workspace_dir.resolve()
        self.plots_dir = plots_dir.resolve()
        self.workspace_dir.mkdir(parents=True, exist_ok=True)
        self.plots_dir.mkdir(parents=True, exist_ok=True)
        self._eng: Any = None
        self._demo_mode: bool = not HAS_MATLAB_ENGINE

    @property
    def mode(self) -> str:
        return "demo" if self._demo_mode else "matlab"

    def ensure_connected(self) -> None:
        """Connect to a shared MATLAB session or start a new one."""
        if self._demo_mode or self._eng is not None:
            return

        try:
            sessions = matlab.engine.find_matlab()
            if sessions:
                self._eng = matlab.engine.connect_matlab(sessions[0])
            else:
                if not os.environ.get("MLM_LICENSE_FILE"):
                    self._eng = matlab.engine.start_matlab("-licmode onlinelicensing")
                else:
                    self._eng = matlab.engine.start_matlab()

            # Prevent GUI window popups in headless environments like Google Colab
            self._eng.eval("set(0, 'DefaultFigureVisible', 'off');", nargout=0)
            escaped_ws = str(self.workspace_dir).replace("'", "''")
            self._eng.eval(f"cd('{escaped_ws}');", nargout=0)
        except Exception:
            self._eng = None
            raise

    def get_status(self) -> dict[str, Any]:
        """Return engine connection status and workspace path."""
        connected = False
        release = "N/A (Demo Mode)"
        if not self._demo_mode:
            try:
                self.ensure_connected()
                connected = self._eng is not None
                if connected:
                    release = str(self._eng.version("-release"))
            except Exception as exc:
                return {
                    "mode": "matlab",
                    "connected": False,
                    "release": "Unavailable",
                    "workspace_dir": str(self.workspace_dir),
                    "error": str(exc),
                }

        return {
            "mode": self.mode,
            "connected": connected if not self._demo_mode else True,
            "release": release,
            "workspace_dir": str(self.workspace_dir),
        }

    def run_code(self, code: str) -> ExecutionResult:
        """Execute MATLAB code, capture text output, figures, and workspace vars."""
        start = time.perf_counter()
        if self._demo_mode:
            return self._run_demo(code, start)

        try:
            self.ensure_connected()
        except Exception as exc:
            elapsed = (time.perf_counter() - start) * 1000
            return ExecutionResult(
                success=False,
                stdout="",
                stderr=f"Failed to connect to MATLAB Engine: {exc}",
                elapsed_ms=round(elapsed, 2),
                mode="matlab",
            )

        out_buf = io.StringIO()
        err_buf = io.StringIO()
        success = True

        try:
            # Close any lingering figures before running
            self._eng.eval("close all force;", nargout=0)
            self._eng.eval(code, nargout=0, stdout=out_buf, stderr=err_buf)
        except Exception as exc:
            success = False
            err_buf.write(str(exc))

        plots = self._capture_figures()
        workspace = self.get_workspace()
        elapsed = (time.perf_counter() - start) * 1000

        return ExecutionResult(
            success=success,
            stdout=out_buf.getvalue(),
            stderr=err_buf.getvalue(),
            elapsed_ms=round(elapsed, 2),
            plots=plots,
            workspace=workspace,
            mode="matlab",
        )

    def _capture_figures(self) -> list[str]:
        """Export any open MATLAB figures to PNG files and close them."""
        if self._eng is None:
            return []

        plots: list[str] = []
        try:
            fig_count = int(self._eng.eval("numel(get(groot, 'Children'))", nargout=1))
            if fig_count <= 0:
                return []

            run_id = uuid.uuid4().hex[:10]
            escaped_dir = str(self.plots_dir).replace("'", "''")
            matlab_export = (
                "figs__ = flipud(get(groot, 'Children')); "
                "for idx__ = 1:numel(figs__), "
                f"fname__ = fullfile('{escaped_dir}', sprintf('fig_{run_id}_%d.png', idx__)); "
                "try, exportgraphics(figs__(idx__), fname__, 'Resolution', 150); "
                "catch, saveas(figs__(idx__), fname__); end; "
                "end; "
                "close all force; clear figs__ idx__ fname__;"
            )
            self._eng.eval(matlab_export, nargout=0)

            for idx in range(1, fig_count + 1):
                filename = f"fig_{run_id}_{idx}.png"
                if (self.plots_dir / filename).exists():
                    plots.append(f"/static/plots/{filename}")
        except Exception:
            # Best-effort figure capture; don't fail code execution if export fails
            pass
        return plots

    def get_workspace(self) -> list[dict[str, Any]]:
        """Return current MATLAB workspace variables via `whos`."""
        if self._demo_mode or self._eng is None:
            return []

        try:
            # Return cell array of {name, size_str, bytes, class}
            info = self._eng.eval(
                "arrayfun(@(w) {w.name, strjoin(arrayfun(@num2str, w.size, 'UniformOutput', false), 'x'), "
                "double(w.bytes), w.class}, whos, 'UniformOutput', false)",
                nargout=1,
            )
            variables: list[dict[str, Any]] = []
            for item in info:
                variables.append(
                    {
                        "name": str(item[0]),
                        "size": str(item[1]),
                        "bytes": int(item[2]),
                        "class": str(item[3]),
                    }
                )
            return variables
        except Exception:
            return []

    def clear_workspace(self) -> None:
        """Clear all variables from the MATLAB workspace."""
        if self._demo_mode:
            return
        self.ensure_connected()
        if self._eng is not None:
            self._eng.eval("clear; clc;", nargout=0)

    def _run_demo(self, code: str, start: float) -> ExecutionResult:
        """Fallback response when running locally without MATLAB installed."""
        elapsed = (time.perf_counter() - start) * 1000
        preview = code.strip().splitlines()[:3]
        snippet = "\n".join(preview) if preview else "(empty)"
        msg = (
            "[Demo Mode] MATLAB Engine is not installed in this Python environment.\n"
            "Run this app inside Google Colab (using colab_launcher.ipynb) with your\n"
            "MathWorks account to execute real MATLAB code.\n\n"
            f"Received code:\n{snippet}"
        )
        return ExecutionResult(
            success=True,
            stdout=msg,
            stderr="",
            elapsed_ms=round(elapsed, 2),
            plots=[],
            workspace=[
                {"name": "demo_var", "size": "1x1", "bytes": 8, "class": "double"}
            ],
            mode="demo",
        )
