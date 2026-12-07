import os
import sys
import json
from pathlib import Path

import nbformat
from jupyter_client.kernelspec import KernelSpecManager
from jupyter_client import KernelManager
from nbclient import NotebookClient

RAIZ = Path(__file__).resolve().parents[1]
CARPETA_KERNEL = RAIZ / "tmp/kernel"
CARPETA_KERNEL.mkdir(parents=True, exist_ok=True)
(CARPETA_KERNEL / "kernel.json").write_text(
    json.dumps({"argv": [sys.executable, "-m", "ipykernel_launcher", "-f", "{connection_file}"], "display_name": "Proyecto streaming", "language": "python"}), encoding="utf-8"
)
os.environ["JUPYTER_PLATFORM_DIRS"] = "1"
os.environ["IPYTHONDIR"] = str(RAIZ / "tmp/ipython")
os.environ["JUPYTER_RUNTIME_DIR"] = str(RAIZ / "tmp/jupyter")
gestor_kernels = KernelSpecManager(kernel_dirs=[str(RAIZ / "tmp")])

for ruta_notebook in sorted((RAIZ / "notebooks").glob("*.ipynb")):
    notebook = nbformat.read(ruta_notebook, as_version=4)
    nbformat.validate(notebook)
    gestor_kernel = KernelManager(kernel_name="kernel", kernel_spec_manager=gestor_kernels)
    cliente = NotebookClient(notebook, timeout=900, kernel_name="kernel", resources={"metadata": {"path": str(RAIZ)}}, km=gestor_kernel)
    try:
        cliente.execute()
    finally:
        if gestor_kernel.has_kernel:
            gestor_kernel.shutdown_kernel(now=True)
        gestor_kernel.cleanup_resources()
    nbformat.write(notebook, ruta_notebook)
    print(f"Ejecutado: {ruta_notebook.name}", flush=True)
