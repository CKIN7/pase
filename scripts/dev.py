"""Arranca Qdrant, API y web en un solo comando: `uv run poe dev`."""

from __future__ import annotations

import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _run(command: list[str]) -> subprocess.Popen[bytes]:
    printable = " ".join(command)
    print(f"[dev] {printable}", flush=True)
    return subprocess.Popen(command, cwd=ROOT)


def main() -> int:
    docker = shutil.which("docker")
    processes: list[subprocess.Popen[bytes]] = []

    try:
        if docker:
            print("[dev] docker compose up -d qdrant", flush=True)
            subprocess.run(
                [docker, "compose", "up", "-d", "qdrant"],
                cwd=ROOT,
                check=False,
            )
        else:
            print("[dev] docker no encontrado: se omite Qdrant", flush=True)

        processes.append(
            _run(
                [
                    sys.executable,
                    "-m",
                    "uvicorn",
                    "app.main:app",
                    "--reload",
                    "--app-dir",
                    "backend",
                    "--port",
                    "8000",
                ]
            )
        )
        processes.append(_run(["pnpm", "-C", "web", "dev"]))

        print("\n[dev] API http://localhost:8000/docs · web http://localhost:5173", flush=True)
        print("[dev] Ctrl+C para parar\n", flush=True)

        while all(process.poll() is None for process in processes):
            time.sleep(0.4)

    except KeyboardInterrupt:
        print("\n[dev] parando…", flush=True)
    finally:
        for process in processes:
            if process.poll() is None:
                if sys.platform == "win32":
                    process.send_signal(signal.CTRL_BREAK_EVENT)
                else:
                    process.terminate()
        for process in processes:
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
