from pathlib import Path

import nbformat as nbf

RAIZ = Path(__file__).resolve().parents[1]


def guardar_notebook(nombre, secciones):
    notebook = nbf.v4.new_notebook()
    notebook.cells = [nbf.v4.new_markdown_cell(contenido) if tipo == "md" else nbf.v4.new_code_cell(contenido) for tipo, contenido in secciones]
    notebook.metadata.kernelspec = {"display_name": "Python 3", "language": "python", "name": "python3"}
    nbf.validate(notebook)
    nbf.write(notebook, RAIZ / "notebooks" / nombre)


PREPARACION = '''from pathlib import Path
import sys
RAIZ = Path.cwd() if (Path.cwd() / "src").exists() else Path.cwd().parent
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))
import json
import numpy as np
import pandas as pd
from IPython.display import display, Markdown
pd.set_option("display.max_columns", 12)
pd.set_option("display.max_rows", 24)
'''

ESTILO = '''import matplotlib.pyplot as plt
import seaborn as sns
plt.rcParams.update({"figure.figsize": (10, 5), "font.size": 11, "axes.spines.top": False, "axes.spines.right": False})
sns.set_palette("colorblind")
CARPETA_FIGURAS = RAIZ / "docs/figuras"
CARPETA_FIGURAS.mkdir(parents=True, exist_ok=True)
def guardar_figura(nombre):
    plt.tight_layout()
    plt.savefig(CARPETA_FIGURAS / f"{nombre}.png", dpi=140, bbox_inches="tight")
    plt.show()
'''

guardar_notebook("01_ETL.ipynb", [
    ("md", """# 01. ETL de catálogos y valoraciones
## Objetivo y fuentes
Integrar los seis CSV entregados con la consigna. Una fila representa una **entrada del catálogo de una plataforma**, no una obra audiovisual deduplicada globalmente. Los originales se conservan localmente en `datos/originales/` y no se publican.

Ejecutar con el entorno de `requirements-dev.txt`. El módulo `src/etl.py` contiene las transformaciones reutilizables; este notebook las ejecuta y verifica.

## Decisiones
1. **Identificadores:** prefijo `n/a/h/d` + `show_id`; `ns1`, `as1`, `hs1` y `ds1` son entradas diferentes.
2. **Multivalores:** listas de valores individuales, sin expandir filas. Un nulo sigue siendo nulo; no representa una lista de personas conocidas.
3. **Fechas:** se interpreta el nombre inglés del mes, se guarda fecha ISO y se derivan mes (1-12) y día de semana (lunes=0). No se imputa. `release_year` no se deriva de `date_added`.
4. **Duración y clasificación:** cualquier duración reconocible que aparezca en `rating` se mueve a `duration`; clasificación queda nula. Se aplica también a Netflix, donde existe el mismo defecto. La cadena de duración original interpretada queda disponible junto a sus componentes.
5. **Nulos:** título, tipo, descripción, clasificación y demás textos faltantes se conservan; no se inventan países, personas, fechas ni duraciones. Año/duración usan enteros anulables. Solo `vote_count=0` es un cero real para una entrada sin votos; su score es nulo.
6. **Valoraciones:** se conserva el mayor timestamp para cada usuario/título. Ante empate se conserva la última fila según orden rating1, rating2 y orden de fila original. No hay evidencia para elegir otra; la ambigüedad se contabiliza. Los votos exactos repetidos tampoco se cuentan dos veces.
7. **Títulos repetidos y relleno:** se mantienen, pues el identificador y la plataforma conservan su relación con las valoraciones. No se fusionan remakes ni se eliminan filas por heurísticas sobre sus textos.
8. **Validación:** se aborta ante formato inesperado, claves no únicas, votos huérfanos, puntuaciones fuera de escala o cantidades que no concilien con esta entrega.
"""),
    ("md", "## 1. Ejecutar la transformación"),
    ("code", PREPARACION + '''from src.etl import ejecutar_etl
catalogo, valoraciones, auditoria = ejecutar_etl(RAIZ / "datos/originales")
display(pd.Series({clave: valor for clave, valor in auditoria.items() if not isinstance(valor, dict)}).to_frame("resultado"))
display(pd.DataFrame({"filas": auditoria["filas_plataforma"], "duraciones_corregidas": auditoria["duraciones_reubicadas"]}))'''),
    ("md", "## 2. Comprobar claves y agregación"),
    ("code", '''assert len(catalogo) == 22998
assert catalogo.id.is_unique
assert auditoria["valoraciones_originales"] == 2024289
assert not valoraciones.duplicated(["userId", "movieId"]).any()
assert set(valoraciones.movieId) <= set(catalogo.id)
assert int(catalogo.vote_count.sum()) == len(valoraciones)
assert catalogo.loc[catalogo.vote_count == 0, "score"].isna().all()
display(catalogo[["id", "title", "plataforma", "date_added", "duration_value", "duration_unit", "vote_count", "score"]].head())
display(Markdown(f"**Conciliación:** {len(catalogo):,} entradas; {len(valoraciones):,} valoraciones únicas; {auditoria['valoraciones_eliminadas']:,} filas retiradas; {auditoria['titulos_sin_valoraciones']} títulos sin votos. Hay {auditoria['empates_timestamp_conflictivos']} grupos con empate temporal y puntuaciones diferentes."))'''),
    ("md", "## 3. Confirmar persistencia y trazabilidad\nLos hashes SHA-256 permiten identificar los originales exactos. La API utiliza únicamente el catálogo agregado, no los votos individuales."),
    ("code", '''catalogo_guardado = pd.read_parquet(RAIZ / "datos/procesados/catalogo.parquet")
assert catalogo_guardado.id.tolist() == catalogo.id.tolist()
assert catalogo_guardado.vote_count.sum() == len(valoraciones)
display(pd.DataFrame([{"archivo": ruta.name, "megabytes": round(ruta.stat().st_size / 1e6, 3)} for ruta in (RAIZ / "datos/procesados").glob("*.parquet")]))
display(pd.Series(auditoria["fuentes"], name="sha256").to_frame())'''),
    ("md", "## Conclusión\nEl catálogo conserva el grano original de cada plataforma y sus faltantes. Las listas permiten buscar integrantes por igualdad normalizada, sin coincidencias parciales. La tabla intermedia de votos depurados se guarda fuera del control de versiones para el EDA; los resultados agregados sí forman parte de la entrega.")
])

