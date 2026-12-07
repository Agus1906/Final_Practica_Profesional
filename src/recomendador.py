import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import linear_kernel

from src.comun import normalizar


def entrenar_representacion(catalogo, incluir_generos=True):
    textos = catalogo["description"].fillna("")
    if incluir_generos:
        generos = catalogo["listed_in"].map(lambda valores: " ".join(valores) if valores is not None else "")
        textos = textos + " " + generos
    vectorizador = TfidfVectorizer(stop_words="english", dtype=np.float32)
    matriz_tfidf = vectorizador.fit_transform(textos)
    return vectorizador, matriz_tfidf


def recomendar_posicion(catalogo, matriz_tfidf, posicion, cantidad=5):
    similitudes = linear_kernel(matriz_tfidf[posicion], matriz_tfidf).ravel()
    orden = np.argsort(-similitudes, kind="stable")
    titulo_consultado = catalogo.iloc[posicion]["titulo_normalizado"]
    titulos_elegidos = {titulo_consultado}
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
