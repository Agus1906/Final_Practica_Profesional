import unicodedata


def normalizar(texto: str) -> str:
    # Descompone caracteres con NFKD y elimina marcas de acento para comparar textos sin distinguir tildes ni mayúsculas.
    # Buscamos sin tildes, pero conservamos el título original para mostrarlo.
    return "".join(
        caracter for caracter in unicodedata.normalize("NFKD", texto.strip().lower())
        if not unicodedata.combining(caracter)
    )
