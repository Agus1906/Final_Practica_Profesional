import unicodedata


def normalizar(texto: str) -> str:
    # Buscamos sin tildes, pero conservamos el título original para mostrarlo.
    return "".join(
        caracter for caracter in unicodedata.normalize("NFKD", texto.strip().lower())
        if not unicodedata.combining(caracter)
    )
