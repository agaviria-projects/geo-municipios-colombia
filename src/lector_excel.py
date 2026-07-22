from dataclasses import dataclass
from datetime import datetime
import math
from numbers import Real
from pathlib import Path

import openpyxl
import pandas as pd
import xlrd


COLUMNA_LATITUD = "WGS84 Latitude"
COLUMNA_LONGITUD = "WGS84 Longitude"
COLUMNAS_RESULTADO = (
    "Municipio",
    "Código DANE",
    "Departamento",
    "Estado",
)


@dataclass
class ArchivoCoordenadas:
    """Contenido del Excel y coordenadas normalizadas para el cruce."""

    ruta: Path
    nombre_hoja: str
    encabezados: list
    filas: list[list]
    indice_latitud: int
    indice_longitud: int
    coordenadas: pd.DataFrame

    @property
    def total_registros(self):
        return int(self.coordenadas["_es_registro"].sum())


def leer_archivo_coordenadas(ruta_archivo):
    """
    Lee .xls o .xlsx conservando columnas, valores, orden y filas vacías.

    Las coordenadas originales nunca se reemplazan. La conversión numérica se
    almacena únicamente en ``coordenadas`` para el procesamiento geoespacial.
    """

    ruta = Path(ruta_archivo).resolve()

    if not ruta.exists():
        raise FileNotFoundError(
            f"No se encontró el archivo seleccionado:\n{ruta}"
        )

    extension = ruta.suffix.lower()

    if extension == ".xls":
        nombre_hoja, encabezados, filas = _leer_xls(ruta)
    elif extension == ".xlsx":
        nombre_hoja, encabezados, filas = _leer_xlsx(ruta)
    else:
        raise ValueError(
            "El archivo seleccionado debe tener extensión .xls o .xlsx."
        )

    indice_latitud, indice_longitud = _validar_encabezados(encabezados)

    coordenadas = _construir_coordenadas(
        filas,
        indice_latitud,
        indice_longitud,
    )

    if not coordenadas["_es_registro"].any():
        raise ValueError(
            "La hoja que contiene las coordenadas no tiene registros."
        )

    return ArchivoCoordenadas(
        ruta=ruta,
        nombre_hoja=nombre_hoja,
        encabezados=encabezados,
        filas=filas,
        indice_latitud=indice_latitud,
        indice_longitud=indice_longitud,
        coordenadas=coordenadas,
    )


def convertir_coordenada(valor):
    """Convierte una copia del valor a número sin modificar el original."""

    if valor is None or isinstance(valor, bool):
        return None

    if isinstance(valor, Real):
        numero = float(valor)
        return numero if math.isfinite(numero) else None

    texto = str(valor).replace("\u00a0", " ").strip().replace(" ", "")

    if not texto:
        return None

    if "," in texto and "." in texto:
        if texto.rfind(",") > texto.rfind("."):
            texto = texto.replace(".", "").replace(",", ".")
        else:
            texto = texto.replace(",", "")
    else:
        texto = texto.replace(",", ".")

    try:
        numero = float(texto)
    except (TypeError, ValueError):
        return None

    return numero if math.isfinite(numero) else None


def _leer_xls(ruta):
    try:
        libro = xlrd.open_workbook(
            str(ruta),
            formatting_info=True,
        )
    except Exception as error:
        raise ValueError(
            "No fue posible abrir el archivo .xls. Verifica que no esté "
            "dañado y que sea un libro de Excel válido."
        ) from error

    for hoja in libro.sheets():
        if hoja.nrows == 0 or hoja.ncols == 0:
            continue

        encabezados = [
            _valor_xlrd(hoja.cell(0, columna), libro.datemode)
            for columna in range(hoja.ncols)
        ]

        if _contiene_columnas_coordenadas(encabezados):
            filas = [
                [
                    _valor_xlrd(hoja.cell(fila, columna), libro.datemode)
                    for columna in range(hoja.ncols)
                ]
                for fila in range(1, hoja.nrows)
            ]
            return hoja.name, encabezados, filas

    raise ValueError(_mensaje_columnas_no_encontradas())


