# Evidencia de funcionamiento local

Respuestas reales obtenidas con FastAPI TestClient y el catálogo procesado. La verificación HTTP sobre Uvicorn se registra por separado. Los tiempos varían por equipo.

## GET `/cantidad_filmaciones_mes/enero`

HTTP 200

```json
{
  "mensaje": "1025 cantidad de títulos fueron incorporados al catálogo en el mes de enero",
  "mes": "enero",
  "cantidad": 1025,
  "excluidos_sin_fecha": 9554
}
```

## GET `/cantidad_filmaciones_dia/mi%C3%A9rcoles`

HTTP 200

```json
{
  "mensaje": "1838 cantidad de títulos fueron incorporados al catálogo en los días miercoles",
  "dia": "miercoles",
  "cantidad": 1838,
  "excluidos_sin_fecha": 9554
}
```

## GET `/score_titulo/Toy%20Story`

HTTP 200

```json
{
  "mensaje": "El título Toy Story (plataforma disney_plus) fue estrenado en el año 1995 con un score promedio de 3.5263",
  "resultados": [
    {
      "id": "ds1378",
      "titulo": "Toy Story",
      "anio": 1995,
      "plataforma": "disney_plus",
      "score": 3.5263,
      "mensaje": "El título Toy Story (plataforma disney_plus) fue estrenado en el año 1995 con un score promedio de 3.5263"
    }
  ],
  "interpretacion": "Promedio descriptivo, no evidencia de calidad ni preferencia personalizada. Ver análisis de variabilidad en el EDA."
}
```

## GET `/votos_titulo/The%20Great%20British%20Baking%20Show`

HTTP 200

```json
{
  "mensaje": "El título The Great British Baking Show fue estrenado en el año 2021. El mismo cuenta con un total de 103 valoraciones, con un promedio de 3.6408",
  "resultados": [
    {
      "id": "ns9",
      "titulo": "The Great British Baking Show",
      "anio": 2021,
      "plataforma": "netflix",
      "cantidad_valoraciones": 103,
      "promedio": 3.6408,
      "mensaje": "El título The Great British Baking Show fue estrenado en el año 2021. El mismo cuenta con un total de 103 valoraciones, con un promedio de 3.6408"
    }
  ],
  "umbral": 100,
  "interpretacion": "Promedio descriptivo, no evidencia de calidad ni preferencia personalizada. Ver análisis de variabilidad en el EDA."
}
```

## GET `/get_actor/Tim%20Allen`

HTTP 200

```json
{
  "mensaje": "El actor Tim Allen ha participado en 20 títulos, con un score promedio de 3.5322 por título",
  "actor": "Tim Allen",
  "cantidad_titulos": 20,
  "score_promedio": 3.5322,
  "titulos_con_valoraciones": 20,
  "cobertura": "Solo participaciones registradas en cast. Hulu casi no registra elenco; los faltantes no implican ausencia de participación."
}
```

## GET `/get_director/John%20Cherry`

HTTP 200

```json
{
  "mensaje": "El director John Cherry ha dirigido 1 títulos, con un score promedio de 3.5963",
  "director": "John Cherry",
  "score_promedio": 3.5963,
  "titulos_con_valoraciones": 1,
  "titulos": [
    {
      "id": "ds2",
      "titulo": "Ernest Saves Christmas",
      "anio": 1988,
      "plataforma": "disney_plus",
      "tipo": "Movie",
      "duracion": 91,
      "unidad_duracion": "minutos",
      "score": 3.5963
    }
  ]
}
```

## GET `/recomendacion/Toy%20Story`

HTTP 200

```json
{
  "mensaje": "Cinco títulos similares para cada coincidencia de Toy Story",
  "resultados": [
    {
      "id": "ds1378",
      "titulo": "Toy Story",
      "anio": 1995,
      "plataforma": "disney_plus",
      "recomendaciones": [
        "Toy Story 3",
        "Toy Story 2",
        "Up",
        "Toy Story Toons: Small Fry",
        "Series before 1C onboarding - 2"
      ],
      "similitudes": [
        0.576119,
        0.542779,
        0.32916,
        0.260732,
        0.249669
      ]
    }
  ]
}
```

## GET `/votos_titulo/Toy%20Story`

HTTP 200

```json
{
  "mensaje": "El título Toy Story no cumple el mínimo de 100 valoraciones",
  "resultados": [
    {
      "id": "ds1378",
      "titulo": "Toy Story",
      "anio": 1995,
      "plataforma": "disney_plus",
      "mensaje": "El título Toy Story no cumple el mínimo de 100 valoraciones"
    }
  ],
  "umbral": 100,
  "interpretacion": "Promedio descriptivo, no evidencia de calidad ni preferencia personalizada. Ver análisis de variabilidad en el EDA."
}
```

## GET `/score_titulo/titulo_inexistente_999`

HTTP 404

```json
{
  "detail": "No se encontró el título: titulo_inexistente_999"
}
```

## GET `/cantidad_filmaciones_dia/32`

HTTP 422

```json
{
  "detail": "Día inválido: use un día de la semana en español"
}
```