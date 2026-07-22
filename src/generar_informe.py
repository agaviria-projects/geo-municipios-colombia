from datetime import datetime
import math
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from src.identificar_municipio import (
    ESTADO_INVALIDA,
    ESTADO_LIMITE,
    ESTADO_OK,
    ESTADO_SIN_MUNICIPIO,
    cargar_cartografia_municipal,
    identificar_municipios,
)
from src.lector_excel import COLUMNAS_RESULTADO, leer_archivo_coordenadas


BASE_DIR = Path(__file__).resolve().parent.parent
CARPETA_CARTOGRAFIA = BASE_DIR / "data" / "limites_municipales"
CARPETA_SALIDA = BASE_DIR / "salida"
NOMBRE_SALIDA = "COORDENADAS_CON_MUNICIPIO.xlsx"


def generar_informe(ruta_archivo_entrada):
    """Ejecuta el proceso local completo y devuelve ruta y resumen."""

    CARPETA_CARTOGRAFIA.mkdir(parents=True, exist_ok=True)
    CARPETA_SALIDA.mkdir(parents=True, exist_ok=True)

    datos = leer_archivo_coordenadas(ruta_archivo_entrada)
    cartografia = cargar_cartografia_municipal(CARPETA_CARTOGRAFIA)
    resultados = identificar_municipios(
        datos.coordenadas,
        cartografia.municipios,
    )

    ruta_salida = CARPETA_SALIDA / NOMBRE_SALIDA
    ruta_temporal = CARPETA_SALIDA / f".{NOMBRE_SALIDA}.tmp.xlsx"

    try:
        _crear_excel_resultado(datos, resultados, ruta_temporal)
        ruta_temporal.replace(ruta_salida)
    except PermissionError as error:
        ruta_temporal.unlink(missing_ok=True)
        raise PermissionError(
            f"No fue posible guardar {NOMBRE_SALIDA}.\n\n"
            "Si el archivo está abierto en Excel, ciérralo e intenta nuevamente."
        ) from error
    except Exception:
        ruta_temporal.unlink(missing_ok=True)
        raise

    resumen = _construir_resumen(
        resultados,
        cartografia.ruta,
    )

    return ruta_salida, resumen


def _crear_excel_resultado(datos, resultados, ruta_salida):
    if len(resultados) != len(datos.filas):
        raise ValueError(
            "La cantidad de resultados no coincide con las filas del Excel."
        )

    libro = Workbook()
    hoja = libro.active
    hoja.title = "RESULTADO"
    hoja.sheet_view.showGridLines = False

    posicion_insercion = datos.indice_longitud + 1
    encabezados = (
        list(datos.encabezados[:posicion_insercion])
        + list(COLUMNAS_RESULTADO)
        + list(datos.encabezados[posicion_insercion:])
    )

    hoja.append([_valor_excel(valor) for valor in encabezados])

    for numero_fila, (fila, resultado) in enumerate(
        zip(datos.filas, resultados),
        start=2,
    ):
        valores = (
            list(fila[:posicion_insercion])
            + [resultado.get(columna) for columna in COLUMNAS_RESULTADO]
            + list(fila[posicion_insercion:])
        )
        hoja.append([_valor_excel(valor) for valor in valores])

        # Excel no serializa filas finales completamente vacías si no tienen
        # ningún estilo. Una alineación invisible permite conservar su posición.
        if all(valor is None for valor in valores):
            hoja.cell(numero_fila, 1).alignment = Alignment(
                vertical="bottom"
            )

    _aplicar_formato(
        hoja,
        encabezados,
        datos,
        resultados,
    )

    libro.calculation.fullCalcOnLoad = True
    libro.calculation.forceFullCalc = True
    libro.save(ruta_salida)


