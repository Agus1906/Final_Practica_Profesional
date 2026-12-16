import json
from contextlib import asynccontextmanager
from pathlib import Path

import pandas as pd
from fastapi import FastAPI, HTTPException, Request
from fastapi.staticfiles import StaticFiles

from src.comun import normalizar
from src.recomendador import cargar_representacion, recomendar_posicion
from src.interfaz import CARPETA_WEB, router
from src.tmdb import crear_servicio_tmdb

# Ruta base de los archivos procesados que consume la API al iniciar.
CARPETA_PROCESADOS = Path(__file__).resolve().parent / "datos/procesados"
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
DIAS = ["lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo"]
ADVERTENCIA_SCORE = "Promedio descriptivo, no evidencia de calidad ni preferencia personalizada. Ver análisis de variabilidad en el EDA."


@asynccontextmanager
async def ciclo_vida(app: FastAPI):
    # Cargamos los datos al iniciar para no leer los archivos en cada consulta.
    catalogo = pd.read_parquet(CARPETA_PROCESADOS / "catalogo.parquet")
    app.state.catalogo = catalogo
    # Precalculamos variantes e índices en memoria para responder rápido en Render sin gastar RAM extra.
    app.state.titulos_compactos = catalogo.titulo_normalizado.str.replace(r"\s+", "", regex=True)
    app.state.posiciones_por_id = {identificador: posicion for posicion, identificador in enumerate(catalogo.id)}
    app.state.tmdb = crear_servicio_tmdb()
    app.state.umbral_votos = json.loads((CARPETA_PROCESADOS / "configuracion.json").read_text(encoding="utf-8"))["umbral_votos"]
    app.state.matriz_tfidf = cargar_representacion(catalogo, CARPETA_PROCESADOS)
    app.state.indices_personas = {}
    # Armamos un índice por persona para acelerar las búsquedas de actores y directores.
    for campo in ["cast", "director"]:
        indice_personas = {}
        for posicion, nombres in enumerate(catalogo[campo]):
            if nombres is not None:
                for nombre in {normalizar(nombre) for nombre in nombres}:
                    indice_personas.setdefault(nombre, []).append(posicion)
        app.state.indices_personas[campo] = indice_personas
    try:
        yield
    finally:
        # Cerramos el cliente HTTP asíncrono de TMDB al apagar el servidor.
        await app.state.tmdb["cliente"].aclose()


app = FastAPI(title="Catálogos de streaming y recomendaciones", version="1.0.0", lifespan=ciclo_vida)
app.include_router(router)
# Montamos los archivos estáticos de la interfaz web en /static.
app.mount("/static", StaticFiles(directory=CARPETA_WEB), name="static")


def buscar_titulos(request: Request, titulo: str):
    # Busca todas las coincidencias por título normalizado y devuelve 404 si no existe.
    catalogo = request.app.state.catalogo
    coincidencias = catalogo[catalogo["titulo_normalizado"] == normalizar(titulo)]
    if coincidencias.empty:
        raise HTTPException(status_code=404, detail=f"No se encontró el título: {titulo}")
    return coincidencias


def score_serializable(promedio):
    # Convierte NaN de pandas en None para que pueda serializarse correctamente a JSON.
    return None if pd.isna(promedio) else round(float(promedio), 4)


def identificar_titulo(filmacion):
    # Estructura común para identificar un título (útil cuando se repite entre plataformas).
    return {"id": filmacion["id"], "titulo": filmacion["title"], "anio": int(filmacion["release_year"]), "plataforma": filmacion["plataforma"]}


def buscar_persona(request: Request, campo: str, nombre: str):
    # Usa el índice invertido precalculado para evitar búsquedas por subcadenas sobre listas.
    posiciones = request.app.state.indices_personas[campo].get(normalizar(nombre))
    if posiciones is None:
        raise HTTPException(status_code=404, detail=f"No se encontró {nombre} en el campo {campo}")
    return request.app.state.catalogo.iloc[posiciones]


@app.get("/")
def raiz():
    # Endpoint de salud y acceso rápido a la documentación Swagger (/docs).
    return {"mensaje": "API de streaming en funcionamiento", "documentacion": "/docs"}


@app.get("/cantidad_filmaciones_mes/{mes}")
def cantidad_filmaciones_mes(mes: str, request: Request):
    # Cuenta incorporaciones por mes en español sobre los títulos que tienen date_added.
    mes_normalizado = normalizar(mes)
    if mes_normalizado not in MESES:
        raise HTTPException(status_code=422, detail="Mes inválido: use un mes en español")
    catalogo = request.app.state.catalogo
    cantidad = int((catalogo["mes_incorporacion"] == MESES.index(mes_normalizado) + 1).sum())
    return {"mensaje": f"{cantidad} cantidad de títulos fueron incorporados al catálogo en el mes de {mes_normalizado}", "mes": mes_normalizado, "cantidad": cantidad, "excluidos_sin_fecha": int(catalogo["date_added"].isna().sum())}


