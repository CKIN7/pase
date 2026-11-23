"""Carga de prompts versionados.

Un prompt no se edita en caliente: se crea la versión siguiente. El hash se guarda en
la traza para poder atribuir una regresión a un cambio concreto.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

PROMPTS_DIR = Path(__file__).resolve().parent


class PromptNotFound(LookupError):
    pass


def load_prompt(task: str, version_file: str) -> str:
    path = PROMPTS_DIR / task / version_file
    if not path.is_file():
        raise PromptNotFound(f"prompt no encontrado: {task}/{version_file}")
    return path.read_text(encoding="utf-8").strip()


def prompt_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]