def _aplicar_formato(hoja, encabezados, datos, resultados):
    verde_oscuro = "166534"
    blanco = "FFFFFF"
    gris_borde = "CBD5E1"

    relleno_encabezado = PatternFill("solid", fgColor=verde_oscuro)
    fuente_encabezado = Font(
        name="Segoe UI",
        size=10,
        bold=True,
        color=blanco,
    )
    borde_fino = Border(
        bottom=Side(style="thin", color=gris_borde)
    )

    for celda in hoja[1]:
        celda.fill = relleno_encabezado
        celda.font = fuente_encabezado
        celda.alignment = Alignment(
            horizontal="center",
            vertical="center",
            wrap_text=True,
        )
        celda.border = borde_fino

    hoja.row_dimensions[1].height = 32
    hoja.freeze_panes = "A2"

    ultima_fila_datos = max(
        (
            indice + 2
            for indice, resultado in enumerate(resultados)
            if resultado.get("Estado") is not None
        ),
        default=1,
    )

    ultima_columna = get_column_letter(len(encabezados))
    hoja.auto_filter.ref = f"A1:{ultima_columna}{ultima_fila_datos}"

    indice_estado = encabezados.index("Estado") + 1
    estilos_estado = {
        ESTADO_OK: ("C6EFCE", "006100"),
        ESTADO_LIMITE: ("FFF2CC", "7F6000"),
        ESTADO_INVALIDA: ("FFC7CE", "9C0006"),
        ESTADO_SIN_MUNICIPIO: ("F4B183", "833C0C"),
    }

    for numero_fila, resultado in enumerate(resultados, start=2):
        estado = resultado.get("Estado")

        if estado is None:
            continue

        celda_estado = hoja.cell(numero_fila, indice_estado)
        color_fondo, color_texto = estilos_estado[estado]
        celda_estado.fill = PatternFill("solid", fgColor=color_fondo)
        celda_estado.font = Font(
            name="Segoe UI",
            size=10,
            bold=True,
            color=color_texto,
        )
        celda_estado.alignment = Alignment(
            horizontal="center",
            vertical="center",
            wrap_text=True,
        )

    _ajustar_anchos(hoja, encabezados)


def _ajustar_anchos(hoja, encabezados):
    anchos_especiales = {
        "WGS84 Latitude": 18,
        "WGS84 Longitude": 18,
        "Municipio": 24,
        "Código DANE": 14,
        "Departamento": 22,
        "Estado": 31,
    }

    for indice, encabezado in enumerate(encabezados, start=1):
        if encabezado in anchos_especiales:
            ancho = anchos_especiales[encabezado]
        else:
            valores = [encabezado]
            valores.extend(
                hoja.cell(fila, indice).value
                for fila in range(2, min(hoja.max_row, 250) + 1)
            )
            ancho = max(
                (_longitud_visible(valor) for valor in valores),
                default=0,
            ) + 2
            ancho = min(max(ancho, 10), 32)

        letra = get_column_letter(indice)
        hoja.column_dimensions[letra].width = ancho


def _valor_excel(valor):
    if valor is None:
        return None

    try:
        if pd.isna(valor):
            return None
    except (TypeError, ValueError):
        pass

    if isinstance(valor, str):
        return ILLEGAL_CHARACTERS_RE.sub("", valor)

    return valor


def _longitud_visible(valor):
    if valor is None:
        return 0

    if isinstance(valor, datetime):
        return 19

    if isinstance(valor, float) and math.isnan(valor):
        return 0

    return len(str(valor))


def _construir_resumen(resultados, ruta_cartografia):
    estados = [
        resultado.get("Estado")
        for resultado in resultados
        if resultado.get("Estado") is not None
    ]

    return {
        "total": len(estados),
        "identificados": sum(
            estado in {ESTADO_OK, ESTADO_LIMITE}
            for estado in estados
        ),
        "limites": estados.count(ESTADO_LIMITE),
        "invalidos": estados.count(ESTADO_INVALIDA),
        "sin_identificar": estados.count(ESTADO_SIN_MUNICIPIO),
        "cartografia": ruta_cartografia.name,
        "fecha": datetime.now().strftime("%d/%m/%Y %H:%M:%S"),
    }
