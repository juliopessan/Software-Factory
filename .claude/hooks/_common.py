"""Utilitarios dos hooks da Find Factory (somente biblioteca padrao)."""
import json
import os
import sys
from pathlib import Path

PROJECT = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path(__file__).resolve().parents[2])
FACTORY_DIR = PROJECT / "factory"
sys.path.insert(0, str(FACTORY_DIR))

from factory import STRONG_SECRET_RE  # noqa: E402, F401 - fonte unica de verdade para deteccao de segredos


def factory_home():
    return Path(os.environ["FACTORY_HOME"]) if os.environ.get("FACTORY_HOME") else FACTORY_DIR


def read_input():
    try:
        data = json.load(sys.stdin)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def deny(msg):
    """Bloqueia a chamada: exit 2 + stderr volta como feedback ao modelo."""
    print(f"[Find Factory] BLOQUEADO: {msg}", file=sys.stderr)
    sys.exit(2)
