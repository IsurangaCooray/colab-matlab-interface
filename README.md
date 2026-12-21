# Colab MATLAB Lightweight Interface

A lightweight, open-source browser IDE that lets you run **MATLAB** on **Google Colab** (using Colab's CPU/GPU/RAM) and work from any low-power laptop with just a web browser.

## Features
- **Lightweight Web IDE** (`FastAPI` + vanilla HTML/CSS/JS — zero heavy frontend build or desktop overhead)
- **Script Editor & Command Runner** (`Ctrl+Enter` to run, `Ctrl+S` to save)
- **Automatic Headless Figure Capture** (`plot`, `surf`, etc. are automatically exported to PNG and displayed in the browser without X11/GUI errors)
- **Workspace Variable Inspector** (`whos` table + Clear Workspace)
- **Persistent File Manager** (save/open/upload `.m` scripts and data files, with optional Google Drive mounting in Colab)
- **Optional Full Desktop Mode** via MathWorks' official `jupyter-matlab-proxy` (`matlab-proxy-app`) in `colab_launcher.ipynb`
- **Local Demo Mode** when run on a machine without MATLAB installed, so you can test and customize the UI anywhere

---

## Quick Start on Google Colab
1. Upload or open `colab_launcher.ipynb` in [Google Colab](https://colab.research.google.com/).
2. Update `REPO_URL` in Cell 1 to your GitHub repository URL.
3. Run **Cell 1** (clone repo + mount Google Drive) and **Cell 2** (install MATLAB via MathWorks' official `mpm`).
4. Run **Cell 3** to authenticate with **your own** university/individual MathWorks account (supports Online Licensing & MathWorks OTP).
5. Run **Cell 4A** to open the Lightweight Web IDE (with `USE_CLOUDFLARE_TUNNEL` enabled, it also prints a `https://....trycloudflare.com` URL), or **Cell 4B** to open the full `matlab-proxy` desktop.

---

## Windows Desktop `.exe` & Installer (Optional)
If you want a standalone desktop app on a low-power Windows laptop (no Python required for end users):

### Option 1: Download the Windows Installer (GitHub Releases)
1. Go to the **Releases** page of this repository and download `ColabMatlabLauncher-Setup.exe`.
2. Run the installer (installs per-user; **no Administrator rights required**).
3. Launch **Colab MATLAB Launcher** from the Start Menu or Desktop:
   - Click **Open Colab in Browser** to sign in with Google and run `colab_launcher.ipynb`.
   - Paste the `trycloudflare.com` URL printed by Cell 4A and click **Connect App Window** to open the IDE in a clean standalone window.

### Option 2: Build Locally or Trigger a Release
- **Local `.exe` build:** Run `build_exe.bat` (creates `dist\ColabMatlabLauncher.exe`). If you have [Inno Setup 6](https://jrsoftware.org/isinfo.php) installed, compile `installer.iss` to produce `dist\ColabMatlabLauncher-Setup.exe`.
- **Automatic GitHub Release:** Push a version tag (`git tag v1.0.0 && git push origin v1.0.0`) or run the **Build Windows Installer** workflow from the **Actions** tab.

---

## Running Locally (Demo Mode or Local MATLAB)
```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.server:app --host 127.0.0.1 --port 8000
```
Open `http://127.0.0.1:8000` in your browser. If `matlabengine` is not installed locally, the app runs in **Demo Mode** so you can still preview the UI and file manager.

---

## Copyright, Licensing & Trademark Notice
- **Open-Source Code:** All code in this repository is licensed under the [MIT License](LICENSE).
- **No Proprietary Files Included:** This repository does **not** contain any MathWorks or MATLAB source code, binaries, installers, or license files.
- **User-Provided License:** Users download the official MathWorks Package Manager (`mpm`) directly from MathWorks at runtime and must authenticate with **their own** valid MathWorks / university license.
- **Trademarks:** *MATLAB* is a registered trademark of The MathWorks, Inc. This project is an independent community tool and is not affiliated with, endorsed by, or sponsored by The MathWorks, Inc.