guardar_notebook("02_EDA.ipynb", [
    ("md", """# 02. Análisis exploratorio
## Alcance y método
Se analizan los catálogos entregados, sin afirmar que representen la oferta actual. Los conteos son **entradas de plataforma**; los géneros y países son multivaluados y sus cantidades no se suman como si fueran exclusivas. Las fechas son de incorporación, no de estreno.

La comparación de promedios usa un modelo nulo de valoraciones intercambiables entre títulos, conservando la cantidad de votos de cada título. Se complementa con 40 permutaciones (semilla 42) y con el análisis de las diferencias entre usuarios. El intervalo de permutación describe variabilidad bajo ese modelo, no un intervalo de confianza de calidad cinematográfica.
"""),
    ("md", "## 1. Cargar los resultados de la ETL"),
    ("code", PREPARACION + ESTILO + '''catalogo = pd.read_parquet(RAIZ / "datos/procesados/catalogo.parquet")
valoraciones = pd.read_parquet(RAIZ / "datos/intermedios/valoraciones_depuradas.parquet")
auditoria = json.loads((RAIZ / "datos/procesados/auditoria_etl.json").read_text(encoding="utf-8"))
display(Markdown(f"**Dimensiones:** catálogo {catalogo.shape}; valoraciones depuradas {valoraciones.shape}."))
display(pd.DataFrame({"tipo": catalogo.dtypes.astype(str), "nulos_pct": catalogo.isna().mean().mul(100).round(2)}))'''),
    ("md", "## 2. Faltantes por plataforma y cobertura temporal"),
    ("code", '''campos_faltantes = ["director", "cast", "country", "date_added", "rating", "duration_value", "description", "score"]
nulos_todos_campos = catalogo.groupby("plataforma").agg(lambda columna: columna.isna().mean() * 100).astype(float)
display(nulos_todos_campos.T.round(2))
nulos_todos_campos.to_csv(RAIZ / "datos/procesados/nulos_por_plataforma.csv")
nulos_plataforma = nulos_todos_campos[campos_faltantes]
sns.heatmap(nulos_plataforma, annot=True, fmt=".1f", vmin=0, vmax=100, cmap="Blues", cbar_kws={"label": "% faltante"})
plt.title("Faltantes por plataforma y campo (%)")
plt.xlabel("Campo"); plt.ylabel("Plataforma")
guardar_figura("faltantes")
cobertura = catalogo.groupby("plataforma").agg(titulos=("id", "size"), con_fecha=("date_added", "count"))
cobertura["cobertura_fecha_pct"] = 100 * cobertura.con_fecha / cobertura.titulos
display(cobertura.round(2))
display(Markdown(f"Amazon Prime tiene fecha en solo **{cobertura.loc['amazon_prime', 'cobertura_fecha_pct']:.2f}%** de sus entradas. Los endpoints de mes y día describen el subconjunto con fecha y no toda la actividad de incorporación. Hulu tiene elenco faltante en **{nulos_plataforma.loc['hulu','cast']:.2f}%** de las entradas: la ausencia de participaciones no permite concluir que un actor no haya trabajado allí."))'''),
    ("md", "## 3. Duplicados y registros de relleno"),
    ("code", '''repetidos_dentro = catalogo.duplicated(["plataforma", "titulo_normalizado"], keep=False)
plataformas_por_titulo = catalogo.groupby("titulo_normalizado").plataforma.nunique()
titulos_multiplataforma = plataformas_por_titulo[plataformas_por_titulo > 1]
relleno = catalogo.title.str.contains(r"ACT 2|TITLE \\d|Series \\d", case=False, na=False) | catalogo.description.fillna("").str.fullmatch(r"\\s*\\d+\\s*")
display(pd.Series({"filas_con_titulo_repetido_dentro": int(repetidos_dentro.sum()), "nombres_en_varias_plataformas": len(titulos_multiplataforma), "duplicados_exactos_votos": auditoria["duplicados_exactos"], "pares_usuario_titulo_repetidos": auditoria["pares_distintos_repetidos"], "votos_eliminados": auditoria["valoraciones_eliminadas"], "posibles_rellenos": int(relleno.sum())}).to_frame("cantidad"))
display(catalogo.loc[repetidos_dentro, ["id", "plataforma", "title", "release_year"]].head(10))
display(catalogo.loc[relleno, ["id", "title", "description"]].head(10))
display(Markdown("Se mantienen las entradas repetidas y los posibles rellenos para no alterar la relación con los votos. La detección es una señal de calidad, no una prueba automática de invalidez; el recomendador puede verse perjudicado por descripciones poco informativas."))'''),
    ("md", "## 4. Composición: plataforma, tipo y año de estreno"),
    ("code", '''composicion = pd.crosstab(catalogo.plataforma, catalogo.type)
display(composicion)
composicion.plot.bar(stacked=True, figsize=(10,5))
plt.title("Entradas por plataforma y tipo"); plt.xlabel("Plataforma"); plt.ylabel("Cantidad de entradas"); plt.xticks(rotation=0)
guardar_figura("plataformas_tipos")
catalogo.groupby(["release_year", "type"]).size().unstack(fill_value=0).plot(figsize=(11,5))
plt.title("Catálogo entregado por año de estreno"); plt.xlabel("Año de estreno"); plt.ylabel("Cantidad de entradas")
guardar_figura("anios_estreno")
display(Markdown(f"La plataforma con más entradas es **{catalogo.plataforma.value_counts().index[0]}**. El catálogo abarca estrenos entre **{catalogo.release_year.min()} y {catalogo.release_year.max()}**. La concentración por año describe esta selección de catálogos y no la producción audiovisual mundial."))'''),
    ("md", "## 5. Géneros, países y clasificación por edad\nCada entrada se cuenta una vez por valor individual. Las categorías de las plataformas no constituyen una taxonomía uniforme."),
    ("code", '''for campo, etiqueta in [("listed_in", "Género"), ("country", "País"), ("rating", "Clasificación por edad")]:
    frecuencias = catalogo[campo].explode().dropna().value_counts().head(12)
    frecuencias.sort_values().plot.barh(figsize=(10,5))
    plt.title(f"{etiqueta}: 12 valores más frecuentes"); plt.xlabel("Entradas que incluyen el valor"); plt.ylabel(etiqueta)
    guardar_figura(f"composicion_{campo}")
    display(frecuencias.to_frame("entradas"))
display(Markdown("Un país o género frecuente puede deberse a la composición de las plataformas y a su cobertura. Las clasificaciones por edad se conservan tal como fueron entregadas: no se asume equivalencia entre `13+`, `PG-13` y categorías de otras jurisdicciones."))'''),
    ("md", "## 6. Duración de películas y valores atípicos\nSe excluyen temporadas y duraciones faltantes. La regla de Tukey (1,5 IQR) marca extremos estadísticos y no errores demostrados."),
    ("code", '''peliculas = catalogo[(catalogo.type == "Movie") & (catalogo.duration_unit == "minutos")].copy()
duraciones = peliculas.duration_value.dropna().astype(float)
cuartil_inferior, cuartil_superior = duraciones.quantile([.25, .75])
rango_intercuartil = cuartil_superior - cuartil_inferior
limite_inferior = cuartil_inferior - 1.5 * rango_intercuartil
limite_superior = cuartil_superior + 1.5 * rango_intercuartil
atipicos = peliculas[(peliculas.duration_value < limite_inferior) | (peliculas.duration_value > limite_superior)]
display(duraciones.describe().to_frame("minutos"))
duraciones.hist(bins=60)
plt.axvline(limite_superior, color="black", linestyle="--", label="Límite superior 1,5 IQR")
plt.title("Duración de películas con duración conocida"); plt.xlabel("Minutos"); plt.ylabel("Entradas"); plt.legend()
guardar_figura("duracion_peliculas")
display(atipicos.sort_values("duration_value", ascending=False)[["id", "title", "duration_value", "plataforma"]].head(10))
display(Markdown(f"La mediana es **{duraciones.median():.0f} minutos**. Hay **{len(atipicos)}** extremos por la regla IQR (límites {limite_inferior:.1f} y {limite_superior:.1f} minutos); se conservan porque pueden ser cortos o producciones extensas válidas. Las series no participan en estos estadísticos."))'''),
    ("md", "## 7. Distribución y volumen de valoraciones"),
    ("code", '''valoraciones.rating.value_counts().sort_index().plot.bar()
plt.title("Valoraciones depuradas por puntuación"); plt.xlabel("Puntuación (0,5 a 5)"); plt.ylabel("Cantidad de valoraciones"); plt.xticks(rotation=0)
guardar_figura("distribucion_valoraciones")
votos_usuario = valoraciones.groupby("userId").size()
figura, ejes = plt.subplots(1, 2, figsize=(12,4))
catalogo.vote_count.hist(bins=30, ax=ejes[0]); ejes[0].set(title="Valoraciones por entrada", xlabel="Cantidad por entrada", ylabel="Entradas")
ejes[1].hist(votos_usuario, bins=np.geomspace(1, votos_usuario.max()+1, 35)); ejes[1].set_xscale("log"); ejes[1].set(title="Valoraciones por usuario", xlabel="Cantidad por usuario (escala log)", ylabel="Usuarios")
guardar_figura("volumen_valoraciones")
display(pd.DataFrame({"por_titulo": catalogo.vote_count.describe(), "por_usuario": votos_usuario.describe()}))
umbral_votos = 100
cobertura_umbral = float((catalogo.vote_count >= umbral_votos).mean())
configuracion = {"umbral_votos": umbral_votos, "justificacion": "100 se sitúa sobre el tercer cuartil y selecciona entradas con mayor respaldo dentro de esta distribución estrecha; no garantiza distinguir calidad.", "cobertura": cobertura_umbral}
(RAIZ / "datos/procesados/configuracion.json").write_text(json.dumps(configuracion, ensure_ascii=False, indent=2), encoding="utf-8")
display(Markdown(f"Los votos por entrada van de **{catalogo.vote_count.min()} a {catalogo.vote_count.max()}**, con mediana **{catalogo.vote_count.median():.0f}** y tercer cuartil **{catalogo.vote_count.quantile(.75):.0f}**. El umbral **100**, superior al tercer cuartil, conserva **{cobertura_umbral:.2%}** del catálogo con mayor respaldo relativo. Es un filtro de volumen, no una validación de calidad. No hay entradas sin votos en esta entrega; si aparecieran, su score seguiría nulo."))'''),
    ("md", "## 8. ¿Los promedios distinguen títulos?\nBajo puntuaciones independientes de los títulos, la varianza esperada de una media es `varianza_global/n`. Se compara la dispersión entre medias con la raíz del promedio de esas varianzas y con permutaciones que mantienen cada cantidad de votos."),
    ("code", '''from src.analisis import analizar_variabilidad
variabilidad = analizar_variabilidad(valoraciones)
(RAIZ / "datos/procesados/variabilidad.json").write_text(json.dumps(variabilidad, ensure_ascii=False, indent=2), encoding="utf-8")
display(pd.Series({clave: valor for clave, valor in variabilidad.items() if not isinstance(valor, list)}).to_frame("valor"))
figura, ejes = plt.subplots(1, 2, figsize=(12,4))
catalogo.score.hist(bins=45, ax=ejes[0]); ejes[0].set(title="Promedios observados por entrada", xlabel="Score promedio", ylabel="Entradas")
ejes[1].hist(variabilidad["dispersiones_permutadas"], bins=12, label="40 permutaciones")
ejes[1].axvline(variabilidad["desviacion_medias_titulo"], color="black", linestyle="--", label="Observado")
ejes[1].set(title="Dispersión de medias bajo azar", xlabel="Desviación entre medias", ylabel="Permutaciones"); ejes[1].legend()
guardar_figura("variabilidad_scores")
display(Markdown(f"La desviación de medias por título es **{variabilidad['desviacion_medias_titulo']:.4f}**, frente a **{variabilidad['desviacion_esperada_azar']:.4f}** esperada por azar. El intervalo central del 95% de las permutaciones es **{variabilidad['intervalo_95_dispersion_azar'][0]:.4f} a {variabilidad['intervalo_95_dispersion_azar'][1]:.4f}**. La cercanía de las magnitudes desaconseja interpretar diferencias pequeñas como diferencias reales de calidad. Esto no demuestra que los datos sean aleatorios ni que todos los títulos sean equivalentes."))'''),
    ("md", "## 9. Diferencias sistemáticas entre usuarios\nSe restringe el análisis de medias de usuarios a quienes tienen al menos 20 valoraciones para reducir el ruido por muestras diminutas. Se compara su dispersión con `sqrt(mean(varianza_global/n_usuario))`. El ajuste resta a cada voto la media de ese usuario; es exploratorio y no modifica los scores de la API."),
    ("code", '''resumen_usuarios = valoraciones.groupby("userId").rating.agg(["mean", "size"])
usuarios_frecuentes = resumen_usuarios[resumen_usuarios["size"] >= 20]
usuarios_frecuentes["mean"].hist(bins=40)
plt.title("Promedios de usuarios con al menos 20 valoraciones"); plt.xlabel("Promedio por usuario"); plt.ylabel("Usuarios")
guardar_figura("sesgo_usuarios")
display(Markdown(f"En **{variabilidad['usuarios_con_20_valoraciones']:,} usuarios** con 20 o más votos, la desviación entre medias es **{variabilidad['desviacion_medias_usuario_20']:.4f}** frente a **{variabilidad['desviacion_esperada_usuario_20']:.4f}** esperada por tamaño de muestra. Los percentiles 10 y 90 son **{variabilidad['media_usuario_p10']:.2f} y {variabilidad['media_usuario_p90']:.2f}**. Esto es compatible con diferencias sistemáticas de uso de la escala, aunque también puede reflejar qué títulos elige cada persona. Al centrar por usuario, la desviación entre medias residuales de títulos es **{variabilidad['desviacion_medias_ajustadas_usuario']:.4f}**. Los endpoints devuelven el promedio solicitado sin tratarlo como ranking fiable ni preferencia personalizada."))'''),
    ("md", "## 10. Nube de palabras\nSe utilizan descripciones disponibles con stopwords inglesas. El tamaño representa frecuencia, no calidad ni popularidad."),
    ("code", '''from wordcloud import WordCloud, STOPWORDS
texto_descripciones = " ".join(catalogo.description.dropna().astype(str))
nube = WordCloud(width=1200, height=500, background_color="white", colormap="viridis", stopwords=STOPWORDS, random_state=42, collocations=False).generate(texto_descripciones)
plt.figure(figsize=(12,5)); plt.imshow(nube, interpolation="bilinear"); plt.axis("off"); plt.title("Términos frecuentes en las descripciones")
guardar_figura("nube_palabras")'''),
    ("md", """## Conclusiones y decisiones para la API
1. Se conservan entradas, títulos repetidos, extremos y posibles rellenos; no hay evidencia suficiente para fusionar o descartar obras.
2. Mes y día se calculan sobre fechas conocidas; no permiten comparar actividad real entre plataformas sin considerar su cobertura.
3. Las búsquedas de actores solo usan elenco registrado; director y elenco no son intercambiables.
4. El umbral de 100 valoraciones filtra por respaldo relativo en la distribución observada. No elimina sesgos de usuarios ni garantiza significación.
5. `score_titulo` y `votos_titulo` entregan promedios descriptivos y una advertencia de interpretación. No se usan para ordenar el recomendador.
6. El recomendador se basa en contenido: los géneros aportan señal, pero evaluarlo con coincidencia de géneros favorece una característica que ya forma parte de su entrada. Se explora una alternativa colaborativa en el siguiente notebook antes de decidir.
""")
])

