"""Pruebas del extractor con archivos sintéticos (no requieren data/raw)."""
from io import BytesIO
import unittest

from openpyxl import Workbook

from src.extract.Extractor import Extractor
from src.rutas import DATA_RAW


def tabulado_xlsx() -> bytes:
    """Imita un tabulado INEC: títulos, encabezado en 3 filas y nota al pie."""
    libro = Workbook()
    hoja = libro.active
    hoja.title = "3.1"
    hoja["B2"], hoja["C2"] = "Tabla N°:", "3.1"
    hoja.append([])
    hoja.append([None, "Código Provincia", "Provincia", "Código Cantón", "Cantón", "Estimaciones"])
    hoja.append([None, None, None, None, None, 2010, None, 2011])
    hoja.append([None, None, None, None, None, "Hombre", "Mujer", "Hombre", "Mujer"])
    hoja.append([None, "11", "Loja", "1101", "Loja", 100, 110.0, 101, 111])
    hoja.append([None, 11, "Loja", "1102", "Calvas", 20, 21, 22, 23])
    hoja.append([])
    hoja.append([None, "Nota: valores al 30 de junio."])
    libro.create_sheet("Índice")
    salida = BytesIO()
    libro.save(salida)
    return salida.getvalue()


class PruebasExtractor(unittest.TestCase):
    def setUp(self):
        self.e = Extractor()

    def test_csv_con_barra_vertical(self):
        filas = self.e.leer_contenido("RUC|CANTON\n1100000000001|LOJA\n".encode(), "a.csv")
        self.assertEqual(filas, [{"RUC": "1100000000001", "CANTON": "LOJA"}])

    def test_excel_tabulado(self):
        filas = self.e.leer_contenido(tabulado_xlsx(), "t.xlsx", hoja="3.1")
        self.assertEqual(len(filas), 2)
        self.assertEqual(list(filas[0]), ["Código Provincia", "Provincia", "Código Cantón", "Cantón",
            "Estimaciones - 2010 - Hombre", "Estimaciones - 2010 - Mujer",
            "Estimaciones - 2011 - Hombre", "Estimaciones - 2011 - Mujer"])
        self.assertEqual(filas[0]["Estimaciones - 2010 - Mujer"], "110")
        self.assertEqual(filas[1]["Código Cantón"], "1102")

    def test_excel_varias_hojas_exige_hoja(self):
        contenido = tabulado_xlsx()
        self.assertEqual(self.e.listar_hojas(contenido), ["3.1", "Índice"])
        with self.assertRaisesRegex(ValueError, "indica cuál leer"):
            self.e.leer_contenido(contenido, "t.xlsx")
        with self.assertRaisesRegex(ValueError, "no existe"):
            self.e.leer_contenido(contenido, "t.xlsx", hoja="9.9")

    def test_formato_no_soportado(self):
        with self.assertRaisesRegex(ValueError, ".xls"):
            self.e.leer_contenido(b"", "viejo.xls")
        with self.assertRaisesRegex(ValueError, "no soportado"):
            self.e.leer_contenido(b"", "datos.json")


@unittest.skipUnless((DATA_RAW / "Tabulados_Estimacion_Proyeccion_v2.xlsx").exists()
                     and (DATA_RAW / "SRI_RUC_Loja.csv").exists(),
                     "Coloca los archivos reales en data/raw/")
class PruebasArchivosReales(unittest.TestCase):
    def test_leer_ambos(self):
        e = Extractor()
        ruc = e.leer_archivo(DATA_RAW / "SRI_RUC_Loja.csv")
        self.assertIn("NUMERO_RUC", ruc[0])
        inec = e.leer_archivo(DATA_RAW / "Tabulados_Estimacion_Proyeccion_v2.xlsx", hoja="3.7")
        self.assertEqual(inec[0]["Código Cantón"], "0101")


if __name__ == "__main__":
    unittest.main()
