import hashlib
import json
import sys
from pathlib import Path

import pandas as pd
from scipy.sparse import save_npz

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from src.recomendador import entrenar_representacion

carpeta_procesados = RAIZ / "datos/procesados"
ruta_catalogo = carpeta_procesados / "catalogo.parquet"
catalogo = pd.read_parquet(ruta_catalogo)
_, matriz = entrenar_representacion(catalogo)
save_npz(carpeta_procesados / "tfidf_contenido.npz", matriz)
(carpeta_procesados / "tfidf_contenido.json").write_text(json.dumps({
    "sha256_catalogo": hashlib.sha256(ruta_catalogo.read_bytes()).hexdigest(),
    "forma": list(matriz.shape),
    "normalizacion": "l2",
    "tipo": str(matriz.dtype),
    "origen": "TF-IDF de las mismas descripciones y géneros del notebook de recomendación",
}, indent=2, ensure_ascii=False), encoding="utf-8")
print(f"Representación preparada: {matriz.shape}, {matriz.nnz} valores no nulos")
