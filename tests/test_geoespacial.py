import unittest

import geopandas as gpd
import pandas as pd
from shapely.geometry import box

from src.identificar_municipio import (
    ESTADO_INVALIDA,
    ESTADO_LIMITE,
    ESTADO_OK,
    ESTADO_SIN_MUNICIPIO,
    identificar_municipios,
)


class PruebaCruceGeoespacial(unittest.TestCase):
    def setUp(self):
        self.municipios = gpd.GeoDataFrame(
            {
                "Municipio": ["ALFA", "BETA"],
                "Código DANE": ["00001", "00002"],
                "Departamento": ["PRUEBA", "PRUEBA"],
            },
            geometry=[box(0, 0, 1, 1), box(1, 0, 2, 1)],
            crs="EPSG:4326",
        )

    def test_estados_y_orden(self):
        coordenadas = pd.DataFrame(
            [
                {"_indice_fila": 0, "_es_registro": True, "latitud": 0.5, "longitud": 0.5},
                {"_indice_fila": 1, "_es_registro": True, "latitud": 0.5, "longitud": 1.0},
                {"_indice_fila": 2, "_es_registro": True, "latitud": 100.0, "longitud": 0.0},
                {"_indice_fila": 3, "_es_registro": True, "latitud": 5.0, "longitud": 5.0},
                {"_indice_fila": 4, "_es_registro": False, "latitud": None, "longitud": None},
            ]
        )

        resultados = identificar_municipios(
            coordenadas,
            self.municipios,
        )

        self.assertEqual(resultados[0]["Municipio"], "ALFA")
        self.assertEqual(resultados[0]["Estado"], ESTADO_OK)
        self.assertEqual(resultados[1]["Estado"], ESTADO_LIMITE)
        self.assertIn("ALFA", resultados[1]["Municipio"])
        self.assertIn("BETA", resultados[1]["Municipio"])
        self.assertEqual(resultados[2]["Estado"], ESTADO_INVALIDA)
        self.assertEqual(resultados[3]["Estado"], ESTADO_SIN_MUNICIPIO)
        self.assertIsNone(resultados[4]["Estado"])


if __name__ == "__main__":
    unittest.main()

