"""Arranca Qdrant, API y web en un solo comando: `uv run poe dev`."""

from __future__ import annotations

import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _resolve(command: list[str]) -> list[str]:
    """Resuelve el ejecutable en PATH.

    En Windows pnpm/npm/vite son .cmd: Popen no los ejecuta directamente, hay que
    pasar por cmd.exe. En el resto de plataformas, la ruta resuelta basta.
    """

    exe = shutil.which(command[0])
    if exe is None:
        return command
    if exe.lower().endswith((".cmd", ".bat")):
        return ["cmd.exe", "/c", exe, *command[1:]]
    return [exe, *command[1:]]


def _stop(processes: list[subprocess.Popen]) -> None:
    for process in processes:
        if process.poll() is not None:
            continue
        if sys.platform == "win32":
            subprocess.run(
                ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                capture_output=True,
                check=False,
            )
        else:
            process.terminate()


def _run(command: list[str]) -> subprocess.Popen:
    printable = " ".join(command)
    print(f"[dev] {printable}", flush=True)
    return subprocess.Popen(command, cwd=ROOT)


def main() -> int:
    processes: list[subprocess.Popen] = []

    try:
        docker = shutil.which("docker")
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
        processes.append(_run(_resolve(["pnpm", "-C", "web", "dev"])))

        print("\n[dev] API http://localhost:8000/docs · web http://localhost:5173", flush=True)
        print("[dev] Ctrl+C para parar\n", flush=True)

        while all(process.poll() is None for process in processes):
            time.sleep(0.4)

    except KeyboardInterrupt:
        print("\n[dev] parando…", flush=True)
    finally:
        _stop(processes)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
