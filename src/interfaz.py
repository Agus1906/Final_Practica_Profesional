from pathlib import Path

import pandas as pd
from fastapi import APIRouter, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse

from src.comun import normalizar
from src.recomendador import recomendar_posicion
from src.tmdb import obtener_ficha_tmdb

# Router opcional para la interfaz visual web; no modifica los endpoints principales de la consigna.
router = APIRouter()
CARPETA_WEB = Path(__file__).resolve().parents[1] / "web"
DESTACADAS = ["ds1378", "ns8415", "ns5941", "ns3686", "hs1739", "ds330", "hs995"]


def serializar_filmacion(filmacion):
    # Convierte una fila del catálogo (con listas Parquet y posibles NaN) a un diccionario listo para JSON.
    return {
        "id": filmacion["id"], "titulo": filmacion["title"], "anio": int(filmacion["release_year"]),
        "plataforma": filmacion["plataforma"], "tipo": filmacion["type"],
        "descripcion": None if pd.isna(filmacion["description"]) else filmacion["description"],
        "generos": list(filmacion["listed_in"]) if filmacion["listed_in"] is not None else [],
        "duracion": None if pd.isna(filmacion["duration_value"]) else int(filmacion["duration_value"]),
        "unidad_duracion": None if pd.isna(filmacion["duration_unit"]) else filmacion["duration_unit"],
        "score": None if pd.isna(filmacion["score"]) else round(float(filmacion["score"]), 4),
        "cantidad_valoraciones": int(filmacion["vote_count"]),
    }


def filmacion_por_id(request, identificador):
    # Recupera la posición en O(1) usando el diccionario de IDs cargado en el arranque.
    posicion = request.app.state.posiciones_por_id.get(identificador)
    if posicion is None:
        raise HTTPException(status_code=404, detail="No se encontró la entrada del catálogo")
    return posicion, request.app.state.catalogo.iloc[posicion]


@router.get("/explorar", include_in_schema=False)
def explorar():
    # Sirve la página HTML principal del explorador visual.
    return FileResponse(CARPETA_WEB / "index.html")


@router.get("/api/catalogo", tags=["Interfaz visual"])
def listar_catalogo(request: Request, response: Response, buscar: str = Query("", max_length=120), plataforma: str = "", tipo: str = "", pagina: int = Query(1, ge=1)):
    # Filtra el catálogo por búsqueda tolerante a espacios/tildes, plataforma y tipo con paginación de a 12 tarjetas.
    catalogo = request.app.state.catalogo
    if plataforma and plataforma not in {"netflix", "amazon_prime", "hulu", "disney_plus"}:
        raise HTTPException(status_code=422, detail="Plataforma inválida")
    if tipo and tipo not in {"Movie", "TV Show"}:
        raise HTTPException(status_code=422, detail="Tipo inválido")
    seleccion = catalogo
    consulta = normalizar(buscar)
    consulta_compacta = "".join(consulta.split())
    if consulta:
        seleccion = seleccion[request.app.state.titulos_compactos.str.contains(consulta_compacta, regex=False, na=False)]
    if plataforma:
        seleccion = seleccion[seleccion.plataforma == plataforma]
    if tipo:
        seleccion = seleccion[seleccion.type == tipo]
    posiciones = list(seleccion.index)
    if consulta:
        exactas = set(seleccion.index[request.app.state.titulos_compactos.loc[seleccion.index] == consulta_compacta])
        # Si el texto coincide con un título completo, lo mostramos primero.
        posiciones = [posicion for posicion in posiciones if posicion in exactas] + [posicion for posicion in posiciones if posicion not in exactas]
    if not consulta:
        destacadas = [request.app.state.posiciones_por_id[identificador] for identificador in DESTACADAS if identificador in request.app.state.posiciones_por_id and request.app.state.posiciones_por_id[identificador] in seleccion.index]
        posiciones = destacadas + [posicion for posicion in posiciones if posicion not in destacadas]
    inicio = (pagina - 1) * 12
    # Mandamos 12 títulos por página para no cargar todo el catálogo de golpe.
    response.headers["Cache-Control"] = "public, max-age=30"
    return {"titulos": [serializar_filmacion(catalogo.iloc[posicion]) for posicion in posiciones[inicio:inicio + 12]], "total": len(posiciones), "pagina": pagina, "paginas": (len(posiciones) + 11) // 12, "tmdb_configurado": request.app.state.tmdb["configurado"]}


@router.get("/api/filmaciones/{identificador}", tags=["Interfaz visual"])
def detalle_filmacion(identificador: str, request: Request):
    # Devuelve la ficha completa de un título según nuestro catálogo procesado.
    _, filmacion = filmacion_por_id(request, identificador)
    return serializar_filmacion(filmacion)


@router.get("/api/filmaciones/{identificador}/recomendaciones", tags=["Interfaz visual"])
def recomendaciones_filmacion(identificador: str, request: Request, response: Response):
    # Usa exactamente el mismo motor TF-IDF del proyecto para sugerir 5 títulos en la interfaz web.
    posicion, _ = filmacion_por_id(request, identificador)
    catalogo = request.app.state.catalogo
    sugerencias = recomendar_posicion(catalogo, request.app.state.matriz_tfidf, posicion)
    response.headers["Cache-Control"] = "public, max-age=86400"
    return {"titulos": [{**serializar_filmacion(catalogo.iloc[indice]), "similitud": round(similitud, 6)} for indice, similitud in sugerencias]}


@router.get("/api/filmaciones/{identificador}/tmdb", tags=["Interfaz visual"])
async def enriquecer_filmacion(identificador: str, request: Request, response: Response):
    # Obtiene pósters y sinopsis opcionales desde TMDB (solo visual; no interviene en las recomendaciones).
    _, filmacion = filmacion_por_id(request, identificador)
    ficha = await obtener_ficha_tmdb(filmacion, request.app.state.tmdb)
    response.headers["Cache-Control"] = "public, max-age=3600" if ficha["estado"] == "disponible" else "no-store"
    return ficha
