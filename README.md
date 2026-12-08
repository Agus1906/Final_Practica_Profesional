# Ingeniería de datos y sistema de recomendación

Proyecto final de Práctica Profesional: integración de cuatro catálogos de streaming, depuración de valoraciones, análisis exploratorio y API FastAPI con recomendaciones por contenido.

**Repositorio:** https://github.com/Agus1906/Final_Practica_Profesional

**API pública:** [documentación interactiva](https://final-practica-profesional.onrender.com/docs) · [estado del servicio](https://final-practica-profesional.onrender.com/).

**Interfaz visual:** [Plano: explorar películas y series](https://final-practica-profesional.onrender.com/explorar).

## 1. Resultado y alcance

| Verificación | Resultado |
| --- | ---: |
| Entradas de catálogo | 22.998 |
| Netflix / Amazon Prime / Hulu / Disney+ | 8.807 / 9.668 / 3.073 / 1.450 |
| Valoraciones originales | 2.024.289 |
| Valoraciones depuradas | 2.001.677 |
| Filas de valoraciones retiradas | 22.612 |
| Pares usuario/título con repeticiones | 22.102 |
| Duplicados exactos de valoraciones | 29 |
| Empates usuario/título/timestamp con puntuaciones distintas | 67 |
| Valoraciones huérfanas / títulos sin votos | 0 / 0 |
| Duraciones reubicadas desde clasificación | 292 Hulu + 3 Netflix |

Una entrada representa un título **en una plataforma**, no una obra única global. Se mantienen nombres repetidos y posibles remakes. Las cuatro plataformas numeran desde `s1`; el identificador prefijado evita mezclar sus valoraciones.

La entrega incluye tres notebooks ejecutados con sus resultados, el catálogo Parquet procesado, siete endpoints, una configuración de despliegue y evidencia reproducible. Los datos originales son los entregados por la cátedra, no la oferta actual de las plataformas.

## 2. Tecnologías y estructura

Python 3.14, pandas, NumPy, PyArrow, FastAPI/Uvicorn, scikit-learn, SciPy, Matplotlib, Seaborn, WordCloud, Jupyter/nbclient y pytest. `requirements.txt` instala solo lo necesario para la API; `requirements-dev.txt` agrega análisis y verificación. Las versiones corresponden al entorno utilizado para ejecutar la entrega.

```text
Final_Practica_Profesional/
├── main.py                        # API y ciclo de carga
├── src/
│   ├── comun.py                   # Normalización de consultas
│   ├── etl.py                     # Extracción, transformación y persistencia
│   ├── analisis.py                # Variabilidad y evaluación de enfoques
│   └── recomendador.py            # TF-IDF y similitud por consulta
├── datos/
│   ├── originales/                # CSV locales, excluidos de Git
│   ├── intermedios/               # Votos depurados locales, excluidos de Git
│   └── procesados/                # Catálogo, agregados y auditorías publicables
├── notebooks/
│   ├── 01_ETL.ipynb
│   ├── 02_EDA.ipynb
│   └── 03_recomendacion.ipynb
├── docs/                          # Evidencia JSON/Markdown y figuras
├── scripts/                       # Ejecución y comprobaciones reproducibles
├── tests/test_api.py
├── requirements.txt
├── requirements-dev.txt
└── render.yaml
```

## 3. Ejecutar la API localmente

No hace falta ejecutar la ETL para consultar la API: el catálogo procesado está incluido en el repositorio.

1. Clonar el repositorio y entrar a su carpeta:

   ```powershell
   git clone https://github.com/Agus1906/Final_Practica_Profesional.git
   cd Final_Practica_Profesional
   ```

2. Crear el entorno e instalar dependencias con Python 3.14:

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

3. Iniciar el servidor:

   ```powershell
   .\.venv\Scripts\python.exe -m uvicorn main:app --reload
   ```

4. Abrir [Swagger UI](http://127.0.0.1:8000/docs). En Linux/macOS usar `.venv/bin/python` en lugar de `.\.venv\Scripts\python.exe`.

El catálogo, los índices de personas y la representación TF-IDF se cargan una sola vez mediante `lifespan`. Los endpoints no leen los CSV ni las valoraciones individuales. La ausencia de un archivo procesado es un error de configuración que impide iniciar; no se oculta con resultados vacíos.

## 4. Reproducir ETL, EDA y evaluación

1. Instalar el entorno de desarrollo:

   ```powershell
   .\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
   ```

2. Extraer en `datos/originales/` los seis CSV de la entrega: `netflix_titles.csv`, `amazon_prime_titles.csv`, `hulu_titles.csv`, `disney_plus_titles.csv`, `rating1.csv` y `rating2.csv`. Los `.rar` y `.zip` contienen estos archivos; deben descomprimirse antes de ejecutar la ETL. No se descargan fuentes alternativas.

3. Ejecutar en orden los tres notebooks, o utilizar:

   ```powershell
   .\.venv\Scripts\python.exe -X utf8 scripts/ejecutar_notebooks.py
   ```

   El primer notebook ejecuta la ETL; el segundo fija el umbral de votos a partir de su distribución; el tercero mide la recomendación. El script utiliza el intérprete activo, crea un kernel temporal dentro del proyecto y guarda las salidas en cada notebook. `scripts/crear_notebooks.py` es el generador de los notebooks fuente y **sobrescribe sus salidas**; no hace falta ejecutarlo para reproducir el análisis.

4. Para ejecutar solo la ETL:

   ```powershell
   .\.venv\Scripts\python.exe -X utf8 -m src.etl --originales datos/originales
   ```

Los votos depurados se guardan en `datos/intermedios/valoraciones_depuradas.parquet` para el análisis local. No se cargan en producción. Los hashes SHA-256 de las fuentes y los conteos se registran en `datos/procesados/auditoria_etl.json`. El catálogo procesado ocupa aproximadamente 5,6 MB.

## 5. Decisiones de transformación y nulos

| Campo o situación | Criterio |
| --- | --- |
| `id` | Prefijos n/a/h/d + `show_id`: ns, as, hs y ds; igualdad con `movieId` |
| `director`, `cast`, `country`, `listed_in` | Listas de valores individuales, separados por coma y sin espacios exteriores; nulos conservados |
| `date_added` | Fecha interpretada con formato de mes inglés y persistida como timestamp de fecha; al exportar se representa AAAA-mm-dd. Sin imputación |
| Mes / día de semana | Derivados de fecha conocida; lunes=0, domingo=6; sin fecha permanecen nulos |
| `release_year` | Entero anulable; no se obtiene de la fecha de incorporación |
| `duration` | Se conserva la cadena corregida y se derivan `duration_value` y `duration_unit` (minutos o temporadas), sin imputar |
| Duración en `rating` | Se mueve a `duration` y la clasificación queda nula; también se corrigen tres casos de Netflix con el mismo defecto |
| Clasificación y otros textos | No se rellenan ni se normalizan categorías entre plataformas |
| Votos repetidos | Se conserva el timestamp mayor por usuario/título; empate: última fila en el orden original rating1, rating2 |
| Sin valoraciones | `vote_count=0` y `score=null`; no ocurre en esta entrega, pero está contemplado |
| Títulos repetidos | Se conservan por ID; la API devuelve todas las coincidencias con plataforma y año |
| Textos de relleno y duraciones extremas | Se señalan en el EDA y se conservan; no se elimina información por heurística |

Los promedios de actor y director son **medias de scores de títulos**, sin ponderar por cantidad de votos, y excluyen scores faltantes. Un título se cuenta una sola vez para una persona aunque su nombre se repita en la lista. No se toma `director` como sustituto de `cast`. Los conteos son participaciones registradas por entrada de plataforma.

## 6. Hallazgos del EDA e interpretación

- Amazon Prime registra fecha en 155 de 9.668 entradas: **1,60%**. Se excluyen **9.554 entradas sin fecha** de mes y día. Los resultados no representan todas las incorporaciones históricas.
- Hulu no registra elenco en sus entradas. Los endpoints de actores describen la cobertura del campo, no una filmografía exhaustiva.
- Las valoraciones por entrada oscilan entre **54 y 125**, con mediana **87** y tercer cuartil **93**. Se fija el umbral en **100**, superior al tercer cuartil: conserva **9,07%** del catálogo con mayor respaldo relativo. No se reduce el umbral para lograr que todas las consultas devuelvan un promedio.
- La desviación entre scores por título es **0,1144**, frente a **0,1148** esperada bajo valoraciones independientes de los títulos. Cuarenta permutaciones producen un intervalo central de dispersión **[0,1138; 0,1162]**. La variación observada es compatible con ruido muestral bajo ese modelo; no demuestra equivalencia entre obras ni que la fuente sea aleatoria.
- Para 13.088 usuarios con al menos 20 votos, la desviación entre medias es **0,4733**, frente a **0,1455** esperada por tamaño de muestra. Hay diferencias de uso de la escala compatibles con sesgos personales y/o selección de títulos. Centrar por usuario reduce la dispersión de medias por título a **0,1024**.
- `score_titulo` y `votos_titulo` devuelven el promedio descriptivo exigido; **no acreditan calidad ni afinidad personalizada**. El umbral de votos controla volumen, no estos sesgos.

El notebook EDA incluye tipos, nulos globales y por plataforma, duplicados dentro y entre plataformas, composición por tipo/año/género/país/clasificación, duración con regla IQR, distribución de votos, volumen por usuario/título y nube de palabras. No se suman géneros y países como categorías excluyentes.

## 7. API

Todas las rutas son `GET`. Las entradas se comparan en minúsculas, sin tildes ni espacios exteriores. Las personas se buscan por nombre individual completo, sin búsquedas de subcadenas. No se resuelven alias ni traducciones.

| Ruta | Resultado |
| --- | --- |
| `/cantidad_filmaciones_mes/{mes}` | Conteo por mes español, sin distinguir año/plataforma y excluyendo fechas nulas |
| `/cantidad_filmaciones_dia/{dia}` | Conteo por día de semana español, no día del mes |
| `/score_titulo/{titulo}` | Todas las coincidencias con ID, plataforma, año y promedio |
| `/votos_titulo/{titulo}` | Cantidad/promedio solo si cada coincidencia alcanza 100 votos; en caso contrario solo identificación y mensaje |
| `/get_actor/{nombre_actor}` | Participaciones registradas en cast y media de los scores de sus títulos |
| `/get_director/{nombre_director}` | Media y listado de todos sus títulos, con tipo, duración y score |
| `/recomendacion/{titulo}` | Cinco nombres distintos por cada coincidencia, ordenados por similitud; excluye el título consultado |

Se devuelve **404** para título, actor o director inexistentes, y **422** para un mes o día inválido. La raíz informa estado y enlaza `/docs`. Los títulos con `/` se admiten mediante un parámetro de ruta y deben codificarse como URL cuando corresponda.

### Ejemplos y evidencia

Las respuestas completas de los siete endpoints, además de umbral incumplido, 404 y 422, están copiadas en [evidencia de endpoints](docs/evidencia_endpoints.md). Su versión JSON está en [evidencia_endpoints.json](docs/evidencia_endpoints.json). Fueron contrastadas contra peticiones HTTP a Uvicorn en [verificacion_http.json](docs/verificacion_http.json) y contra el servicio público de Render en [verificacion_publica.json](docs/verificacion_publica.json). Las diez respuestas públicas coincidieron con las verificadas localmente; `/docs` y `/openapi.json` también respondieron HTTP 200.

```powershell
curl.exe "http://127.0.0.1:8000/cantidad_filmaciones_mes/enero"
curl.exe "http://127.0.0.1:8000/cantidad_filmaciones_dia/mi%C3%A9rcoles"
curl.exe "http://127.0.0.1:8000/score_titulo/Toy%20Story"
curl.exe "http://127.0.0.1:8000/votos_titulo/The%20Great%20British%20Baking%20Show"
curl.exe "http://127.0.0.1:8000/get_actor/Tim%20Allen"
curl.exe "http://127.0.0.1:8000/get_director/John%20Cherry"
curl.exe "http://127.0.0.1:8000/recomendacion/Toy%20Story"
```

Ejemplo de respuesta real:

```json
{
  "mensaje": "1025 cantidad de títulos fueron incorporados al catálogo en el mes de enero",
  "mes": "enero",
  "cantidad": 1025,
  "excluidos_sin_fecha": 9554
}
```

## 8. Recomendación y evaluación

Se representa `description` + géneros mediante TF-IDF con stopwords inglesas. Se usa coseno entre una fila y toda la matriz dispersa. No se entrena un modelo supervisado ni se construye la matriz completa de similitudes. El orden de catálogo resuelve empates de forma determinista. Los resultados exponen la similitud, que no representa una probabilidad.

Muestra aleatoria reproducible de **200 entradas**, cinco recomendaciones por entrada, semilla **42**. Métrica: proporción de recomendaciones que comparten al menos un género. La base aleatoria excluye el título consultado y evita nombres repetidos, igual que el recomendador.

| Enfoque | Género compartido | Azar | Mejora (puntos porcentuales) |
| --- | ---: | ---: | ---: |
| Solo descripción | 27,0% | 12,6% | 14,4 |
| Descripción + géneros | 48,7% | 12,6% | 36,1 |
| Colaborativo centrado por usuario | 13,2% | 12,6% | 0,6 |

Para descripción + géneros, el IC95% bootstrap pareado por consulta de la mejora es **[30,7; 41,2] puntos**. Para el colaborativo es **[-2,5; 3,5] puntos**. Se adopta contenido con géneros; el colaborativo no aporta mejora demostrada en esta métrica. No se incorpora un híbrido sin evidencia.

**Limitación de evaluación:** el género forma parte de la entrada y de la métrica; esta evaluación favorece al modelo y no acredita relevancia para usuarios. El colaborativo se explora sin partición temporal porque no se mide predicción futura. No se afirma capacidad predictiva fuera de muestra. Las categorías no se traducen ni armonizan entre plataformas.

**Limitación observada:** para `Toy Story`, entre las cinco sugerencias aparece `Series before 1C onboarding - 2`, una entrada de texto sospechoso. Se conserva por la restricción de transformaciones del enunciado; ilustra que TF-IDF y coincidencia de género no bastan para garantizar pertinencia. Similitudes cero también indican falta de señal, no afinidad.

La matriz TF-IDF de contenido tiene 22.998 × 40.018 posiciones, 478.734 valores no nulos y ocupa **3,92 MB** en buffers. Una matriz completa float32 de similitudes requeriría **2,12 GB** solo para sus valores. La medición local del proceso con TestClient se conserva en `docs/medicion_local.json`; no equivale a medir memoria en Render.

## 9. Interfaz visual y TMDB

`/explorar` presenta un catálogo navegable con búsqueda por título, filtros por plataforma y tipo, paginación, fichas con descripción y cinco recomendaciones. Se utiliza HTML, CSS y JavaScript sin un proceso adicional de compilación, servido por el mismo FastAPI en Render.

La interfaz consulta estos endpoints adicionales:

| Ruta | Uso |
| --- | --- |
| `/api/catalogo` | Búsqueda parcial normalizada, filtros y páginas de 12 entradas |
| `/api/filmaciones/{identificador}` | Ficha de una entrada concreta por ID de plataforma |
| `/api/filmaciones/{identificador}/recomendaciones` | Cinco recomendaciones con sus IDs y fichas |
| `/api/filmaciones/{identificador}/tmdb` | Póster, fondo, logo y sinopsis adicionales cuando existe una coincidencia verificable |

El enriquecimiento **no modifica** el Parquet, la ETL, los promedios académicos ni el modelo. Las descripciones originales siguen disponibles cuando TMDB no está configurado o falla. Los pósteres ausentes muestran una portada tipográfica identificada como carátula no disponible; no se inventan imágenes ni se presentan respuestas simuladas como datos reales.

### Configurar la credencial

1. Crear una cuenta personal en [TMDB](https://www.themoviedb.org/signup) y solicitar acceso de desarrollador desde la sección API de la cuenta. La persona titular debe revisar y aceptar los términos de TMDB.
2. En Render, abrir el servicio **final-practica-profesional → Environment → Edit** y añadir `TMDB_TOKEN` con el **API Read Access Token**. También se admite `TMDB_API_KEY` como alternativa; si se definen ambos, se utiliza el token. No pegar credenciales en chats, archivos versionados o JavaScript público.
3. Guardar la variable y desplegar nuevamente. El token solo se envía desde el backend a la API oficial de TMDB. La interfaz nunca recibe la credencial.
4. Abrir `/explorar`, buscar `Toy Story` y comprobar el póster y la sinopsis. `/api/filmaciones/ds1378/tmdb` muestra `estado=disponible` si se obtuvo una coincidencia; `sin_configurar`, `sin_coincidencia` o `no_disponible` describen los casos alternativos.

Para ejecutar localmente, definir la variable en la sesión antes de iniciar Uvicorn. `.env.example` documenta los nombres; la aplicación **no carga archivos `.env` automáticamente**. Si se usa `Read-Host -AsSecureString` en PowerShell, convertir el valor únicamente para asignarlo a `$env:TMDB_TOKEN`, sin imprimirlo ni guardarlo en el historial. También puede configurarse desde las variables del entorno del IDE.

### Correspondencia, caché y errores

- Los IDs del trabajo (`ds1378`, etc.) son distintos de los IDs de TMDB. Se busca por tipo y título; una película requiere título original/traducido normalizado exacto y el mismo año. Ante ambigüedad no se asigna una carátula por popularidad.
- Para series, se prefiere año de primera emisión coincidente. Si el nombre exacto es único se permite otro año, porque `release_year` del catálogo puede indicar una temporada posterior (por ejemplo, Stranger Things figura como 2019).
- Se identifica el título con nombres en inglés (idioma predominante del catálogo) y título original; luego se solicitan ficha e imágenes en español de Argentina. Así un original coreano con título inglés no se confunde con su traducción al español. El logo puede ser español, inglés o sin idioma según disponibilidad. Si falta sinopsis española se utiliza la disponible en inglés o el texto académico; no se traducen textos automáticamente. La falta de logo no impide mostrar póster y sinopsis.
- Caché en memoria limitada a **512 entradas**: resultados 24 horas, sin coincidencia una hora, fallos un minuto. Se pierde al reiniciar o suspender la instancia. No se descargan imágenes al servidor; se entregan sus URL oficiales.
- Se limitan a cuatro las consultas concurrentes al proveedor. Los errores de credencial o límite (`401`, `403`, `429`) introducen una pausa de un minuto antes de nuevas solicitudes. Los tiempos de espera y respuestas inválidas no interrumpen las fichas del catálogo.
- La atribución, el logo oficial y el aviso requerido aparecen en **Acerca de los datos**. Fuentes: [autenticación](https://developer.themoviedb.org/docs/authentication-application), [búsqueda de películas](https://developer.themoviedb.org/reference/search-movie), [imágenes](https://developer.themoviedb.org/reference/movie-images), [atribución](https://www.themoviedb.org/about/logos-attribution).

**Estado de la integración:** TMDB conectado en producción mediante `TMDB_TOKEN`, guardado únicamente en Render. Se verificaron llamadas reales para Toy Story, Stranger Things y Parasite; en Chrome se comprobó la carga efectiva del póster y logo de Toy Story y su sinopsis en español. La evidencia pública, sin credenciales, está en [tmdb_publica.json](docs/tmdb_publica.json). Los títulos sin correspondencia verificable conservan su descripción original y la portada alternativa.

## 10. Pruebas y comprobaciones

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -X utf8 scripts/registrar_evidencia.py
.\.venv\Scripts\python.exe -X utf8 scripts/verificar_local.py
```

Se verificaron **27 pruebas**, incluyendo búsqueda, filtros, paginación, fichas, correspondencia TMDB, caché, errores del proveedor y equivalencia de la representación preparada con la calculada por los notebooks. Los casos de TMDB utilizan `MockTransport` y no requieren credenciales ni hacen llamadas externas. Las pruebas de fuentes originales requieren los CSV locales y la tabla intermedia; las de API utilizan el catálogo incluido. La verificación HTTP inicia Uvicorn en un puerto local libre, comprueba diez consultas y `/docs`/`openapi.json`, y detiene el proceso al terminar.

Los tres notebooks fueron ejecutados completos y guardados con resultados. Las figuras se incluyen en `docs/figuras/`. La versión de Starlette instalada emite una advertencia de deprecación de `httpx` en TestClient; las pruebas pasan y las peticiones HTTP reales también se verificaron.

## 11. Despliegue público verificado

Servicio publicado el **7 de diciembre de 2026** en el plan **Free** de Render, con Python 3.14.0. La versión inicial se desplegó desde `d5b961cf78bb6d46b52d3d8fd728ddd4ed5e4406`; la interfaz y TMDB se agregaron posteriormente en `main`.

- [API y Swagger UI](https://final-practica-profesional.onrender.com/docs).
- [Recomendación de ejemplo](https://final-practica-profesional.onrender.com/recomendacion/Toy%20Story).
- [Evidencia de peticiones públicas sin autenticación](docs/verificacion_publica.json).

`render.yaml` contiene la configuración revisable del servicio:

1. Conectar Render al repositorio público indicado y seleccionar la rama publicada.
2. Crear el servicio mediante Blueprint (`render.yaml`) o Web Service con runtime Python 3.14.
3. Construcción: `pip install -r requirements.txt`.
4. Inicio: `uvicorn main:app --host 0.0.0.0 --port $PORT`.
5. Health check: `/`. La ETL y los notebooks **no** se ejecutan durante la construcción: el catálogo procesado ya está versionado.
6. Comprobar la URL real con `python scripts/verificar_http.py --base-url https://final-practica-profesional.onrender.com`, abrir `/docs` sin sesión y guardar `docs/verificacion_publica.json`.
7. El servicio tiene **Auto-Deploy** activo: los cambios en `main` inician una nueva construcción. Verificar el estado **Live** y el commit correspondiente antes de dar la actualización por publicada. También está disponible **Manual Deploy → Deploy latest commit** si hace falta repetir un despliegue fallido.

El servicio utiliza el plan gratuito. Render informa que la instancia se suspende tras un período de inactividad y puede tardar 50 segundos o más en responder al reactivarse. Una demora inicial no implica que el endpoint esté roto. La evidencia pública proviene de peticiones HTTPS independientes de la sesión del navegador; no utiliza cookies ni autenticación de Render.

## 12. Optimización y recorrido de uso

Buscar una película que haya gustado, abrir su ficha con **Ver similares** y seleccionar **Ver mis 5 recomendaciones**. Cada sugerencia permite abrir otra ficha. El objetivo es descubrir qué ver; no reproduce contenido ni confirma disponibilidad actual en plataformas.

- La ficha usa el título ya recibido y muestra las recomendaciones de forma independiente, sin bloquear su apertura.
- El navegador reutiliza búsquedas y recomendaciones; conserva hasta 100 fichas públicas de TMDB durante 24 horas. No almacena credenciales. Las solicitudes simultáneas del mismo título se comparten y las miniaturas usan ancho 342 en lugar de 500.
- Se eliminaron las fuentes externas que bloqueaban la hoja de estilos. Las respuestas públicas usan encabezados de caché; los fallos de TMDB no se almacenan en la caché HTTP.
- La representación TF-IDF se prepara con `python scripts/preparar_modelo.py` después de regenerar el catálogo. Se valida su SHA-256 antes de cargarla; si el catálogo cambia, se recalcula. Una medición local en procesos nuevos pasó de 3,115 s y 252,6 MB a 1,325 s y 186,4 MB para cargar catálogo y representación. No es una medición de la carga completa de la web ni del arranque de Render.
- La búsqueda ignora espacios al comparar títulos: `toys tory` encuentra `Toy Story` y prioriza la coincidencia exacta.

El plan gratuito de Render puede suspender la instancia tras 15 minutos sin solicitudes y necesita aproximadamente un minuto para reactivarse. Estas optimizaciones reducen el trabajo de la aplicación, pero no eliminan esa suspensión: [documentación de Render](https://render.com/docs/free#spinning-down-on-idle).
