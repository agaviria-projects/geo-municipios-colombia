from dataclasses import dataclass
import math
from pathlib import Path
import re
import unicodedata

import geopandas as gpd
import pandas as pd
from pyproj import CRS
from shapely import make_valid
from shapely.geometry import Point


ESTADO_OK = "OK"
ESTADO_LIMITE = "CERCA DEL LÍMITE MUNICIPAL"
ESTADO_INVALIDA = "COORDENADA INVÁLIDA"
ESTADO_SIN_MUNICIPIO = "SIN MUNICIPIO IDENTIFICADO"

NOMBRES_PREFERIDOS = (
    "municipios_colombia.geojson",
    "municipios_dane_2024.geojson",
    "municipios_colombia.shp",
    "municipios_dane_2024.shp",
)

CANDIDATOS_MUNICIPIO = (
    "MPIO_CNMBR",
    "MPIO_NOMBRE",
    "NOMBRE_MPIO",
    "NOM_MPIO",
    "MUNICIPIO",
    "NOMBRE_MUNICIPIO",
)

CANDIDATOS_CODIGO = (
    "MPIO_CDPMP",
    "MPIO_CCDGO",
    "CODIGO_DANE",
    "COD_DANE",
    "CODIGO_MUNICIPIO",
    "COD_MPIO",
    "DIVIPOLA",
)

CANDIDATOS_DEPARTAMENTO = (
    "DPTO_CNMBR",
    "DPTO_NOMBRE",
    "NOMBRE_DPTO",
    "NOM_DPTO",
    "DEPARTAMENTO",
    "NOMBRE_DEPARTAMENTO",
)


@dataclass
class CartografiaMunicipal:
    ruta: Path
    municipios: gpd.GeoDataFrame


def cargar_cartografia_municipal(carpeta_cartografia):
    """
    Busca y valida cartografía local. No realiza ninguna descarga.

    Se aceptan GeoJSON y Shapefile. Si hay varios archivos, se da prioridad a
    los nombres documentados y se usa el primer candidato completamente válido.
    """

    carpeta = Path(carpeta_cartografia)
    carpeta.mkdir(parents=True, exist_ok=True)

    candidatos = sorted(
        (
            ruta
            for ruta in carpeta.rglob("*")
            if ruta.is_file() and ruta.suffix.lower() in {".geojson", ".json", ".shp"}
        ),
        key=_prioridad_cartografia,
    )

    if not candidatos:
        raise FileNotFoundError(_mensaje_cartografia_faltante(carpeta))

    errores = []

    for ruta in candidatos:
        try:
            municipios = validar_y_preparar_cartografia(ruta)
            return CartografiaMunicipal(
                ruta=ruta,
                municipios=municipios,
            )
        except (OSError, ValueError) as error:
            errores.append(f"{ruta.name}: {error}")

    detalle = "\n".join(f"- {error}" for error in errores[:8])
    raise ValueError(
        "Se encontraron archivos de cartografía, pero ninguno es válido.\n\n"
        f"Detalle:\n{detalle}\n\n"
        "Reemplázalos por un GeoJSON municipal válido o por un Shapefile "
        "completo con .shp, .shx, .dbf y .prj."
    )


