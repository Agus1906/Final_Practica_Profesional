import json
import sys
from pathlib import Path
from time import perf_counter
from urllib.parse import quote

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

import pandas as pd
import psutil
from fastapi.testclient import TestClient

from main import app

consultas = [
    "/cantidad_filmaciones_mes/enero",
    "/cantidad_filmaciones_dia/mi%C3%A9rcoles",
    "/score_titulo/Toy%20Story",
    "/get_actor/Tim%20Allen",
    "/get_director/John%20Cherry",
    "/recomendacion/Toy%20Story",
]
evidencia = []
inicio_carga = perf_counter()
with TestClient(app) as cliente:
    segundos_carga = perf_counter() - inicio_carga
    con_votos = app.state.catalogo[app.state.catalogo.vote_count >= app.state.umbral_votos].iloc[0]
    consultas.insert(3, "/votos_titulo/" + quote(con_votos.title, safe=""))
    for ruta_consulta in consultas:
        inicio_consulta = perf_counter()
        respuesta = cliente.get(ruta_consulta)
        duracion_ms = 1000 * (perf_counter() - inicio_consulta)
        respuesta.raise_for_status()
        evidencia.append({"ruta": ruta_consulta, "estado_http": respuesta.status_code, "duracion_ms": round(duracion_ms, 2), "respuesta": respuesta.json()})
    for ruta_consulta in ["/votos_titulo/Toy%20Story", "/score_titulo/titulo_inexistente_999", "/cantidad_filmaciones_dia/32"]:
        respuesta = cliente.get(ruta_consulta)
        evidencia.append({"ruta": ruta_consulta, "estado_http": respuesta.status_code, "respuesta": respuesta.json()})
    medicion_memoria = {"carga_segundos": round(segundos_carga, 3), "rss_proceso_mb": round(psutil.Process().memory_info().rss / 1e6, 2), "nota": "Medición local Windows con TestClient y dependencias de desarrollo importadas; no es una medición del contenedor de Render."}
(RAIZ / "docs/evidencia_endpoints.json").write_text(json.dumps(evidencia, ensure_ascii=False, indent=2), encoding="utf-8")
(RAIZ / "docs/medicion_local.json").write_text(json.dumps(medicion_memoria, ensure_ascii=False, indent=2), encoding="utf-8")
secciones = ["# Evidencia de funcionamiento local", "Respuestas reales obtenidas con FastAPI TestClient y el catálogo procesado. La verificación HTTP sobre Uvicorn se registra por separado. Los tiempos varían por equipo."]
for consulta in evidencia:
    secciones.extend([f"## GET `{consulta['ruta']}`", f"HTTP {consulta['estado_http']}", "```json\n" + json.dumps(consulta["respuesta"], ensure_ascii=False, indent=2) + "\n```"])
(RAIZ / "docs/evidencia_endpoints.md").write_text("\n\n".join(secciones), encoding="utf-8")
print(json.dumps(medicion_memoria))
print(pd.DataFrame([{clave: valor for clave, valor in consulta.items() if clave != "respuesta"} for consulta in evidencia]).to_string(index=False))
