import argparse
import hashlib
import json
from pathlib import Path

import pandas as pd

from src.comun import normalizar

RAIZ = Path(__file__).resolve().parents[1]
PLATAFORMAS = {"netflix": "n", "amazon_prime": "a", "hulu": "h", "disney_plus": "d"}
CAMPOS_MULTIPLES = ["director", "cast", "country", "listed_in"]


def separar_valores(texto):
    # Convierte columnas multivaluadas separadas por coma en listas únicas preservando el orden.
    # Si el dato falta, devolvemos None; los valores presentes se separan en elementos completos.
    if pd.isna(texto):
        return None
    return list(dict.fromkeys(valor.strip() for valor in texto.split(",") if valor.strip()))


def transformar_catalogos(carpeta_originales: Path):
    # Unifica los 4 CSV de streaming, corrige inconsistencias y genera el esquema limpio del catálogo.
    catalogos = []
    auditoria = {"fuentes": {}, "filas_plataforma": {}, "duraciones_reubicadas": {}}
    for plataforma, prefijo in PLATAFORMAS.items():
        ruta_catalogo = carpeta_originales / f"{plataforma}_titles.csv"
        catalogo = pd.read_csv(ruta_catalogo)
        # Registramos el SHA-256 de cada CSV original para asegurar trazabilidad de la ETL.
        auditoria["fuentes"][ruta_catalogo.name] = hashlib.sha256(ruta_catalogo.read_bytes()).hexdigest()
        auditoria["filas_plataforma"][plataforma] = len(catalogo)
        catalogo["id"] = prefijo + catalogo.pop("show_id").astype(str)
        # Cada plataforma lleva un prefijo porque sus IDs pueden repetirse.
        catalogo["plataforma"] = plataforma
        duracion_en_rating = catalogo["rating"].astype("string").str.fullmatch(r"\d+\s+(?:min|Seasons?)", na=False)
        # En los CSV hay duraciones cargadas por error en rating.
        conflictos = duracion_en_rating & catalogo["duration"].notna()
        if conflictos.any():
            raise ValueError(f"Duraciones en conflicto en {plataforma}: {catalogo.loc[conflictos, 'id'].tolist()}")
        auditoria["duraciones_reubicadas"][plataforma] = int(duracion_en_rating.sum())
        catalogo.loc[duracion_en_rating, "duration"] = catalogo.loc[duracion_en_rating, "rating"]
        catalogo.loc[duracion_en_rating, "rating"] = pd.NA
        # Parseamos date_added en inglés sin imputar valores faltantes (ej. Amazon Prime).
        fechas = pd.to_datetime(catalogo["date_added"].astype("string").str.strip(), format="%B %d, %Y", errors="coerce")
        if (catalogo["date_added"].notna() & fechas.isna()).any():
            raise ValueError(f"Fechas no interpretables en {plataforma}")
        catalogo["date_added"] = fechas
        catalogo["mes_incorporacion"] = fechas.dt.month.astype("Int64")
        catalogo["dia_semana_incorporacion"] = fechas.dt.day_of_week.astype("Int64")
        catalogo["release_year"] = pd.to_numeric(catalogo["release_year"], errors="raise").astype("Int64")
        # Desdoblamos duration en valor numérico y unidad estandarizada (minutos o temporadas).
        duracion = catalogo["duration"].astype("string").str.extract(r"^(\d+)\s+(min|Seasons?)$")
        if (catalogo["duration"].notna() & duracion[0].isna()).any():
            raise ValueError(f"Duración no interpretable en {plataforma}")
        catalogo["duration_value"] = pd.to_numeric(duracion[0]).astype("Int64")
        catalogo["duration_unit"] = duracion[1].map({"min": "minutos", "Season": "temporadas", "Seasons": "temporadas"})
        # Guardamos campos anidados como listas nativas (Parquet las conserva sin convertir a texto).
        for campo in CAMPOS_MULTIPLES:
            catalogo[campo] = catalogo[campo].map(separar_valores)
        catalogos.append(catalogo)
    catalogo_unificado = pd.concat(catalogos, ignore_index=True)
    if len(catalogo_unificado) != 22998 or not catalogo_unificado["id"].is_unique:
        raise ValueError("El catálogo no concilia con los 22.998 identificadores únicos esperados")
    return catalogo_unificado, auditoria