def validar_y_preparar_cartografia(ruta_cartografia):
    """Valida geometrías, CRS y atributos municipales obligatorios."""

    ruta = Path(ruta_cartografia)

    if ruta.suffix.lower() == ".shp":
        _validar_componentes_shapefile(ruta)

    try:
        municipios = gpd.read_file(ruta)
    except Exception as error:
        raise ValueError(
            "no se pudo leer como cartografía geoespacial"
        ) from error

    if municipios.empty:
        raise ValueError("el archivo no contiene entidades")

    if "geometry" not in municipios.columns:
        raise ValueError("el archivo no contiene una columna de geometría")

    if municipios.geometry.isna().any():
        cantidad = int(municipios.geometry.isna().sum())
        raise ValueError(
            f"contiene {cantidad} geometría(s) null"
        )

    if municipios.geometry.is_empty.any():
        cantidad = int(municipios.geometry.is_empty.sum())
        raise ValueError(
            f"contiene {cantidad} geometría(s) vacía(s)"
        )

    tipos_no_admitidos = sorted(
        set(municipios.geometry.geom_type) - {"Polygon", "MultiPolygon"}
    )

    if tipos_no_admitidos:
        raise ValueError(
            "contiene geometrías no admitidas: "
            + ", ".join(tipos_no_admitidos)
        )

    if municipios.crs is None:
        raise ValueError(
            "el CRS no está definido; no se puede asumir EPSG:4326"
        )

    try:
        CRS.from_user_input(municipios.crs)
    except Exception as error:
        raise ValueError("el CRS no es reconocido") from error

    if not municipios.geometry.is_valid.all():
        municipios = municipios.copy()
        municipios.geometry = municipios.geometry.map(make_valid)

        if municipios.geometry.isna().any() or municipios.geometry.is_empty.any():
            raise ValueError(
                "las geometrías inválidas no pudieron repararse"
            )

        tipos_reparados = sorted(
            set(municipios.geometry.geom_type) - {"Polygon", "MultiPolygon"}
        )

        if tipos_reparados or not municipios.geometry.is_valid.all():
            raise ValueError(
                "las geometrías inválidas no pudieron repararse como "
                "Polygon o MultiPolygon"
            )

    columna_municipio = _buscar_columna(
        municipios.columns,
        CANDIDATOS_MUNICIPIO,
    )
    columna_codigo = _buscar_columna(
        municipios.columns,
        CANDIDATOS_CODIGO,
    )
    columna_departamento = _buscar_columna(
        municipios.columns,
        CANDIDATOS_DEPARTAMENTO,
    )

    faltantes = []
    if columna_municipio is None:
        faltantes.append("nombre del municipio")
    if columna_codigo is None:
        faltantes.append("código DANE")
    if columna_departamento is None:
        faltantes.append("departamento")

    if faltantes:
        raise ValueError(
            "faltan atributos obligatorios: " + ", ".join(faltantes)
        )

    municipios = municipios.rename(
        columns={
            columna_municipio: "Municipio",
            columna_codigo: "Código DANE",
            columna_departamento: "Departamento",
        }
    )

    municipios["Municipio"] = municipios["Municipio"].map(_texto_limpio)
    municipios["Departamento"] = municipios["Departamento"].map(_texto_limpio)
    municipios["Código DANE"] = municipios["Código DANE"].map(
        _normalizar_codigo_dane
    )

    for columna in ("Municipio", "Código DANE", "Departamento"):
        if municipios[columna].isna().any():
            cantidad = int(municipios[columna].isna().sum())
            raise ValueError(
                f"el atributo {columna} tiene {cantidad} valor(es) vacío(s)"
            )

    try:
        municipios = municipios.to_crs("EPSG:4326")
    except Exception as error:
        raise ValueError(
            "no fue posible convertir la cartografía a EPSG:4326"
        ) from error

    if not municipios.geometry.is_valid.all():
        raise ValueError(
            "la cartografía quedó con geometrías inválidas después de convertir el CRS"
        )

    return municipios[
        [
            "Municipio",
            "Código DANE",
            "Departamento",
            "geometry",
        ]
    ].reset_index(drop=True)


def identificar_municipios(coordenadas, municipios):
    """
    Clasifica cada fila sin ordenar ni eliminar registros.

    Un punto que intersecta un borde, pero no está estrictamente dentro del
    polígono, se marca como ``CERCA DEL LÍMITE MUNICIPAL``. También se usa ese
    estado cuando el punto intersecta más de un municipio.
    """

    columnas_requeridas = {
        "_indice_fila",
        "_es_registro",
        "latitud",
        "longitud",
    }

    if not columnas_requeridas.issubset(coordenadas.columns):
        raise ValueError(
            "La tabla interna de coordenadas está incompleta."
        )

    resultados = [
        {
            "Municipio": None,
            "Código DANE": None,
            "Departamento": None,
            "Estado": None,
        }
        for _ in range(len(coordenadas))
    ]

    indice_espacial = municipios.sindex
    cache = {}

    columnas_iteracion = [
        "_indice_fila",
        "_es_registro",
        "latitud",
        "longitud",
    ]

    for indice_fila, es_registro, latitud, longitud in coordenadas[
        columnas_iteracion
    ].itertuples(index=False, name=None):
        indice_fila = int(indice_fila)
        es_registro = bool(es_registro)

        if not es_registro:
            continue

        if not _coordenada_valida(latitud, longitud):
            resultados[indice_fila]["Estado"] = ESTADO_INVALIDA
            continue

        clave = (float(latitud), float(longitud))

        if clave not in cache:
            cache[clave] = _identificar_punto(
                latitud=clave[0],
                longitud=clave[1],
                municipios=municipios,
                indice_espacial=indice_espacial,
            )

        resultados[indice_fila] = cache[clave].copy()

    return resultados