@app.get("/cantidad_filmaciones_dia/{dia}")
def cantidad_filmaciones_dia(dia: str, request: Request):
    # Cuenta incorporaciones por día de la semana en español (lunes=0 a domingo=6).
    dia_normalizado = normalizar(dia)
    if dia_normalizado not in DIAS:
        raise HTTPException(status_code=422, detail="Día inválido: use un día de la semana en español")
    catalogo = request.app.state.catalogo
    cantidad = int((catalogo["dia_semana_incorporacion"] == DIAS.index(dia_normalizado)).sum())
    return {"mensaje": f"{cantidad} cantidad de títulos fueron incorporados al catálogo en los días {dia_normalizado}", "dia": dia_normalizado, "cantidad": cantidad, "excluidos_sin_fecha": int(catalogo["date_added"].isna().sum())}


@app.get("/score_titulo/{titulo:path}")
def score_titulo(titulo: str, request: Request):
    # Devuelve plataforma, año de estreno y score promedio para todas las coincidencias del título.
    resultados = []
    for filmacion in buscar_titulos(request, titulo).to_dict("records"):
        promedio = score_serializable(filmacion["score"])
        mensaje = f"El título {filmacion['title']} (plataforma {filmacion['plataforma']}) fue estrenado en el año {filmacion['release_year']} con un score promedio de {promedio}" if promedio is not None else f"El título {filmacion['title']} (plataforma {filmacion['plataforma']}) no tiene valoraciones"
        resultados.append({**identificar_titulo(filmacion), "score": promedio, "mensaje": mensaje})
    return {"mensaje": " | ".join(filmacion["mensaje"] for filmacion in resultados), "resultados": resultados, "interpretacion": ADVERTENCIA_SCORE}


@app.get("/votos_titulo/{titulo:path}")
def votos_titulo(titulo: str, request: Request):
    # Informa votos y promedio solo si el título alcanza el umbral mínimo definido en el EDA (100 votos).
    resultados = []
    umbral = request.app.state.umbral_votos
    for filmacion in buscar_titulos(request, titulo).to_dict("records"):
        identidad = identificar_titulo(filmacion)
        if filmacion["vote_count"] < umbral:
            resultados.append({**identidad, "mensaje": f"El título {filmacion['title']} no cumple el mínimo de {umbral} valoraciones"})
        else:
            cantidad = int(filmacion["vote_count"])
            promedio = score_serializable(filmacion["score"])
            resultados.append({**identidad, "cantidad_valoraciones": cantidad, "promedio": promedio, "mensaje": f"El título {filmacion['title']} fue estrenado en el año {filmacion['release_year']}. El mismo cuenta con un total de {cantidad} valoraciones, con un promedio de {promedio}"})
    return {"mensaje": " | ".join(filmacion["mensaje"] for filmacion in resultados), "resultados": resultados, "umbral": umbral, "interpretacion": ADVERTENCIA_SCORE}


@app.get("/get_actor/{nombre_actor}")
def get_actor(nombre_actor: str, request: Request):
    # Consulta participaciones registradas únicamente en cast (Hulu prácticamente no registra elenco).
    filmaciones = buscar_persona(request, "cast", nombre_actor)
    # Promediamos por título: uno con más votos no tiene más peso que los demás.
    promedio = score_serializable(filmaciones["score"].mean())
    return {"mensaje": f"El actor {nombre_actor.strip()} ha participado en {len(filmaciones)} títulos, con un score promedio de {promedio} por título", "actor": nombre_actor.strip(), "cantidad_titulos": len(filmaciones), "score_promedio": promedio, "titulos_con_valoraciones": int(filmaciones["score"].notna().sum()), "cobertura": "Solo participaciones registradas en cast. Hulu casi no registra elenco; los faltantes no implican ausencia de participación."}


@app.get("/get_director/{nombre_director}")
def get_director(nombre_director: str, request: Request):
    # Devuelve el promedio general del director y el detalle completo de cada título dirigido.
    filmaciones = buscar_persona(request, "director", nombre_director)
    promedio = score_serializable(filmaciones["score"].mean())
    titulos = []
    for filmacion in filmaciones.to_dict("records"):
        titulos.append({**identificar_titulo(filmacion), "tipo": filmacion["type"], "duracion": None if pd.isna(filmacion["duration_value"]) else int(filmacion["duration_value"]), "unidad_duracion": None if pd.isna(filmacion["duration_unit"]) else filmacion["duration_unit"], "score": score_serializable(filmacion["score"])})
    return {"mensaje": f"El director {nombre_director.strip()} ha dirigido {len(filmaciones)} títulos, con un score promedio de {promedio}", "director": nombre_director.strip(), "score_promedio": promedio, "titulos_con_valoraciones": int(filmaciones["score"].notna().sum()), "titulos": titulos}


@app.get("/recomendacion/{titulo:path}")
def recomendacion(titulo: str, request: Request):
    # Calcula bajo demanda las 5 recomendaciones más similares por contenido (TF-IDF + coseno).
    coincidencias = buscar_titulos(request, titulo)
    catalogo = request.app.state.catalogo
    resultados = []
    for posicion, filmacion in coincidencias.iterrows():
        sugerencias = recomendar_posicion(catalogo, request.app.state.matriz_tfidf, posicion)
        resultados.append({**identificar_titulo(filmacion), "recomendaciones": [catalogo.iloc[indice]["title"] for indice, _ in sugerencias], "similitudes": [round(similitud, 6) for _, similitud in sugerencias]})
    return {"mensaje": f"Cinco títulos similares para cada coincidencia de {titulo.strip()}", "resultados": resultados}
