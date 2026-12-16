import numpy as np
import hashlib
import json
from scipy.sparse import load_npz

from src.comun import normalizar


def entrenar_representacion(catalogo, incluir_generos=True):
    # Vectoriza descripciones (y opcionalmente géneros) con TF-IDF en float32 para reducir RAM.
    from sklearn.feature_extraction.text import TfidfVectorizer

    textos = catalogo["description"].fillna("")
    if incluir_generos:
        generos = catalogo["listed_in"].map(lambda valores: " ".join(valores) if valores is not None else "")
        textos = textos + " " + generos
    vectorizador = TfidfVectorizer(stop_words="english", dtype=np.float32)
    # Quitamos palabras comunes del inglés porque la mayoría de las descripciones están en ese idioma.
    matriz_tfidf = vectorizador.fit_transform(textos)
    return vectorizador, matriz_tfidf


def cargar_representacion(catalogo, carpeta_procesados):
    # Carga la matriz guardada si el hash del catálogo coincide con el registrado en el manifiesto; si no, la recalcula.
    ruta_matriz = carpeta_procesados / "tfidf_contenido.npz"
    ruta_manifesto = carpeta_procesados / "tfidf_contenido.json"
    if ruta_matriz.exists() and ruta_manifesto.exists():
        manifesto = json.loads(ruta_manifesto.read_text(encoding="utf-8"))
        hash_catalogo = hashlib.sha256((carpeta_procesados / "catalogo.parquet").read_bytes()).hexdigest()
        if manifesto["sha256_catalogo"] == hash_catalogo:
            # Si cambió el catálogo, hay que volver a generar la matriz.
            matriz = load_npz(ruta_matriz)
            if matriz.shape[0] != len(catalogo):
                raise ValueError("La representación TF-IDF no coincide con el catálogo")
            return matriz
    return entrenar_representacion(catalogo)[1]


def recomendar_posicion(catalogo, matriz_tfidf, posicion, cantidad=5):
    # Calcula similitudes bajo demanda solo para la fila consultada para evitar una matriz de >2 GB en Render.
    # TF-IDF ya normaliza los vectores, así que este producto calcula la similitud coseno.
    similitudes = (matriz_tfidf[posicion] @ matriz_tfidf.T).toarray().ravel()
    orden = np.argsort(-similitudes, kind="stable")
    titulo_consultado = catalogo.iloc[posicion]["titulo_normalizado"]
    titulos_elegidos = {titulo_consultado}
    # Evitamos recomendar el mismo título, aunque figure en otra plataforma.
    recomendaciones = []
    for indice in orden:
        titulo = catalogo.iloc[int(indice)]["titulo_normalizado"]
        if titulo in titulos_elegidos:
            continue
        titulos_elegidos.add(titulo)
        recomendaciones.append((int(indice), float(similitudes[indice])))
        if len(recomendaciones) == cantidad:
            break
    return recomendaciones


def evaluar_recomendador(catalogo, matriz_tfidf, posiciones, semilla=42):
    # Mide en una muestra de títulos qué proporción de recomendaciones comparte al menos un género vs. 5 títulos al azar.
    generador = np.random.default_rng(semilla)
    generos = [set(normalizar(genero) for genero in valores) if valores is not None else set() for valores in catalogo["listed_in"]]
    resultados = []
    nombres = catalogo["titulo_normalizado"].to_numpy()
    for posicion in posiciones:
        recomendadas = recomendar_posicion(catalogo, matriz_tfidf, int(posicion))
        candidatos = np.flatnonzero(nombres != nombres[posicion])
        generador.shuffle(candidatos)
        aleatorias = []
        nombres_aleatorios = set()
        for candidato in candidatos:
            if nombres[candidato] not in nombres_aleatorios:
                aleatorias.append(int(candidato))
                nombres_aleatorios.add(nombres[candidato])
                if len(aleatorias) == 5:
                    break
        resultados.append({
            "id": catalogo.iloc[posicion]["id"],
            "contenido": np.mean([bool(generos[posicion] & generos[indice]) for indice, _ in recomendadas]),
            "azar": np.mean([bool(generos[posicion] & generos[indice]) for indice in aleatorias]),
        })
    return resultados
