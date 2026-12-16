import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from main import app
from src.comun import normalizar


@pytest.fixture(scope="module")
def cliente():
    # Levanta la API con su lifespan una sola vez para toda la suite de pruebas.
    with TestClient(app) as cliente_api:
        yield cliente_api


def test_conciliacion_catalogo(cliente):
    # Verifica los totales esperados de títulos, IDs únicos y votos depurados.
    catalogo = app.state.catalogo
    assert len(catalogo) == 22998
    assert catalogo.id.is_unique
    assert int(catalogo.vote_count.sum()) == 2001677


def test_calendario_y_normalizacion(cliente):
    # Comprueba normalización de tildes/espacios y consistencia de sumas mensuales/diarias.
    catalogo = app.state.catalogo
    respuesta = cliente.get("/cantidad_filmaciones_dia/ MIÉRCOLES ")
    assert respuesta.status_code == 200
    assert respuesta.json()["cantidad"] == int((catalogo.date_added.dt.day_of_week == 2).sum())
    assert respuesta.json()["excluidos_sin_fecha"] == int(catalogo.date_added.isna().sum())
    assert sum(cliente.get(f"/cantidad_filmaciones_mes/{mes}").json()["cantidad"] for mes in ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]) == int(catalogo.date_added.notna().sum())


@pytest.mark.parametrize("ruta", ["/cantidad_filmaciones_mes/13", "/cantidad_filmaciones_dia/enero"])
def test_calendario_invalido(cliente, ruta):
    # Valida respuesta HTTP 422 ante meses o días inválidos.
    assert cliente.get(ruta).status_code == 422


@pytest.mark.parametrize("ruta", ["score_titulo", "votos_titulo", "get_actor", "get_director", "recomendacion"])
def test_inexistentes(cliente, ruta):
    # Valida respuesta HTTP 404 cuando el recurso solicitado no existe en el catálogo.
    assert cliente.get(f"/{ruta}/zzzz_sin_coincidencias_999").status_code == 404


def test_titulos_duplicados_y_tildes(cliente):
    # Verifica que títulos repetidos entre plataformas o consultados sin tilde devuelvan todas las coincidencias.
    catalogo = app.state.catalogo
    nombre_duplicado = catalogo[catalogo.titulo_normalizado.duplicated(keep=False)].iloc[0].titulo_normalizado
    respuesta = cliente.get(f"/score_titulo/ {nombre_duplicado.upper()} ")
    assert respuesta.status_code == 200
    assert len(respuesta.json()["resultados"]) == int((catalogo.titulo_normalizado == nombre_duplicado).sum())
    titulo_con_tilde = next(titulo for titulo in catalogo.title if normalizar(titulo) != titulo.strip().lower() and "/" not in titulo)
    assert cliente.get(f"/score_titulo/{normalizar(titulo_con_tilde)}").status_code == 200


def test_umbral_sin_filtrar_valores(cliente):
    # Comprueba que votos_titulo oculte métricas debajo del umbral de 100 y las muestre al superarlo.
    catalogo = app.state.catalogo
    debajo = catalogo[catalogo.vote_count < app.state.umbral_votos].iloc[0]
    respuesta = cliente.get(f"/votos_titulo/{debajo.title}").json()
    filmacion = next(titulo for titulo in respuesta["resultados"] if titulo["id"] == debajo.id)
    assert "cantidad_valoraciones" not in filmacion
    assert "promedio" not in filmacion
    encima = catalogo[catalogo.vote_count >= app.state.umbral_votos].iloc[0]
    respuesta_encima = cliente.get(f"/votos_titulo/{encima.title}").json()
    elegida = next(titulo for titulo in respuesta_encima["resultados"] if titulo["id"] == encima.id)
    assert elegida["cantidad_valoraciones"] == int(encima.vote_count)
    assert elegida["promedio"] == round(float(encima.score), 4)