def _identificar_punto(latitud, longitud, municipios, indice_espacial):
    punto = Point(longitud, latitud)
    posiciones = indice_espacial.query(
        punto,
        predicate="intersects",
    )

    if len(posiciones) == 0:
        return {
            "Municipio": None,
            "Código DANE": None,
            "Departamento": None,
            "Estado": ESTADO_SIN_MUNICIPIO,
        }

    encontrados = municipios.iloc[list(map(int, posiciones))]
    esta_en_limite = (
        len(encontrados) > 1
        or not all(punto.within(geometria) for geometria in encontrados.geometry)
    )

    return {
        "Municipio": _unir_valores(encontrados["Municipio"]),
        "Código DANE": _unir_valores(encontrados["Código DANE"]),
        "Departamento": _unir_valores(encontrados["Departamento"]),
        "Estado": ESTADO_LIMITE if esta_en_limite else ESTADO_OK,
    }


def _coordenada_valida(latitud, longitud):
    try:
        latitud = float(latitud)
        longitud = float(longitud)
    except (TypeError, ValueError):
        return False

    return (
        math.isfinite(latitud)
        and math.isfinite(longitud)
        and -90 <= latitud <= 90
        and -180 <= longitud <= 180
    )


def _validar_componentes_shapefile(ruta_shp):
    archivos = {
        (archivo.stem.casefold(), archivo.suffix.casefold())
        for archivo in ruta_shp.parent.iterdir()
        if archivo.is_file()
    }

    faltantes = [
        extension
        for extension in (".shp", ".shx", ".dbf", ".prj")
        if (ruta_shp.stem.casefold(), extension) not in archivos
    ]

    if faltantes:
        raise ValueError(
            "el Shapefile está incompleto; faltan: " + ", ".join(faltantes)
        )


def _buscar_columna(columnas, candidatos):
    equivalencias = {
        _normalizar_nombre_columna(columna): columna
        for columna in columnas
    }

    for candidato in candidatos:
        encontrado = equivalencias.get(
            _normalizar_nombre_columna(candidato)
        )
        if encontrado is not None:
            return encontrado

    return None


def _normalizar_nombre_columna(nombre):
    texto = unicodedata.normalize("NFKD", str(nombre).strip().upper())
    texto = "".join(
        caracter
        for caracter in texto
        if not unicodedata.combining(caracter)
    )
    return re.sub(r"[^A-Z0-9]+", "_", texto).strip("_")


def _texto_limpio(valor):
    if pd.isna(valor):
        return None

    texto = str(valor).strip()
    return texto or None


def _normalizar_codigo_dane(valor):
    if pd.isna(valor):
        return None

    if isinstance(valor, float) and valor.is_integer():
        texto = str(int(valor))
    else:
        texto = str(valor).strip()
        texto = re.sub(r"\.0$", "", texto)

    if not texto:
        return None

    return texto.zfill(5) if texto.isdigit() else texto


def _unir_valores(serie):
    valores = sorted(
        {
            str(valor).strip()
            for valor in serie
            if not pd.isna(valor) and str(valor).strip()
        }
    )
    return " / ".join(valores) if valores else None


def _prioridad_cartografia(ruta):
    nombre = ruta.name.casefold()
    preferidos = {
        nombre_preferido: indice
        for indice, nombre_preferido in enumerate(NOMBRES_PREFERIDOS)
    }

    if nombre in preferidos:
        return 0, preferidos[nombre], nombre

    if "colombia" in nombre or "nacional" in nombre:
        return 1, 0 if ruta.suffix.lower() in {".geojson", ".json"} else 1, nombre

    return 2, 0 if ruta.suffix.lower() in {".geojson", ".json"} else 1, nombre


def _mensaje_cartografia_faltante(carpeta):
    return (
        "No se encontró cartografía municipal local.\n\n"
        "Copia en esta carpeta uno de los siguientes formatos:\n"
        f"{carpeta}\n\n"
        "Opción recomendada:\n"
        "- municipios_colombia.geojson\n\n"
        "Opción Shapefile, con todos estos archivos juntos:\n"
        "- municipios_colombia.shp\n"
        "- municipios_colombia.shx\n"
        "- municipios_colombia.dbf\n"
        "- municipios_colombia.prj\n"
        "- municipios_colombia.cpg (opcional)\n\n"
        "No se realizó ninguna descarga ni se generó un informe incompleto."
    )
