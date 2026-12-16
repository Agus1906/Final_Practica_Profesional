import asyncio

import httpx
import pytest
from fastapi.testclient import TestClient

from main import app
from src.tmdb import crear_servicio_tmdb, elegir_coincidencia, obtener_ficha_tmdb


@pytest.fixture(scope="module")
def cliente_web():
    # Cliente de pruebas reutilizado para validar las rutas de la interfaz web y sus activos estáticos.
    with TestClient(app) as cliente:
        yield cliente


def test_interfaz_y_estaticos(cliente_web):
    # Verifica que /explorar y los archivos HTML/JS/CSS estáticos respondan con HTTP 200.
    respuesta = cliente_web.get("/explorar")
    assert respuesta.status_code == 200
    assert '<html lang="es">' in respuesta.text
    assert cliente_web.get("/static/catalogo.js").status_code == 200
    assert cliente_web.get("/static/estilos.css").status_code == 200


def test_busqueda_filtros_paginacion(cliente_web):
    # Valida filtros combinados, paginación de 12 resultados y búsqueda tolerante a espacios.
    busqueda = cliente_web.get("/api/catalogo", params={"buscar": " TOY STORY ", "plataforma": "disney_plus", "tipo": "Movie"}).json()
    assert busqueda["total"] > 0
    assert all("toy story" in filmacion["titulo"].lower() and filmacion["plataforma"] == "disney_plus" and filmacion["tipo"] == "Movie" for filmacion in busqueda["titulos"])
    inicial = cliente_web.get("/api/catalogo").json()
    segunda = cliente_web.get("/api/catalogo?pagina=2").json()
    assert inicial["total"] == 22998
    assert len(inicial["titulos"]) == len(segunda["titulos"]) == 12
    assert not {filmacion["id"] for filmacion in inicial["titulos"]} & {filmacion["id"] for filmacion in segunda["titulos"]}
    assert cliente_web.get("/api/catalogo?buscar=zzzzzzzzzzzzzzzz").json()["titulos"] == []
    assert cliente_web.get("/api/catalogo?plataforma=inexistente").status_code == 422
    assert cliente_web.get("/api/catalogo?pagina=0").status_code == 422
    tolerante = cliente_web.get("/api/catalogo", params={"buscar": "toys tory"}).json()
    assert tolerante["titulos"][0]["titulo"] == "Toy Story"
    assert tolerante["total"] == 9


def test_representacion_preparada_identica_al_notebook():
    # Comprueba que la matriz tfidf_contenido.npz preguardada coincide con la generada desde cero.
    from pathlib import Path
    import numpy as np
    import pandas as pd
    from src.recomendador import cargar_representacion, entrenar_representacion

    carpeta = Path("datos/procesados")
    catalogo = pd.read_parquet(carpeta / "catalogo.parquet")
    preparada = cargar_representacion(catalogo, carpeta)
    _, recalculada = entrenar_representacion(catalogo)
    assert preparada.shape == recalculada.shape
    np.testing.assert_allclose((preparada - recalculada).data, 0, atol=1e-7)


def test_detalle_y_recomendaciones_por_id(cliente_web):
    # Verifica la ficha individual por ID, sus 5 recomendaciones únicas y el manejo de IDs inexistentes (404).
    ficha = cliente_web.get("/api/filmaciones/ds1378").json()
    assert ficha["titulo"] == "Toy Story"
    assert ficha["descripcion"]
    assert isinstance(ficha["generos"], list)
    sugerencias = cliente_web.get("/api/filmaciones/ds1378/recomendaciones").json()["titulos"]
    assert len(sugerencias) == 5
    assert all(filmacion["titulo"] != ficha["titulo"] for filmacion in sugerencias)
    assert len({filmacion["titulo"] for filmacion in sugerencias}) == 5
    for sufijo in ["", "/tmdb", "/recomendaciones"]:
        assert cliente_web.get("/api/filmaciones/id_inexistente" + sufijo).status_code == 404


