import argparse
import json
from pathlib import Path

import httpx

RAIZ = Path(__file__).resolve().parents[1]
argumentos = argparse.ArgumentParser()
argumentos.add_argument("--base-url", default="https://final-practica-profesional.onrender.com")
base_url = argumentos.parse_args().base_url.rstrip("/")
with httpx.Client(base_url=base_url, timeout=120, trust_env=False) as cliente:
    pagina = cliente.get("/explorar")
    pagina.raise_for_status()
    assert '<title>Plano' in pagina.text
    assert cliente.get("/static/catalogo.js").status_code == 200
    assert cliente.get("/static/estilos.css").status_code == 200
    catalogo = cliente.get("/api/catalogo").json()
    assert catalogo["total"] == 22998
    assert len(catalogo["titulos"]) == 12
    busqueda = cliente.get("/api/catalogo", params={"buscar": "toy story", "plataforma": "disney_plus"}).json()
    assert busqueda["total"] == 9
    assert cliente.get("/api/catalogo", params={"buscar": "toy story", "plataforma": "netflix"}).json()["total"] == 0
    ficha = cliente.get("/api/filmaciones/ds1378").json()
    assert ficha["titulo"] == "Toy Story"
    recomendaciones = cliente.get("/api/filmaciones/ds1378/recomendaciones").json()["titulos"]
    assert len(recomendaciones) == 5
    assert all(filmacion["id"] != ficha["id"] for filmacion in recomendaciones)
    respuesta_tmdb = cliente.get("/api/filmaciones/ds1378/tmdb")
    respuesta_tmdb.raise_for_status()
    estado_tmdb = respuesta_tmdb.json()["estado"]
    informe = {"base_url": base_url, "interfaz_http": pagina.status_code, "entradas": catalogo["total"], "resultados_toy_story_disney": busqueda["total"], "recomendaciones": [filmacion["titulo"] for filmacion in recomendaciones], "tmdb_configurado": catalogo["tmdb_configurado"], "estado_tmdb": estado_tmdb}
    if catalogo["tmdb_configurado"]:
        assert estado_tmdb == "disponible", "La credencial está definida, pero no se pudo obtener la ficha real de TMDB"
    else:
        assert estado_tmdb == "sin_configurar"
nombre_informe = "interfaz_publica.json" if base_url.startswith("https://") else "interfaz_local.json"
(RAIZ / "docs" / nombre_informe).write_text(json.dumps(informe, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(informe, ensure_ascii=False))
