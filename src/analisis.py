import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix
from sklearn.preprocessing import normalize

from src.recomendador import entrenar_representacion, evaluar_recomendador

RAIZ = Path(__file__).resolve().parents[1]


def analizar_variabilidad(valoraciones, repeticiones=40, semilla=42):
    # Compara la dispersión real de promedios por título contra permutaciones aleatorias y evalúa sesgo por usuario.
    generador = np.random.default_rng(semilla)
    codigos_titulos, nombres_titulos = pd.factorize(valoraciones["movieId"], sort=True)
    puntuaciones = valoraciones["rating"].to_numpy(dtype=np.float64)
    cantidades = np.bincount(codigos_titulos)
    promedios = np.bincount(codigos_titulos, weights=puntuaciones) / cantidades
    varianza_global = puntuaciones.var(ddof=1)
    medias_usuario = valoraciones.groupby("userId")["rating"].transform("mean").to_numpy()
    residuos = puntuaciones - medias_usuario
    # Restamos la media de cada usuario para tener en cuenta que algunos puntúan más alto que otros.
    medias_residuales = np.bincount(codigos_titulos, weights=residuos) / cantidades
    dispersiones_azar = []
    for _ in range(repeticiones):
        # Mezclamos los puntajes para comparar con el azar, sin cambiar cuántos votos tiene cada título.
        promedios_permutados = np.bincount(codigos_titulos, weights=generador.permutation(puntuaciones)) / cantidades
        dispersiones_azar.append(float(promedios_permutados.std(ddof=1)))
    resumen_usuarios = valoraciones.groupby("userId")["rating"].agg(["mean", "size"])
    usuarios_frecuentes = resumen_usuarios[resumen_usuarios["size"] >= 20]
    return {
        "media_global": float(puntuaciones.mean()),
        "desviacion_individual": float(np.sqrt(varianza_global)),
        "desviacion_medias_titulo": float(promedios.std(ddof=1)),
        "desviacion_esperada_azar": float(np.sqrt(np.mean(varianza_global / cantidades))),
        "dispersiones_permutadas": dispersiones_azar,
        "intervalo_95_dispersion_azar": np.quantile(dispersiones_azar, [.025, .975]).tolist(),
        "desviacion_medias_ajustadas_usuario": float(medias_residuales.std(ddof=1)),
        "usuarios_con_20_valoraciones": len(usuarios_frecuentes),
        "desviacion_medias_usuario_20": float(usuarios_frecuentes["mean"].std()),
        "desviacion_esperada_usuario_20": float(np.sqrt(np.mean(varianza_global / usuarios_frecuentes["size"]))),
        "media_usuario_p10": float(usuarios_frecuentes["mean"].quantile(.1)),
        "media_usuario_p90": float(usuarios_frecuentes["mean"].quantile(.9)),
        "repeticiones": repeticiones,
        "semilla": semilla,
        "titulos_evaluados": len(nombres_titulos),
    }


def explorar_colaborativo(catalogo, valoraciones):
    # Construye una matriz dispersa título x usuario centrada por media de usuario para probar un enfoque colaborativo.
    codigos_usuarios, _ = pd.factorize(valoraciones["userId"], sort=True)
    posiciones_titulos = pd.Index(catalogo["id"]).get_indexer(valoraciones["movieId"])
    preferencias = valoraciones["rating"] - valoraciones.groupby("userId")["rating"].transform("mean")
    # Usamos una matriz dispersa porque cada usuario valoró solo una parte del catálogo.
    matriz_colaborativa = csr_matrix((preferencias.to_numpy(dtype=np.float32), (posiciones_titulos, codigos_usuarios)), shape=(len(catalogo), int(codigos_usuarios.max()) + 1))
    matriz_colaborativa.eliminate_zeros()
    # Normalizamos cada fila con norma L2 para que el producto punto equivalga a similitud del coseno.
    return normalize(matriz_colaborativa, axis=1)


def evaluar_enfoques(catalogo, valoraciones, muestra=200, semilla=42):
    # Evalúa contenido (solo descripción, descripción + géneros) vs. colaborativo y azar con una muestra configurable (200 por defecto).
    posiciones = np.random.default_rng(semilla).choice(len(catalogo), size=min(muestra, len(catalogo)), replace=False)
    evaluaciones = []
    memoria = {}
    for enfoque, incluir_generos in [("descripcion", False), ("descripcion_generos", True)]:
        _, matriz = entrenar_representacion(catalogo, incluir_generos)
        memoria[enfoque] = {"forma": list(matriz.shape), "no_ceros": int(matriz.nnz), "bytes": int(matriz.data.nbytes + matriz.indices.nbytes + matriz.indptr.nbytes)}
        evaluacion = pd.DataFrame(evaluar_recomendador(catalogo, matriz, posiciones, semilla))
        evaluacion["enfoque"] = enfoque
        evaluaciones.append(evaluacion)
    matriz_colaborativa = explorar_colaborativo(catalogo, valoraciones)
    evaluacion_colaborativa = pd.DataFrame(evaluar_recomendador(catalogo, matriz_colaborativa, posiciones, semilla))
    evaluacion_colaborativa["enfoque"] = "colaborativo_centrado_usuario"
    evaluaciones.append(evaluacion_colaborativa)
    evaluaciones = pd.concat(evaluaciones, ignore_index=True)
    resumen = {}
    for enfoque, evaluacion in evaluaciones.groupby("enfoque"):
        generador = np.random.default_rng(semilla)
        diferencias = (evaluacion["contenido"] - evaluacion["azar"]).to_numpy()
        # Con bootstrap repetimos el muestreo de títulos para estimar cuánto varía la diferencia frente al azar.
        remuestreos = generador.choice(diferencias, (2000, len(diferencias)), replace=True).mean(axis=1)
        resumen[enfoque] = {"coincidencia_genero": float(evaluacion["contenido"].mean()), "azar": float(evaluacion["azar"].mean()), "diferencia": float(diferencias.mean()), "ic95_diferencia_bootstrap_titulos": np.quantile(remuestreos, [.025, .975]).tolist()}
    carpeta = RAIZ / "datos/procesados"
    evaluaciones.to_csv(carpeta / "evaluacion_recomendador.csv", index=False)
    (carpeta / "evaluacion_recomendador.json").write_text(json.dumps({"muestra": len(posiciones), "semilla": semilla, "resultados": resumen, "memoria": memoria}, indent=2), encoding="utf-8")
    return evaluaciones, resumen, memoria