def depurar_valoraciones(carpeta_originales: Path, ids_catalogo: set, auditoria: dict):
    # Une rating1.csv y rating2.csv, valida integridad y elimina votos repetidos del mismo usuario y título.
    archivos_valoraciones = []
    for numero in [1, 2]:
        ruta_valoraciones = carpeta_originales / f"rating{numero}.csv"
        auditoria["fuentes"][ruta_valoraciones.name] = hashlib.sha256(ruta_valoraciones.read_bytes()).hexdigest()
        valoraciones_archivo = pd.read_csv(ruta_valoraciones, dtype={"userId": "int32", "rating": "float32", "timestamp": "int64", "movieId": "string"})
        archivos_valoraciones.append(valoraciones_archivo)
    valoraciones = pd.concat(archivos_valoraciones, ignore_index=True)
    auditoria["valoraciones_originales"] = len(valoraciones)
    if len(valoraciones) != 2024289:
        raise ValueError("No se encontraron las 2.024.289 valoraciones esperadas")
    # Validamos que no haya movieId huérfanos ni puntajes fuera de escala.
    huerfanas = set(valoraciones["movieId"]) - ids_catalogo
    if huerfanas:
        raise ValueError(f"Valoraciones sin título: {sorted(huerfanas)[:10]}")
    if not valoraciones["rating"].isin([0.5, 1, 1.5, 2, 2.5, 3, 3.5, 4, 4.5, 5]).all():
        raise ValueError("Hay valoraciones fuera de escala")
    if valoraciones.isna().any().any():
        raise ValueError("Hay valoraciones con campos faltantes")
    auditoria["duplicados_exactos"] = int(valoraciones.duplicated().sum())
    auditoria["pares_usuario_titulo_repetidos"] = int(valoraciones.duplicated(["userId", "movieId"], keep=False).sum())
    auditoria["pares_distintos_repetidos"] = int(valoraciones.loc[valoraciones.duplicated(["userId", "movieId"], keep=False), ["userId", "movieId"]].drop_duplicates().shape[0])
    auditoria["empates_timestamp_conflictivos"] = int((valoraciones.groupby(["userId", "movieId", "timestamp"])["rating"].nunique() > 1).sum())
    valoraciones = valoraciones.sort_values("timestamp", kind="stable").drop_duplicates(["userId", "movieId"], keep="last")
    # Si un usuario votó varias veces el mismo título, queda el último voto.
    # Si las fechas empatan, queda la última fila del archivo.
    auditoria["valoraciones_depuradas"] = len(valoraciones)
    auditoria["valoraciones_eliminadas"] = auditoria["valoraciones_originales"] - len(valoraciones)
    return valoraciones.reset_index(drop=True)


def ejecutar_etl(carpeta_originales=RAIZ / "datos/originales"):
    # Orquesta la ETL completa, agrega cantidad/promedio por título y exporta los Parquet livianos.
    carpeta_procesados = RAIZ / "datos/procesados"
    carpeta_intermedios = RAIZ / "datos/intermedios"
    carpeta_procesados.mkdir(parents=True, exist_ok=True)
    carpeta_intermedios.mkdir(parents=True, exist_ok=True)
    catalogo, auditoria = transformar_catalogos(Path(carpeta_originales))
    valoraciones = depurar_valoraciones(Path(carpeta_originales), set(catalogo["id"]), auditoria)
    # Agregamos antes de cruzar para que la API no cargue 2 millones de filas individuales.
    agregadas = valoraciones.groupby("movieId").agg(vote_count=("rating", "size"), score=("rating", "mean")).rename_axis("id").reset_index()
    catalogo = catalogo.merge(agregadas, on="id", how="left", validate="one_to_one")
    # Usamos left join para no perder los títulos que todavía no tienen votos.
    catalogo["vote_count"] = catalogo["vote_count"].fillna(0).astype("int32")
    catalogo["titulo_normalizado"] = catalogo["title"].map(normalizar)
    auditoria["titulos_sin_valoraciones"] = int(catalogo["score"].isna().sum())
    auditoria["valoraciones_huerfanas"] = 0
    catalogo.to_parquet(carpeta_procesados / "catalogo.parquet", index=False)
    agregadas.to_parquet(carpeta_procesados / "valoraciones_agregadas.parquet", index=False)
    valoraciones.to_parquet(carpeta_intermedios / "valoraciones_depuradas.parquet", index=False)
    # Guardamos los votos aparte: la API solo necesita el promedio y la cantidad.
    (carpeta_procesados / "auditoria_etl.json").write_text(json.dumps(auditoria, indent=2, ensure_ascii=False), encoding="utf-8")
    return catalogo, valoraciones, auditoria


if __name__ == "__main__":
    argumentos = argparse.ArgumentParser()
    argumentos.add_argument("--originales", type=Path, default=RAIZ / "datos/originales")
    print(json.dumps(ejecutar_etl(argumentos.parse_args().originales)[2], indent=2, ensure_ascii=False))
