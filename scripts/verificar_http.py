import argparse
import json
from pathlib import Path

import httpx

RAIZ = Path(__file__).resolve().parents[1]
argumentos = argparse.ArgumentParser()
argumentos.add_argument("--base-url", default="http://127.0.0.1:8010")
base_url = argumentos.parse_args().base_url.rstrip("/")
evidencia = json.loads((RAIZ / "docs/evidencia_endpoints.json").read_text(encoding="utf-8"))
verificaciones = []
with httpx.Client(base_url=base_url, timeout=120, trust_env=False) as cliente:
    for consulta in evidencia:
        respuesta = cliente.get(consulta["ruta"])
        if respuesta.status_code != consulta["estado_http"] or respuesta.json() != consulta["respuesta"]:
            raise AssertionError(f"Respuesta inesperada en {consulta['ruta']}: HTTP {respuesta.status_code}")
        verificaciones.append({"ruta": consulta["ruta"], "estado_http": respuesta.status_code, "respuesta": respuesta.json()})
    cliente.get("/docs").raise_for_status()
    especificacion = cliente.get("/openapi.json")
    especificacion.raise_for_status()
    rutas_requeridas = {"/", "/cantidad_filmaciones_mes/{mes}", "/cantidad_filmaciones_dia/{dia}", "/score_titulo/{titulo}", "/votos_titulo/{titulo}", "/get_actor/{nombre_actor}", "/get_director/{nombre_director}", "/recomendacion/{titulo}"}
    if not rutas_requeridas <= set(especificacion.json()["paths"]):
        raise AssertionError("La especificación no incluye todas las rutas originales")
nombre_evidencia = "verificacion_http.json" if base_url.startswith("http://127.0.0.1") else "verificacion_publica.json"
(RAIZ / "docs" / nombre_evidencia).write_text(json.dumps({"base_url": base_url, "consultas": verificaciones, "docs": 200, "openapi": 200}, indent=2, ensure_ascii=False), encoding="utf-8")
print(f"10 consultas HTTP y documentación verificadas en {base_url}")
