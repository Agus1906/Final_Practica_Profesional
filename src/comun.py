import unicodedata


def normalizar(texto: str) -> str:
    # Quita tildes para comparar búsquedas sin modificar el texto que se muestra.
    return "".join(
        caracter for caracter in unicodedata.normalize("NFKD", texto.strip().lower())
        if not unicodedata.combining(caracter)
    )