def _leer_xlsx(ruta):
    try:
        libro = openpyxl.load_workbook(
            ruta,
            data_only=False,
            read_only=False,
        )
    except Exception as error:
        raise ValueError(
            "No fue posible abrir el archivo .xlsx. Verifica que no esté "
            "dañado y que sea un libro de Excel válido."
        ) from error

    try:
        for hoja in libro.worksheets:
            if hoja.max_row < 1 or hoja.max_column < 1:
                continue

            encabezados = [
                hoja.cell(1, columna).value
                for columna in range(1, hoja.max_column + 1)
            ]

            if _contiene_columnas_coordenadas(encabezados):
                filas = [
                    [
                        hoja.cell(fila, columna).value
                        for columna in range(1, hoja.max_column + 1)
                    ]
                    for fila in range(2, hoja.max_row + 1)
                ]
                return hoja.title, encabezados, filas
    finally:
        libro.close()

    raise ValueError(_mensaje_columnas_no_encontradas())


def _valor_xlrd(celda, datemode):
    if celda.ctype in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK):
        return None

    if celda.ctype == xlrd.XL_CELL_DATE:
        try:
            fecha = xlrd.xldate_as_datetime(celda.value, datemode)
            return fecha.time() if 0 <= celda.value < 1 else fecha
        except (OverflowError, ValueError):
            return celda.value

    if celda.ctype == xlrd.XL_CELL_BOOLEAN:
        return bool(celda.value)

    if celda.ctype == xlrd.XL_CELL_ERROR:
        return xlrd.error_text_from_code.get(
            int(celda.value),
            "#ERROR!",
        )

    return celda.value


def _construir_coordenadas(filas, indice_latitud, indice_longitud):
    registros = []

    for indice_fila, fila in enumerate(filas):
        es_registro = any(_tiene_contenido(valor) for valor in fila)

        registros.append(
            {
                "_indice_fila": indice_fila,
                "_es_registro": es_registro,
                "latitud": convertir_coordenada(fila[indice_latitud]),
                "longitud": convertir_coordenada(fila[indice_longitud]),
            }
        )

    return pd.DataFrame.from_records(
        registros,
        columns=(
            "_indice_fila",
            "_es_registro",
            "latitud",
            "longitud",
        ),
    )


def _validar_encabezados(encabezados):
    normalizados = [_normalizar_encabezado(valor) for valor in encabezados]
    latitud = _normalizar_encabezado(COLUMNA_LATITUD)
    longitud = _normalizar_encabezado(COLUMNA_LONGITUD)

    posiciones_latitud = [
        indice for indice, valor in enumerate(normalizados) if valor == latitud
    ]
    posiciones_longitud = [
        indice for indice, valor in enumerate(normalizados) if valor == longitud
    ]

    if len(posiciones_latitud) != 1 or len(posiciones_longitud) != 1:
        raise ValueError(
            "Cada columna de coordenadas debe existir exactamente una vez:\n"
            f"- {COLUMNA_LATITUD}\n"
            f"- {COLUMNA_LONGITUD}"
        )

    columnas_existentes = {
        valor for valor in normalizados if valor
    }
    repetidas_resultado = [
        nombre
        for nombre in COLUMNAS_RESULTADO
        if _normalizar_encabezado(nombre) in columnas_existentes
    ]

    if repetidas_resultado:
        raise ValueError(
            "El archivo ya contiene columnas de resultado: "
            + ", ".join(repetidas_resultado)
            + ". Selecciona el archivo original, no un informe ya procesado."
        )

    return posiciones_latitud[0], posiciones_longitud[0]


def _contiene_columnas_coordenadas(encabezados):
    normalizados = {_normalizar_encabezado(valor) for valor in encabezados}
    return {
        _normalizar_encabezado(COLUMNA_LATITUD),
        _normalizar_encabezado(COLUMNA_LONGITUD),
    }.issubset(normalizados)


def _normalizar_encabezado(valor):
    return "" if valor is None else str(valor).strip().casefold()


def _tiene_contenido(valor):
    if valor is None:
        return False

    if isinstance(valor, str):
        return bool(valor.strip())

    if isinstance(valor, float) and math.isnan(valor):
        return False

    if isinstance(valor, datetime):
        return True

    return True


def _mensaje_columnas_no_encontradas():
    return (
        "No se encontró una hoja cuya primera fila contenga las columnas:\n"
        f"- {COLUMNA_LATITUD}\n"
        f"- {COLUMNA_LONGITUD}"
    )
