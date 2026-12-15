"""Controla a aplicação alvo (OWASP Juice Shop) executada em Docker."""
from __future__ import annotations

import subprocess
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen


def is_ready(url: str, timeout: float = 3.0) -> bool:
    try:
        with urlopen(url, timeout=timeout) as response:
            return 200 <= response.status < 500
    except (URLError, TimeoutError, OSError):
        return False


def compose(compose_file: Path, *args: str) -> None:
    if not compose_file.is_file():
        raise FileNotFoundError(f"Arquivo Docker Compose não encontrado: {compose_file}")
    command = ["docker", "compose", "-f", str(compose_file), *args]
    try:
        completed = subprocess.run(command, cwd=compose_file.parents[1], check=False)
    except FileNotFoundError as exc:
        raise RuntimeError(
            "Docker CLI não encontrado. Instale/abra o Docker e tente novamente."
        ) from exc
    if completed.returncode != 0:
        raise RuntimeError(f"Falha no comando: {' '.join(command)} (código {completed.returncode}).")


def ensure_running(base_url: str, compose_file: Path, start_if_needed: bool, wait_seconds: int = 90) -> None:
    """Garante que a aplicação responde; sobe o Docker Compose se pedido."""
    if is_ready(base_url):
        print(f"[app] Juice Shop já está disponível em {base_url}")
        return
    if not start_if_needed:
        raise RuntimeError(f"Juice Shop não respondeu em {base_url}. Inicie-o com --start-app.")

    print("[app] Juice Shop indisponível. Iniciando o serviço incorporado...")
    compose(compose_file, "up", "-d")
    deadline = time.monotonic() + wait_seconds
    while time.monotonic() < deadline:
        if is_ready(base_url):
            print(f"[app] Juice Shop pronto em {base_url}")
            return
        time.sleep(2)

    try:
        compose(compose_file, "logs", "--tail", "60")
    except RuntimeError:
        pass
    raise TimeoutError(f"O Juice Shop não respondeu em {base_url} após {wait_seconds}s.")
