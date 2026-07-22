# Coordenadas a municipios de Colombia

La aplicación procesa el Excel y la cartografía únicamente en el equipo local.
No consulta el DANE ni envía coordenadas a servicios externos.

## Estructura exacta

```text
coordenadas_municipios/
├── app.py
├── prueba_coordenada.py
├── requirements.txt
├── INSTRUCCIONES.md
├── entrada/
│   └── COLOQUE_AQUI_EL_EXCEL.txt
├── data/
│   └── limites_municipales/
│       └── LEEME_CARTOGRAFIA.txt
├── salida/
├── src/
│   ├── __init__.py
│   ├── generar_informe.py
│   ├── identificar_municipio.py
│   └── lector_excel.py
└── tests/
    └── test_geoespacial.py
```

## Cartografía local obligatoria

La ubicación recomendada es:

```text
data/limites_municipales/municipios_colombia.geojson
```

También se acepta un Shapefile. Sus componentes deben estar juntos:

```text
data/limites_municipales/municipios_colombia.shp
data/limites_municipales/municipios_colombia.shx
data/limites_municipales/municipios_colombia.dbf
data/limites_municipales/municipios_colombia.prj
data/limites_municipales/municipios_colombia.cpg   (opcional)
```

El nombre recomendado facilita reconocer el archivo, pero el programa también
busca otros `.geojson`, `.json` o `.shp` dentro de esa carpeta. La capa debe
contener municipios de Colombia y los atributos de municipio, código DANE y
departamento. Para cartografía DANE se reconocen, entre otros:

```text
MPIO_CNMBR
MPIO_CDPMP
DPTO_CNMBR
```

El archivo se rechaza si está vacío, tiene geometrías `null` o vacías, contiene
tipos distintos de `Polygon`/`MultiPolygon`, no declara un CRS reconocible o no
incluye los atributos obligatorios. Si el CRS es válido pero diferente, se
convierte localmente a `EPSG:4326`.

## Instalación en Windows

Abre una consola dentro de la carpeta `coordenadas_municipios` y ejecuta:

```bat
py -m venv venv
venv\Scripts\activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

## Validar las importaciones

Con el entorno virtual activado:

```bat
python -c "import pandas, geopandas, shapely, pyproj, pyogrio, openpyxl, xlrd; print('IMPORTACIONES CORRECTAS')"
python -m py_compile app.py src\lector_excel.py src\identificar_municipio.py src\generar_informe.py prueba_coordenada.py
```

## Prueba geoespacial automática

La prueba utiliza dos polígonos pequeños creados localmente y comprueba los
cuatro estados, incluida una coordenada exactamente sobre una frontera:

```bat
python -m unittest discover -s tests -v
```

## Prueba con una coordenada conocida

Después de copiar la cartografía oficial, ejecuta:

```bat
py prueba_coordenada.py
```

La prueba usa la coordenada `6.1706, -75.5875`, ubicada en el área urbana de
Envigado, y debe terminar mostrando:

```text
Municipio obtenido: ENVIGADO
Estado: OK
PRUEBA CORRECTA
```

La capitalización puede depender de la capa, pero la comparación de la prueba
no distingue mayúsculas y minúsculas.

## Ejecutar la aplicación

1. Copia la cartografía en `data/limites_municipales/`.
2. Opcionalmente copia `PRY22.xls` u otro Excel en `entrada/`. También puedes
   seleccionarlo desde cualquier carpeta con el botón de la aplicación.
3. Activa el entorno virtual.
4. Ejecuta:

```bat
py app.py
```

5. Selecciona el Excel y pulsa **Generar informe de municipios**.

El resultado se guarda en:

```text
salida/COORDENADAS_CON_MUNICIPIO.xlsx
```

Las columnas `Municipio`, `Código DANE`, `Departamento` y `Estado` se insertan
inmediatamente después de `WGS84 Longitude`. Se mantienen las columnas, los
valores y el orden de las filas del archivo original. Las filas totalmente
vacías se conservan vacías y no se cuentan como registros.

## Diagnóstico de PRY22.xls

- Hoja: `TTR6271`.
- 60 columnas originales.
- 683 registros con coordenadas numéricas válidas.
- Coordenadas en las columnas B y C.
- 37 columnas tienen encabezado y ningún dato, por lo que son columnas reales y
  se conservan.
- Existen dos filas completamente vacías y formateadas al final; se preservan
  sin asignarles el estado `COORDENADA INVÁLIDA`.
- No hay coordenadas duplicadas entre los 683 registros.

