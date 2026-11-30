#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Company Deep Research - Cross-Platform Headless PDF Exporter
Zero-dependency (Python 3.7+ standard library only) helper for Stage 7.

Features:
  - Auto-detects Microsoft Edge / Google Chrome / Chromium on Windows, macOS, and Linux.
  - Stages HTML and PDF in a local temp directory with an isolated --user-data-dir
    to avoid headless print failures on cloud-mounted drives (e.g. Google Drive / OneDrive).
  - Moves generated PDF to target path safely across drives and cleans up temp files.
  - Degrades gracefully when no Chromium-based browser is installed (exit code 2).
"""

import argparse
import json
import os
import pathlib
import platform
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from typing import List, Optional


def candidate_browsers() -> List[str]:
    system = platform.system().lower()
    paths: List[str] = []

    if system == "windows":
        prog_x86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
        prog = os.environ.get("ProgramFiles", r"C:\Program Files")
        local_app = os.environ.get("LOCALAPPDATA", "")
        paths.extend([
            os.path.join(prog_x86, "Microsoft", "Edge", "Application", "msedge.exe"),
            os.path.join(prog, "Microsoft", "Edge", "Application", "msedge.exe"),
            os.path.join(prog, "Google", "Chrome", "Application", "chrome.exe"),
            os.path.join(prog_x86, "Google", "Chrome", "Application", "chrome.exe"),
        ])
        if local_app:
            paths.extend([
                os.path.join(local_app, "Microsoft", "Edge", "Application", "msedge.exe"),
                os.path.join(local_app, "Google", "Chrome", "Application", "chrome.exe"),
            ])
        for cmd in ("msedge", "chrome", "chromium"):
            found = shutil.which(cmd)
            if found:
                paths.append(found)
    elif system == "darwin":
        paths.extend([
            "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            "/Applications/Chromium.app/Contents/MacOS/Chromium",
        ])
        for cmd in ("microsoft-edge", "google-chrome", "chromium"):
            found = shutil.which(cmd)
            if found:
                paths.append(found)
    else:
        for cmd in ("microsoft-edge", "microsoft-edge-stable", "google-chrome", "google-chrome-stable", "chromium", "chromium-browser"):
            found = shutil.which(cmd)
            if found:
                paths.append(found)

    seen = set()
    unique: List[str] = []
    for p in paths:
        if p and p not in seen and os.path.isfile(p):
            seen.add(p)
            unique.append(p)
    return unique


def find_browser(explicit: Optional[str] = None) -> Optional[str]:
    if explicit:
        if os.path.isfile(explicit):
            return explicit
        found = shutil.which(explicit)
        if found:
            return found
        return None
    cands = candidate_browsers()
    return cands[0] if cands else None


def cleanup_stale_workdirs(base_dir: pathlib.Path, max_age_hours: float = 1.0) -> int:
    """Remove orphaned staging dirs left by earlier runs.

    On Windows the browser process may still hold handles on its profile directory
    after the export returns, so an immediate rmtree can fail silently. Stale dirs
    are swept on the next run instead.
    """
    removed = 0
    try:
        now = time.time()
        for child in base_dir.glob("cdr_pdf_*"):
            try:
                if not child.is_dir():
                    continue
                if now - child.stat().st_mtime < max_age_hours * 3600:
                    continue
                shutil.rmtree(str(child), ignore_errors=True)
                if not child.exists():
                    removed += 1
            except Exception:
                continue
    except Exception:
        pass
    return removed


def export_html_to_pdf(
    input_html: str,
    output_pdf: Optional[str] = None,
    tmp_base: Optional[str] = None,
    browser_override: Optional[str] = None,
    timeout: int = 60,
) -> dict:
    src = pathlib.Path(input_html).resolve()
    if not src.is_file():
        raise FileNotFoundError("Input HTML not found: {}".format(src))

    dst = pathlib.Path(output_pdf).resolve() if output_pdf else src.with_suffix(".pdf")
    dst.parent.mkdir(parents=True, exist_ok=True)

    browser = find_browser(browser_override)
    if not browser:
        return {
            "status": "skipped_no_browser",
            "input_html": str(src),
            "output_pdf": None,
            "message": "未检测到本机 Edge/Chrome/Chromium，已保留 HTML 文件；可用任意浏览器打开后选择打印另存为 A4 PDF。",
        }

    base_dir = pathlib.Path(tmp_base).resolve() if tmp_base else pathlib.Path(tempfile.gettempdir())
    base_dir.mkdir(parents=True, exist_ok=True)
    cleanup_stale_workdirs(base_dir, max_age_hours=1.0)
    work_dir = base_dir / ("cdr_pdf_" + uuid.uuid4().hex[:10])
    profile_dir = base_dir / "_browser_profile"
    work_dir.mkdir(parents=True, exist_ok=True)
    profile_dir.mkdir(parents=True, exist_ok=True)

    staged_html = work_dir / "report.html"
    staged_pdf = work_dir / "report.pdf"

    try:
        shutil.copy2(str(src), str(staged_html))
        html_uri = staged_html.as_uri()

        cmd = [
            browser,
            "--headless=new",
            "--disable-gpu",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-extensions",
            "--allow-file-access-from-files",
            "--user-data-dir={}".format(profile_dir),
            "--virtual-time-budget=8000",
            "--run-all-compositor-stages-before-draw",
            "--no-pdf-header-footer",
            "--print-to-pdf={}".format(staged_pdf),
            html_uri,
        ]
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout,
            check=False,
        )

        # Fallback for older Chromium builds that only accept --headless
        if not staged_pdf.is_file() or staged_pdf.stat().st_size == 0:
            cmd_legacy = [c.replace("--headless=new", "--headless") for c in cmd]
            proc = subprocess.run(
                cmd_legacy,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=timeout,
                check=False,
            )

        if not staged_pdf.is_file() or staged_pdf.stat().st_size == 0:
            stderr_txt = proc.stderr.decode("utf-8", errors="replace").strip()
            raise RuntimeError("PDF 未生成（exit={}）: {}".format(proc.returncode, stderr_txt[:400]))

        shutil.copy2(str(staged_pdf), str(dst))
        size_bytes = dst.stat().st_size
        return {
            "status": "ok",
            "browser": browser,
            "input_html": str(src),
            "output_pdf": str(dst),
            "size_bytes": size_bytes,
        }
    finally:
        for _ in range(3):
            shutil.rmtree(str(work_dir), ignore_errors=True)
            if not work_dir.exists():
                break
            time.sleep(0.4)


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass

    parser = argparse.ArgumentParser(
        description="Export a standalone HTML research report to A4 PDF using local Edge/Chrome headless."
    )
    parser.add_argument("input_html", help="Path to source HTML file")
    parser.add_argument("output_pdf", nargs="?", default=None, help="Target PDF path (default: same name with .pdf)")
    parser.add_argument("--tmp-dir", default=None, help="Local temp directory for staging (avoids cloud drive issues)")
    parser.add_argument("--browser", default=None, help="Optional explicit path to Edge/Chrome/Chromium executable")
    parser.add_argument("--timeout", type=int, default=60, help="Subprocess timeout in seconds (default: 60)")
    args = parser.parse_args()

    try:
        res = export_html_to_pdf(
            input_html=args.input_html,
            output_pdf=args.output_pdf,
            tmp_base=args.tmp_dir,
            browser_override=args.browser,
            timeout=args.timeout,
        )
    except Exception as exc:
        err = {"status": "error", "error": str(exc), "input_html": args.input_html}
        sys.stderr.write(json.dumps(err, ensure_ascii=False, indent=2) + "\n")
        return 1

    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("status") == "ok" else 2


if __name__ == "__main__":
    sys.exit(main())
