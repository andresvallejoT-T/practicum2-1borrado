"""Semana 9: carga idempotente y esquema relacional.

Control de duplicados:
- version_fuente.hash_sha256 es único: el mismo archivo no crea otra versión.
- observacion tiene la clave natural (indicador, territorio, año, versión).
- Un archivo modificado crea una versión nueva; el cruce usa la más reciente.
"""
from pathlib import Path
import re
import tempfile
import unittest

from sqlalchemy import func, select

from src.load import modelo as m
from src.load.generar_ddl import ddl
from src.PipelineETL import ErrorValidacion, PipelineETL
from src.rutas import DATA_RAW, SQL
from tests.test_transformacion import fuentes_reales_sinteticas, sri_csv


def contar(motor, tabla):
    with motor.persistencia.engine.connect() as conn:
        return conn.execute(select(func.count()).select_from(tabla)).scalar()


class BaseCarga(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.motor = PipelineETL(conexion_db="sqlite:///" + str(Path(self.temp.name) / "t.db"))

    def tearDown(self):
        self.motor.persistencia.engine.dispose()
        self.temp.cleanup()


class PruebasEsquema(unittest.TestCase):
    def test_sql_sincronizado_con_modelo(self):
        """Si falla: ejecuta `python -m src.load.generar_ddl` y haz commit del SQL."""
        def normalizar(texto):
            sin_comentarios = "\n".join(l for l in texto.splitlines() if not l.startswith("--"))
            return re.sub(r"\s+", " ", sin_comentarios).replace(" ;", ";").strip()
        archivo = (SQL / "01_esquema.sql").read_text(encoding="utf-8")
        self.assertEqual(normalizar(archivo), normalizar(ddl()))

    def test_diez_tablas_con_claves_de_unicidad(self):
        self.assertEqual(len(m.metadata.tables), 10)
        self.assertTrue(m.version_fuente.c.hash_sha256.unique)
        claves = {c.name for c in m.observacion.constraints if c.name}
        self.assertIn("uq_observacion_version", claves)


class PruebasIdempotencia(BaseCarga):
    def test_misma_carga_dos_veces(self):
        primera = self.motor.ejecutar_dos_fuentes_csv(fuentes_reales_sinteticas())
        segunda = self.motor.ejecutar_dos_fuentes_csv(fuentes_reales_sinteticas())
        self.assertEqual(primera["filas_insertadas"], 8)
        self.assertEqual(segunda["filas_insertadas"], 0)
        self.assertEqual(primera["versiones"], segunda["versiones"])
        self.assertEqual(contar(self.motor, m.observacion), 8)
        self.assertEqual(contar(self.motor, m.version_fuente), 2)
        self.assertEqual(contar(self.motor, m.ejecucion), 2)  # cada intento queda en la bitácora

    def test_mismo_contenido_con_otro_nombre(self):
        self.motor.ejecutar_dos_fuentes_csv(fuentes_reales_sinteticas())
        fuentes = fuentes_reales_sinteticas()
        fuentes[1]["archivo"] = "sri_copia.csv"
        self.assertEqual(self.motor.ejecutar_dos_fuentes_csv(fuentes)["filas_insertadas"], 0)
        self.assertEqual(contar(self.motor, m.version_fuente), 2)

    def test_archivo_modificado_crea_version_nueva(self):
        self.motor.ejecutar_dos_fuentes_csv(fuentes_reales_sinteticas())
        fuentes = fuentes_reales_sinteticas()
        fuentes[1]["contenido"] = sri_csv() + b"1100000000009|ACTIVO|2021-03-03 00:00:00|LOJA|LOJA\n"
        fuentes[1]["metadatos"]["fecha_actualizacion"] = "2026-02-01"
        resultado = self.motor.ejecutar_dos_fuentes_csv(fuentes)
        self.assertEqual(resultado["filas_insertadas"], 2)  # solo la versión nueva del SRI
        self.assertEqual(contar(self.motor, m.version_fuente), 3)
        cruce = self.motor.persistencia.cruzar_indicadores("inec_poblacion", "sri_ruc_nuevos", 2021)
        self.assertEqual([(c["codigo_dpa"], int(c["valor_b"])) for c in cruce], [("1101", 3)])

    def test_mismo_archivo_con_otra_fecha_se_rechaza(self):
        self.motor.ejecutar_dos_fuentes_csv(fuentes_reales_sinteticas())
        fuentes = fuentes_reales_sinteticas()
        fuentes[0]["metadatos"]["fecha_actualizacion"] = "2025-01-01"
        with self.assertRaisesRegex(ErrorValidacion, "otra fuente o fecha"):
            self.motor.ejecutar_dos_fuentes_csv(fuentes)
        self.assertEqual(contar(self.motor, m.observacion), 8)  # la carga es atómica

    def test_archivo_guardado_con_su_hash(self):
        r = self.motor.ejecutar_dos_fuentes_csv(fuentes_reales_sinteticas())
        with self.motor.persistencia.engine.connect() as conn:
            versiones = conn.execute(select(m.version_fuente)).mappings().all()
        for v in versiones:
            ruta = Path(v["ruta_local"])
            self.assertTrue(ruta.exists())
            self.assertEqual(ruta.stem, v["hash_sha256"])
        self.assertEqual({Path(v["ruta_local"]).suffix for v in versiones}, {".xlsx", ".csv"})
        self.assertEqual(len(r["versiones"]), 2)


XLSX = DATA_RAW / "Tabulados_Estimacion_Proyeccion_v2.xlsx"
CSV = DATA_RAW / "SRI_RUC_Loja.csv"


def fuentes_reales():
    def meta(nombre, codigo, estructura):
        return {"nombre": nombre, "publicador": nombre, "url_descarga": "data/raw", "licencia": "Datos abiertos",
                "fecha_actualizacion": "2026-01-01", "indicador_codigo": codigo,
                "indicador_nombre": codigo, "unidad": "u", "estructura": estructura}
    return [{"nombre": "INEC", "archivo": XLSX.name, "hoja": "3.3", "contenido": XLSX.read_bytes(),
             "metadatos": meta("INEC", "inec_poblacion", "agregada"), "transformacion": {"perfil": "inec"}},
            {"nombre": "SRI", "archivo": CSV.name, "contenido": CSV.read_bytes(),
             "metadatos": meta("SRI", "sri_ruc_nuevos", "registro"),
             "transformacion": {"perfil": "sri", "anio_min": 2010, "provincias": ["LOJA"]}}]


@unittest.skipUnless(XLSX.exists() and CSV.exists(), "Coloca los archivos reales en data/raw/")
class PruebasCargaArchivosReales(BaseCarga):
    def test_carga_real_idempotente(self):
        primera = self.motor.ejecutar_dos_fuentes_csv(fuentes_reales())
        observaciones = contar(self.motor, m.observacion)
        segunda = self.motor.ejecutar_dos_fuentes_csv(fuentes_reales())
        self.assertGreater(primera["filas_insertadas"], 6000)
        self.assertEqual(segunda["filas_insertadas"], 0)
        self.assertEqual(contar(self.motor, m.observacion), observaciones)
        self.assertEqual(primera["coincidencias_dpa_anio"], segunda["coincidencias_dpa_anio"])


if __name__ == "__main__":
    unittest.main()
