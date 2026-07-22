"""Prueba manual con una coordenada conocida del centro de Envigado."""

from pathlib import Path
import sys

import pandas as pd

from src.identificar_municipio import (
    ESTADO_OK,
    cargar_cartografia_municipal,
    identificar_municipios,
)


BASE_DIR = Path(__file__).resolve().parent
CARPETA_CARTOGRAFIA = BASE_DIR / "data" / "limites_municipales"

LATITUD_PRUEBA = 6.12696387
LONGITUD_PRUEBA = -75.53495962
MUNICIPIO_ESPERADO = ""


def main():
    cartografia = cargar_cartografia_municipal(CARPETA_CARTOGRAFIA)
    coordenadas = pd.DataFrame(
        [
            {
                "_indice_fila": 0,
                "_es_registro": True,
                "latitud": LATITUD_PRUEBA,
                "longitud": LONGITUD_PRUEBA,
            }
        ]
    )

    resultado = identificar_municipios(
        coordenadas,
        cartografia.municipios,
    )[0]

    municipio = (resultado["Municipio"] or "").upper()
    correcto = (
        MUNICIPIO_ESPERADO in municipio
        and resultado["Estado"] == ESTADO_OK
    )

    print(f"Cartografía: {cartografia.ruta.name}")
    print(f"Coordenada: {LATITUD_PRUEBA}, {LONGITUD_PRUEBA}")
    print(f"Municipio obtenido: {resultado['Municipio']}")
    print(f"Código DANE: {resultado['Código DANE']}")
    print(f"Departamento: {resultado['Departamento']}")
    print(f"Estado: {resultado['Estado']}")

    if not correcto:
        print(
            "PRUEBA FALLIDA: la coordenada no fue clasificada "
            f"como {MUNICIPIO_ESPERADO} con estado OK."
        )
        return 1

    print("PRUEBA CORRECTA")
    return 0


if __name__ == "__main__":
    sys.exit(main())

