import socket
import subprocess
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
with socket.socket() as reserva_puerto:
    reserva_puerto.bind(("127.0.0.1", 0))
    puerto = reserva_puerto.getsockname()[1]
servidor = subprocess.Popen([sys.executable, "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", str(puerto)], cwd=RAIZ)
try:
    for intento in range(60):
        if servidor.poll() is not None:
            raise RuntimeError("Uvicorn terminó antes de aceptar conexiones")
        try:
            with socket.create_connection(("127.0.0.1", puerto), timeout=1):
                break
        except (ConnectionRefusedError, TimeoutError):
            time.sleep(0.5)
    else:
        raise TimeoutError("Uvicorn no inició en el tiempo previsto")
    subprocess.run([sys.executable, "scripts/verificar_http.py", "--base-url", f"http://127.0.0.1:{puerto}"], cwd=RAIZ, check=True)
finally:
    servidor.terminate()
    servidor.wait(timeout=15)