guardar_notebook("03_recomendacion.ipynb", [
    ("md", """# 03. Recomendación y evaluación
## Objetivo
Devolver cinco nombres distintos, excluyendo todas las entradas cuyo título normalizado coincida con el consultado. Si hay varias coincidencias se evalúa cada entrada por separado, preservando plataforma y año.

## Método y supuestos
TF-IDF de descripción y géneros, stopwords inglesas y similitud coseno. Se compara con descripción sola, azar y un enfoque colaborativo de coseno entre vectores título-usuario centrados por media de usuario. No se usa el score promedio como señal de afinidad.

La muestra es de 200 entradas al azar, semilla 42, compartida por los enfoques. Cada uno recomienda cinco nombres únicos. El azar también excluye el título consultado y evita nombres repetidos. La métrica es proporción con al menos un género en común. El intervalo de la mejora utiliza bootstrap pareado de entradas consultadas (2.000 remuestreos), no 1.000 recomendaciones supuestamente independientes.
"""),
    ("md", "## 1. Preparar el catálogo"),
    ("code", PREPARACION + ESTILO + '''from src.recomendador import entrenar_representacion, recomendar_posicion
from src.analisis import evaluar_enfoques
catalogo = pd.read_parquet(RAIZ / "datos/procesados/catalogo.parquet")
valoraciones = pd.read_parquet(RAIZ / "datos/intermedios/valoraciones_depuradas.parquet")
vectorizador, matriz_tfidf = entrenar_representacion(catalogo)
display(Markdown(f"Matriz dispersa: **{matriz_tfidf.shape[0]:,} entradas × {matriz_tfidf.shape[1]:,} términos**, {matriz_tfidf.nnz:,} valores no nulos. No se construye una matriz título×título."))'''),
    ("md", "## 2. Ejemplo de cinco recomendaciones\nEl desempate es estable según orden de catálogo. Una similitud cero indica falta de señal; en ese caso el orden no permite afirmar afinidad semántica."),
    ("code", '''posicion_consulta = int(catalogo.index[catalogo.titulo_normalizado == "toy story"][0])
sugerencias = recomendar_posicion(catalogo, matriz_tfidf, posicion_consulta)
display(catalogo.loc[[posicion_consulta], ["id", "title", "plataforma", "listed_in", "description"]])
tabla_sugerencias = catalogo.iloc[[indice for indice, _ in sugerencias]][["title", "plataforma", "listed_in"]].copy()
tabla_sugerencias["similitud_coseno"] = [similitud for _, similitud in sugerencias]
display(tabla_sugerencias)
assert len(sugerencias) == 5
assert len(set(catalogo.iloc[indice].titulo_normalizado for indice, _ in sugerencias)) == 5
assert all(catalogo.iloc[indice].titulo_normalizado != "toy story" for indice, _ in sugerencias)'''),
    ("md", "## 3. Evaluar contenido, azar y alternativa colaborativa\nLa alternativa colaborativa se explora en los votos disponibles, sin partición temporal porque se evalúa coherencia de género, no predicción de valoraciones futuras. No se afirma precisión personalizada ni rendimiento fuera de muestra de usuarios."),
    ("code", '''evaluaciones, resumen, memoria = evaluar_enfoques(catalogo, valoraciones)
tabla_evaluacion = pd.DataFrame(resumen).T
display(tabla_evaluacion)
tasas = tabla_evaluacion[["coincidencia_genero", "azar"]].astype(float) * 100
tasas.plot.bar(figsize=(11,5))
plt.title("Recomendaciones con al menos un género compartido (200 consultas × 5)")
plt.ylabel("Recomendaciones (%)"); plt.xlabel("Enfoque"); plt.xticks(rotation=15, ha="right"); plt.ylim(0,100)
plt.legend(["Enfoque evaluado", "Cinco nombres al azar"])
guardar_figura("evaluacion_recomendador")
display(Markdown("\\n\\n".join(f"**{enfoque}:** {valores['coincidencia_genero']:.1%}, frente a {valores['azar']:.1%} del azar; mejora {valores['diferencia']*100:.1f} puntos porcentuales, IC95% bootstrap [{valores['ic95_diferencia_bootstrap_titulos'][0]*100:.1f}, {valores['ic95_diferencia_bootstrap_titulos'][1]*100:.1f}]." for enfoque, valores in resumen.items())))'''),
    ("md", "## 4. Memoria y elección final"),
    ("code", '''display(pd.DataFrame(memoria).T)
bytes_matriz_completa_float32 = len(catalogo) ** 2 * 4
bytes_dispersa = matriz_tfidf.data.nbytes + matriz_tfidf.indices.nbytes + matriz_tfidf.indptr.nbytes
display(Markdown(f"La matriz título×título float32 requeriría **{bytes_matriz_completa_float32 / 1e9:.2f} GB** solo en sus valores. La TF-IDF dispersa ocupa **{bytes_dispersa / 1e6:.2f} MB** en sus buffers. Esto no representa la memoria total del proceso. La API calcula un vector de {len(catalogo):,} similitudes por consulta, y no carga los votos individuales."))
contenido = resumen["descripcion_generos"]["coincidencia_genero"]
colaborativo = resumen["colaborativo_centrado_usuario"]["coincidencia_genero"]
display(Markdown(f"**Elección:** contenido con descripción y géneros ({contenido:.1%}); el colaborativo centrado alcanza {colaborativo:.1%}. El colaborativo no aporta una mejora en esta métrica suficiente para justificar cargar una matriz de votos en producción. No se incorpora un híbrido sin evidencia de mejora. La decisión está limitada a la métrica y muestra de esta entrega."))'''),
    ("md", """## Limitaciones
- Compartir un género es una aproximación débil a relevancia; no mide satisfacción, diversidad ni utilidad para cada usuario.
- Incluir géneros en TF-IDF y luego evaluar coincidencia de géneros favorece al modelo. La variante de descripción sola sirve como comparación menos circular.
- La taxonomía difiere entre plataformas. No se equiparan sinónimos ni se traducen géneros: serían transformaciones adicionales.
- No se interpreta similitud coseno como probabilidad. Descripciones genéricas, faltantes o de relleno reducen la señal.
- El bootstrap contempla variación en consultas muestreadas; no acredita desempeño en otros catálogos.
- No hay un modelo supervisado, ni una evaluación predictiva temporal. El colaborativo es exploración y no se despliega.
""")
])

print("Tres notebooks creados")