def test_personas_exactas_y_director_multiple(cliente):
    # Verifica coincidencia exacta por persona (sin falsos positivos por subcadenas) y directores múltiples.
    catalogo = app.state.catalogo
    for campo, endpoint in [("cast", "get_actor"), ("director", "get_director")]:
        filmacion_multiple = next(filmacion for filmacion in catalogo.to_dict("records") if filmacion[campo] is not None and len(filmacion[campo]) > 1)
        nombre = filmacion_multiple[campo][1]
        posiciones = [posicion for posicion, nombres in enumerate(catalogo[campo]) if nombres is not None and normalizar(nombre) in {normalizar(persona) for persona in nombres}]
        esperadas = catalogo.iloc[posiciones]
        respuesta = cliente.get(f"/{endpoint}/{nombre}")
        assert respuesta.status_code == 200
        assert respuesta.json()["score_promedio"] == round(float(esperadas.score.mean()), 4)
        if campo == "cast":
            assert respuesta.json()["cantidad_titulos"] == len(esperadas)
        else:
            assert {titulo["id"] for titulo in respuesta.json()["titulos"]} == set(esperadas.id)
        assert cliente.get(f"/{endpoint}/{nombre[:2]}").status_code == 404


def test_recomendaciones_unicas_ordenadas_y_duplicadas(cliente):
    # Comprueba que /recomendacion devuelva exactamente 5 títulos distintos, sin incluir la consulta y ordenados por similitud.
    catalogo = app.state.catalogo
    duplicado = catalogo[catalogo.titulo_normalizado.duplicated(keep=False)].iloc[0]
    respuesta = cliente.get(f"/recomendacion/{duplicado.title}")
    assert respuesta.status_code == 200
    assert len(respuesta.json()["resultados"]) == int((catalogo.titulo_normalizado == duplicado.titulo_normalizado).sum())
    for coincidencia in respuesta.json()["resultados"]:
        titulos = [normalizar(titulo) for titulo in coincidencia["recomendaciones"]]
        assert len(titulos) == len(set(titulos)) == 5
        assert duplicado.titulo_normalizado not in titulos
        assert coincidencia["similitudes"] == sorted(coincidencia["similitudes"], reverse=True)


def test_faltantes_sin_nan(cliente):
    # Asegura que un score nulo no genere errores de serialización JSON (NaN -> None).
    catalogo = app.state.catalogo
    posicion = int(catalogo.index[catalogo.titulo_normalizado == "toy story"][0])
    score_original = catalogo.at[posicion, "score"]
    votos_originales = catalogo.at[posicion, "vote_count"]
    try:
        catalogo.at[posicion, "score"] = np.nan
        catalogo.at[posicion, "vote_count"] = 0
        respuesta = cliente.get("/score_titulo/Toy Story")
        assert respuesta.status_code == 200
        assert respuesta.json()["resultados"][0]["score"] is None
        assert "promedio" not in cliente.get("/votos_titulo/Toy Story").json()["resultados"][0]
    finally:
        catalogo.at[posicion, "score"] = score_original
        catalogo.at[posicion, "vote_count"] = votos_originales


def test_etl_correcciones_y_valoraciones():
    # Contrasta los Parquet generados contra los CSV crudos (duraciones corregidas y último voto por timestamp).
    catalogo = pd.read_parquet("datos/procesados/catalogo.parquet")
    assert not catalogo.rating.astype("string").str.fullmatch(r"\d+\s+(min|Seasons?)", na=False).any()
    for plataforma, prefijo in [("hulu", "h"), ("netflix", "n")]:
        originales_catalogo = pd.read_csv(f"datos/originales/{plataforma}_titles.csv")
        corregidas = originales_catalogo[originales_catalogo.rating.astype("string").str.fullmatch(r"\d+\s+(min|Seasons?)", na=False)]
        for filmacion in corregidas.to_dict("records"):
            procesada = catalogo[catalogo.id == prefijo + filmacion["show_id"]].iloc[0]
            assert procesada.duration == filmacion["rating"]
            assert pd.isna(procesada.rating)
    originales = pd.concat([pd.read_csv(f"datos/originales/rating{numero}.csv") for numero in [1, 2]], ignore_index=True)
    depuradas = pd.read_parquet("datos/intermedios/valoraciones_depuradas.parquet")
    repetidas = originales[originales.duplicated(["userId", "movieId"], keep=False)]
    pares_muestra = repetidas[["userId", "movieId"]].drop_duplicates().sample(20, random_state=42)
    for par in pares_muestra.to_dict("records"):
        votos_par = originales[(originales.userId == par["userId"]) & (originales.movieId == par["movieId"])]
        esperada = votos_par[votos_par.timestamp == votos_par.timestamp.max()].iloc[-1]
        obtenida = depuradas[(depuradas.userId == par["userId"]) & (depuradas.movieId == par["movieId"])].iloc[0]
        assert obtenida.rating == esperada.rating
        assert obtenida.timestamp == esperada.timestamp