def test_no_configurado_no_realiza_peticiones(monkeypatch):
    # Si no hay credenciales de TMDB configuradas, debe devolver estado 'sin_configurar' sin hacer llamadas externas.
    monkeypatch.delenv("TMDB_TOKEN", raising=False)
    monkeypatch.delenv("TMDB_API_KEY", raising=False)

    async def consultar():
        servicio = crear_servicio_tmdb()
        try:
            ficha = await obtener_ficha_tmdb({"id": "ds1378"}, servicio)
            assert ficha["estado"] == "sin_configurar"
            assert ficha["poster"] is None
        finally:
            await servicio["cliente"].aclose()
    asyncio.run(consultar())


def test_coincidencia_no_confunde_remakes_ni_series():
    # Verifica que elegir_coincidencia distinga remakes por año y acepte series de una sola coincidencia.
    pelicula = {"title": "The Thing", "release_year": 1982, "type": "Movie"}
    candidatas = [{"id": 1, "title": "The Thing", "release_date": "2011-01-01"}, {"id": 2, "title": "La cosa", "original_title": "The Thing", "release_date": "1982-01-01"}]
    assert elegir_coincidencia(pelicula, candidatas)["id"] == 2
    assert elegir_coincidencia(pelicula, candidatas[:1]) is None
    assert elegir_coincidencia(pelicula, [candidatas[1], {**candidatas[1], "id": 3}]) is None
    serie = {"title": "Stranger Things", "release_year": 2019, "type": "TV Show"}
    assert elegir_coincidencia(serie, [{"id": 4, "name": "Stranger Things", "first_air_date": "2016-01-01"}])["id"] == 4


@pytest.mark.parametrize("fallo", [None, "imagenes", "401", "429", "timeout", "invalido"])
def test_tmdb_cache_y_respaldo(monkeypatch, fallo):
    # Simula respuestas y fallos HTTP de TMDB (MockTransport) comprobando la reutilización de la caché y la pausa tras 401/429.
    monkeypatch.setenv("TMDB_TOKEN", "credencial_sintetica_solo_para_pruebas")
    peticiones = []

    def responder(peticion):
        peticiones.append(peticion)
        if fallo in ["401", "429"]:
            return httpx.Response(int(fallo))
        if fallo == "timeout":
            raise httpx.ReadTimeout("Tiempo agotado", request=peticion)
        if fallo == "invalido":
            return httpx.Response(200, text="no es JSON")
        if peticion.url.path.endswith("/862"):
            assert peticion.url.params["language"] == "es-AR"
            assert peticion.url.params["append_to_response"] == "images"
            return httpx.Response(503) if fallo == "imagenes" else httpx.Response(200, json={"overview": "Sinopsis de prueba", "images": {"logos": [{"file_path": "/logo.png", "iso_639_1": "es"}]}})
        assert peticion.url.params["language"] == "en-US"
        return httpx.Response(200, json={"results": [{"id": 862, "title": "Toy Story", "release_date": "1995-01-01", "poster_path": "/poster.jpg", "backdrop_path": "/fondo.jpg", "overview": "Sinopsis de prueba"}]})

    async def consultar():
        servicio = crear_servicio_tmdb()
        await servicio["cliente"].aclose()
        servicio["cliente"] = httpx.AsyncClient(base_url="https://api.themoviedb.org/3/", transport=httpx.MockTransport(responder))
        filmacion = {"id": "ds1378", "title": "Toy Story", "release_year": 1995, "type": "Movie"}
        try:
            ficha = await obtener_ficha_tmdb(filmacion, servicio)
            cantidad_peticiones = len(peticiones)
            assert ficha == await obtener_ficha_tmdb(filmacion, servicio)
            assert len(peticiones) == cantidad_peticiones
            assert "credencial_sintetica" not in str(ficha)
            if fallo in [None, "imagenes"]:
                assert ficha["sinopsis"] == "Sinopsis de prueba"
                assert ficha["poster"] == "https://image.tmdb.org/t/p/w500/poster.jpg"
                assert ficha["logo"] == (None if fallo == "imagenes" else "https://image.tmdb.org/t/p/original/logo.png")
            else:
                assert ficha["estado"] == "no_disponible"
            if fallo in ["401", "429"]:
                await obtener_ficha_tmdb({**filmacion, "id": "otro_id"}, servicio)
                assert len(peticiones) == cantidad_peticiones
        finally:
            await servicio["cliente"].aclose()
    asyncio.run(consultar())
