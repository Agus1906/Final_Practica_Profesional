import asyncio
import os
from collections import OrderedDict
from time import monotonic

import httpx

from src.comun import normalizar


# Cliente asíncrono opcional de TMDB: aporta solo pósters, logos y sinopsis visuales con caché LRU.
# No interviene en el cálculo de scores ni en las recomendaciones del proyecto.


def crear_servicio_tmdb():
    # Inicializa el cliente HTTP reutilizable, el caché en memoria y el límite de concurrencia.
    token = os.environ.get("TMDB_TOKEN", "").strip()
    clave = os.environ.get("TMDB_API_KEY", "").strip()
    return {
        "configurado": bool(token or clave),
        "cliente": httpx.AsyncClient(
            base_url="https://api.themoviedb.org/3/",
            headers={"Authorization": f"Bearer {token}"} if token else {},
            params={"api_key": clave} if clave and not token else {},
            timeout=httpx.Timeout(8, connect=3),
            limits=httpx.Limits(max_connections=6),
        ),
        "cache": OrderedDict(),
        "semaforo": asyncio.Semaphore(4),
        "reintentar_desde": 0,
    }


def imagen_tmdb(ruta_imagen, tamano="w500"):
    # Valida la ruta relativa devuelta por TMDB antes de armar la URL pública de la imagen.
    if not isinstance(ruta_imagen, str) or not ruta_imagen.startswith("/") or ".." in ruta_imagen:
        return None
    return f"https://image.tmdb.org/t/p/{tamano}{ruta_imagen}"


def elegir_coincidencia(filmacion, candidatas):
    # Empareja por título normalizado y año de estreno para no confundir remakes u obras homónimas.
    es_pelicula = filmacion["type"] == "Movie"
    campos_nombre = ["title", "original_title"] if es_pelicula else ["name", "original_name"]
    titulo_buscado = normalizar(filmacion["title"])
    coincidencias = [
        candidata for candidata in candidatas
        if isinstance(candidata, dict) and isinstance(candidata.get("id"), int)
        and any(normalizar(candidata.get(campo) or "") == titulo_buscado for campo in campos_nombre)
    ]
    campo_fecha = "release_date" if es_pelicula else "first_air_date"
    mismo_anio = [candidata for candidata in coincidencias if (candidata.get(campo_fecha) or "")[:4] == str(filmacion["release_year"])]
    if len(mismo_anio) == 1:
        return mismo_anio[0]
    if not es_pelicula and len(coincidencias) == 1:
        # En las series, el año del catálogo puede ser el de la última temporada.
        return coincidencias[0]
    return None


def consultar_cache(servicio, identificador):
    # Devuelve la ficha cacheada si sigue vigente y actualiza su orden LRU.
    almacenada = servicio["cache"].get(identificador)
    if almacenada and almacenada[0] > monotonic():
        servicio["cache"].move_to_end(identificador)
        return almacenada[1]
    servicio["cache"].pop(identificador, None)
    return None


def guardar_cache(servicio, identificador, ficha, segundos):
    # Almacena la ficha con expiración TTL y tope de 512 entradas en memoria.
    servicio["cache"][identificador] = (monotonic() + segundos, ficha)
    servicio["cache"].move_to_end(identificador)
    while len(servicio["cache"]) > 512:
        # Si pasamos las 512 fichas, quitamos la que lleva más tiempo sin consultarse.
        servicio["cache"].popitem(last=False)
    return ficha


async def obtener_ficha_tmdb(filmacion, servicio):
    # Consulta TMDB de forma segura ante fallos o falta de credenciales sin afectar el resto de la API.
    ficha_vacia = {"estado": "sin_configurar", "tmdb_id": None, "poster": None, "fondo": None, "logo": None, "sinopsis": None, "url_tmdb": None}
    if not servicio["configurado"]:
        return ficha_vacia
    identificador = filmacion["id"]
    ficha_cache = consultar_cache(servicio, identificador)
    if ficha_cache is not None:
        return ficha_cache
    async with servicio["semaforo"]:
        # Revisamos de nuevo: otra consulta pudo guardar la ficha mientras esperábamos.
        ficha_cache = consultar_cache(servicio, identificador)
        if ficha_cache is not None:
            return ficha_cache
        if monotonic() < servicio["reintentar_desde"]:
            return {**ficha_vacia, "estado": "no_disponible"}
        categoria = "movie" if filmacion["type"] == "Movie" else "tv"
        cliente = servicio["cliente"]
        ficha = None
        try:
            respuesta_busqueda = await cliente.get(f"search/{categoria}", params={"query": filmacion["title"], "language": "en-US", "include_adult": "false"})
            respuesta_busqueda.raise_for_status()
            candidatas = respuesta_busqueda.json().get("results", [])
            if not isinstance(candidatas, list):
                raise ValueError("Formato inesperado en la búsqueda de TMDB")
            coincidencia = elegir_coincidencia(filmacion, candidatas)
            if coincidencia is None:
                return guardar_cache(servicio, identificador, {**ficha_vacia, "estado": "sin_coincidencia"}, 3600)
            tmdb_id = coincidencia["id"]
            ficha = {"estado": "disponible", "tmdb_id": tmdb_id, "poster": imagen_tmdb(coincidencia.get("poster_path")), "fondo": imagen_tmdb(coincidencia.get("backdrop_path"), "w1280"), "logo": None, "sinopsis": coincidencia.get("overview") or None, "url_tmdb": f"https://www.themoviedb.org/{categoria}/{tmdb_id}"}
            respuesta_detalle = await cliente.get(f"{categoria}/{tmdb_id}", params={"language": "es-AR", "append_to_response": "images", "include_image_language": "es,en,null"})
            respuesta_detalle.raise_for_status()
            detalle = respuesta_detalle.json()
            ficha["sinopsis"] = detalle.get("overview") or ficha["sinopsis"]
            ficha["poster"] = imagen_tmdb(detalle.get("poster_path")) or ficha["poster"]
            ficha["fondo"] = imagen_tmdb(detalle.get("backdrop_path"), "w1280") or ficha["fondo"]
            logos = detalle.get("images", {}).get("logos", [])
            logos = sorted((logo for logo in logos if isinstance(logo, dict)), key=lambda logo: {"es": 0, "en": 1, None: 2}.get(logo.get("iso_639_1"), 3))
            if logos:
                ficha["logo"] = imagen_tmdb(logos[0].get("file_path"), "original")
            return guardar_cache(servicio, identificador, ficha, 86400)
        except httpx.HTTPStatusError as error_http:
            if error_http.response.status_code in [401, 403, 429]:
                # Esperamos un minuto si TMDB rechaza las credenciales o limita las consultas.
                servicio["reintentar_desde"] = monotonic() + 60
        except (httpx.RequestError, ValueError, AttributeError, TypeError):
            pass
        return guardar_cache(servicio, identificador, ficha or {**ficha_vacia, "estado": "no_disponible"}, 60)
