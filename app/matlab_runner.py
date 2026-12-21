"""Backend runner wrapping MATLAB Engine for Python (with CLI fallback & demo mode)."""

from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import tempfile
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


def _find_matlab_bin() -> str | None:
    """Locate the MATLAB executable if installed on this machine."""
    for candidate in (
        os.environ.get("MATLAB_BIN"),
        shutil.which("matlab"),
        "/opt/matlab/bin/matlab",
    ):
        if candidate and os.path.exists(candidate):
            return candidate
    return None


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
    """Manages a MATLAB Engine or CLI session (or demo fallback) for the web IDE."""

    def __init__(self, workspace_dir: Path, plots_dir: Path) -> None:
        self.workspace_dir = workspace_dir.resolve()
        self.plots_dir = plots_dir.resolve()
        self.workspace_dir.mkdir(parents=True, exist_ok=True)
        self.plots_dir.mkdir(parents=True, exist_ok=True)
        self._eng: Any = None
        self._matlab_bin: str | None = _find_matlab_bin()
        self._ws_mat_path = Path(tempfile.gettempdir()) / "colab_matlab_ws.mat"
        self._ws_json_path = Path(tempfile.gettempdir()) / "colab_matlab_ws.json"
        self._demo_mode: bool = not HAS_MATLAB_ENGINE and self._matlab_bin is None

    @property
    def mode(self) -> str:
        if HAS_MATLAB_ENGINE:
            return "matlab"
        if self._matlab_bin is not None:
            return "matlab-cli"
        return "demo"

    def ensure_connected(self) -> None:
        """Connect to a shared MATLAB session or start a new one (Engine mode)."""
        if not HAS_MATLAB_ENGINE or self._eng is not None:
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

            self._eng.eval("set(0, 'DefaultFigureVisible', 'off');", nargout=0)
            escaped_ws = str(self.workspace_dir).replace("'", "''")
            self._eng.eval(f"cd('{escaped_ws}');", nargout=0)
        except Exception:
            self._eng = None
            raise

    def get_status(self) -> dict[str, Any]:
        """Return engine connection status and workspace path."""
        if self._demo_mode:
            return {
                "mode": "demo",
                "connected": True,
                "release": "N/A (Demo Mode)",
                "workspace_dir": str(self.workspace_dir),
            }

        if not HAS_MATLAB_ENGINE and self._matlab_bin is not None:
            return {
                "mode": "matlab-cli",
                "connected": True,
                "release": "CLI",
                "workspace_dir": str(self.workspace_dir),
            }

        try:
            self.ensure_connected()
            connected = self._eng is not None
            release = str(self._eng.version("-release")) if connected else "Unavailable"
            return {
                "mode": "matlab",
                "connected": connected,
                "release": release,
                "workspace_dir": str(self.workspace_dir),
            }
        except Exception as exc:
            return {
                "mode": "matlab",
                "connected": False,
                "release": "Unavailable",
                "workspace_dir": str(self.workspace_dir),
                "error": str(exc),
            }

    def run_code(self, code: str) -> ExecutionResult:
        """Execute MATLAB code, capture text output, figures, and workspace vars."""
        start = time.perf_counter()
        if self._demo_mode:
            return self._run_demo(code, start)
        if not HAS_MATLAB_ENGINE and self._matlab_bin is not None:
            return self._run_cli(code, start)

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

    def _run_cli(self, code: str, start: float) -> ExecutionResult:
        """Execute MATLAB code via `-batch` CLI when matlabengine is unavailable."""
        run_id = uuid.uuid4().hex[:10]
        user_script = Path(tempfile.gettempdir()) / f"user_{run_id}.m"
        runner_script = Path(tempfile.gettempdir()) / f"run_{run_id}.m"
        user_script.write_text(code, encoding="utf-8")

        esc_ws = str(self.workspace_dir).replace("'", "''")
        esc_plots = str(self.plots_dir).replace("'", "''")
        esc_mat = str(self._ws_mat_path).replace("'", "''")
        esc_json = str(self._ws_json_path).replace("'", "''")
        esc_user = str(user_script).replace("'", "''")

        wrapper = (
            "set(0, 'DefaultFigureVisible', 'off');\n"
            f"cd('{esc_ws}');\n"
            f"if exist('{esc_mat}', 'file'), load('{esc_mat}'); end;\n"
            "try\n"
            f"    run('{esc_user}');\n"
            "catch ME__\n"
            "    fprintf(2, '%s\\n', getReport(ME__, 'basic'));\n"
            "end\n"
            "figs__ = flipud(get(groot, 'Children'));\n"
            "for idx__ = 1:numel(figs__)\n"
            f"    fname__ = fullfile('{esc_plots}', sprintf('fig_{run_id}_%d.png', idx__));\n"
            "    try, print(figs__(idx__), fname__, '-dpng', '-r150');\n"
            "    catch, try, saveas(figs__(idx__), fname__); catch, end; end\n"
            "end\n"
            "close all force;\n"
            "clear figs__ idx__ fname__ ME__;\n"
            f"save('{esc_mat}');\n"
            "ws__ = whos;\n"
            "if isempty(ws__)\n"
            "    json__ = '[]';\n"
            "else\n"
            "    entries__ = arrayfun(@(w) struct('name', w.name, 'size', "
            "strjoin(arrayfun(@num2str, w.size, 'UniformOutput', false), 'x'), "
            "'bytes', double(w.bytes), 'class', w.class), ws__);\n"
            "    json__ = jsonencode(entries__);\n"
            "end\n"
            f"fid__ = fopen('{esc_json}', 'w');\n"
            "fwrite(fid__, json__, 'char');\n"
            "fclose(fid__);\n"
        )
        runner_script.write_text(wrapper, encoding="utf-8")

        cmd = [
            self._matlab_bin or "matlab",
            "-nodesktop",
            "-licmode",
            "onlinelicensing",
            "-batch",
            f"run('{str(runner_script).replace(chr(39), chr(39)*2)}')",
        ]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
            success = proc.returncode == 0 and not proc.stderr.strip()
            stdout = proc.stdout
            stderr = proc.stderr
        except subprocess.TimeoutExpired:
            success = False
            stdout = ""
            stderr = "MATLAB execution timed out after 180 seconds."
        finally:
            user_script.unlink(missing_ok=True)
            runner_script.unlink(missing_ok=True)

        plots = sorted(
            f"/static/plots/{p.name}"
            for p in self.plots_dir.glob(f"fig_{run_id}_*.png")
        )
        workspace = self.get_workspace()
        elapsed = (time.perf_counter() - start) * 1000

        return ExecutionResult(
            success=success,
            stdout=stdout,
            stderr=stderr,
            elapsed_ms=round(elapsed, 2),
            plots=plots,
            workspace=workspace,
            mode="matlab-cli",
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
                "try, print(figs__(idx__), fname__, '-dpng', '-r150'); "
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
            pass
        return plots

    def get_workspace(self) -> list[dict[str, Any]]:
        """Return current MATLAB workspace variables via `whos`."""
        if self._demo_mode:
            return []

        if not HAS_MATLAB_ENGINE and self._matlab_bin is not None:
            if self._ws_json_path.exists():
                try:
                    data = json.loads(self._ws_json_path.read_text(encoding="utf-8"))
                    return data if isinstance(data, list) else [data]
                except Exception:
                    return []
            return []

        if self._eng is None:
            return []

        try:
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
        if not HAS_MATLAB_ENGINE and self._matlab_bin is not None:
            self._ws_mat_path.unlink(missing_ok=True)
            self._ws_json_path.unlink(missing_ok=True)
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
