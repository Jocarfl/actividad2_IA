import os
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest
import uvicorn

import app.main as main_module
from app.booking_service import BookingService
from app.database import Database

E2E_BACKEND_HOST = "127.0.0.1"
E2E_BACKEND_PORT = 8001
E2E_FRONTEND_HOST = "127.0.0.1"
E2E_FRONTEND_PORT = 5173


def _wait_for_http(
    url: str, timeout: float = 20.0, process: subprocess.Popen | None = None
) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if process is not None and process.poll() is not None:
            stderr = ""
            if process.stderr:
                stderr = process.stderr.read().decode(errors="replace")
            raise RuntimeError(
                f"El servidor terminó antes de arrancar ({url}).\n{stderr}"
            )
        try:
            response = httpx.get(url, timeout=1.0)
            if response.status_code < 500:
                return
        except httpx.HTTPError:
            pass
        time.sleep(0.25)
    raise TimeoutError(f"El servidor no respondió a tiempo en {url}")


@pytest.fixture(scope="session")
def frontend_url(tmp_path_factory: pytest.TempPathFactory) -> Iterator[str]:
    """Arranca backend (BD temporal aislada) + frontend Vite para las pruebas E2E."""
    # 1. Configurar BD SQLite temporal sin tocar peluqueria.db
    e2e_db_path = tmp_path_factory.mktemp("e2e_db") / "e2e_peluqueria.db"
    e2e_db = Database(db_path=e2e_db_path)
    e2e_db.init_db()

    original_db = main_module.db
    original_service = main_module.booking_service
    main_module.db = e2e_db
    main_module.booking_service = BookingService(e2e_db)

    # 2. Arrancar Uvicorn en hilo secundario
    config = uvicorn.Config(
        main_module.app,
        host=E2E_BACKEND_HOST,
        port=E2E_BACKEND_PORT,
        log_level="warning",
    )
    server = uvicorn.Server(config)
    server.install_signal_handlers = lambda: None  # Evita error de señales fuera del hilo principal

    backend_thread = threading.Thread(target=server.run, daemon=True)
    backend_thread.start()

    backend_url = f"http://{E2E_BACKEND_HOST}:{E2E_BACKEND_PORT}"
    vite_url = f"http://{E2E_FRONTEND_HOST}:{E2E_FRONTEND_PORT}"
    vite_proc: subprocess.Popen | None = None

    try:
        _wait_for_http(f"{backend_url}/api/services", timeout=15.0)

        # 3. Arrancar Vite apuntando al backend temporal de pruebas
        frontend_dir = Path(__file__).resolve().parents[3] / "frontend"
        npm_cmd = "npm.cmd" if sys.platform == "win32" else "npm"
        env = {**os.environ, "VITE_API_URL": backend_url}

        vite_proc = subprocess.Popen(
            [
                npm_cmd,
                "run",
                "dev",
                "--",
                "--host",
                E2E_FRONTEND_HOST,
                "--port",
                str(E2E_FRONTEND_PORT),
                "--strictPort",
            ],
            cwd=frontend_dir,
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )

        _wait_for_http(vite_url, timeout=25.0, process=vite_proc)
        yield vite_url
    finally:
        if vite_proc is not None and vite_proc.poll() is None:
            if sys.platform == "win32":
                subprocess.run(
                    ["taskkill", "/F", "/T", "/PID", str(vite_proc.pid)],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=False,
                )
            else:
                vite_proc.terminate()
                try:
                    vite_proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    vite_proc.kill()

        server.should_exit = True
        backend_thread.join(timeout=5)

        main_module.db = original_db
        main_module.booking_service = original_service