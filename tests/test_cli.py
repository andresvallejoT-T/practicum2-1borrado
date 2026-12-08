"""Semana 10: punto de entrada único (CLI), validación y bitácora de ejecuciones."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest

from sqlalchemy import create_engine, select

from src.cli import main
from src.load import modelo as m
from tests.test_transformacion import inec_xlsx, sri_csv


class PruebasCLI(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.dir = Path(self.temp.name)
        (self.dir / "inec.xlsx").write_bytes(inec_xlsx())
        (self.dir / "sri.csv").write_bytes(sri_csv())
        self.db = "sqlite:///" + str(self.dir / "t.db")
        self.log = self.dir / "etl.log"
        self.config = self.escribir_config()

    def tearDown(self):
        self.temp.cleanup()

    def escribir_config(self, **cambios):
        def meta(codigo, estructura):
            return {"publicador": "Prueba", "url_descarga": "local", "licencia": "CC0",
                    "fecha_actualizacion": "2026-01-01", "estructura": estructura,
                    "indicador_codigo": codigo, "indicador_nombre": codigo, "unidad": "u"}
        config = {"fuentes": [
            {"nombre": "INEC", "archivo": str(self.dir / "inec.xlsx"), "hoja": "3.3",
             "metadatos": meta("inec_poblacion", "agregada"), "transformacion": {"perfil": "inec"}},
            {"nombre": "SRI", "archivo": str(self.dir / "sri.csv"),
             "metadatos": meta("sri_ruc_nuevos", "registro"),
             "transformacion": {"perfil": "sri", "anio_min": 2010}}]}
        for indice, campos in cambios.items():
            config["fuentes"][int(indice[1:])].update(campos)
        ruta = self.dir / "config.json"
        ruta.write_text(json.dumps(config), encoding="utf-8")
        return ruta

    def cli(self, *argumentos):
        salida = io.StringIO()
        with redirect_stdout(salida):
            codigo = main(["--db", self.db, "--log", str(self.log), *argumentos])
        return codigo, salida.getvalue()

    def consultar(self, tabla):
        motor = create_engine(self.db)
        try:
            with motor.connect() as conn:
                return conn.execute(select(tabla).order_by(tabla.c.id)).mappings().all()
        finally:
            motor.dispose()

    def test_validar_no_guarda_nada(self):
        codigo, salida = self.cli("validar", "--config", str(self.config))
        self.assertEqual(codigo, 0)
        self.assertIn("2 coincidencias", salida)
        self.assertEqual(self.consultar(m.observacion), [])

    def test_ejecutar_registra_bitacora(self):
        codigo, salida = self.cli("ejecutar", "--config", str(self.config))
        self.assertEqual(codigo, 0)
        self.assertIn("parcial", salida)
        [ejecucion] = self.consultar(m.ejecucion)
        self.assertEqual(ejecucion["estado"], "parcial")  # hubo una fila rechazada (año 1548)
        self.assertEqual(ejecucion["filas_rechazadas"], 1)
        self.assertEqual(ejecucion["filas_cargadas"], 8)
        self.assertIsNotNone(ejecucion["fin"])
        [error] = self.consultar(m.error_ejecucion)
        self.assertEqual((error["tipo_error"], error["fila_origen"], error["columna"], error["valor_original"]),
                         ("fecha_anomala", 6, "FECHA_INICIO_ACTIVIDADES", "1548-01-01 00:00:00"))
        reglas = {r["id"]: r["codigo"] for r in self.consultar(m.regla)}
        self.assertEqual(reglas[error["regla_id"]], "validacion_S03")
        metricas = {r["metrica"] for r in self.consultar(m.metrica_calidad)}
        self.assertIn("rechazo_fecha_anomala", metricas)
        self.assertIn("Ejecución 1 parcial", self.log.read_text(encoding="utf-8"))

    def test_ejecuciones_repetidas_son_idempotentes(self):
        self.cli("ejecutar", "--config", str(self.config))
        codigo, salida = self.cli("ejecutar", "--config", str(self.config))
        self.assertEqual(codigo, 0)
        self.assertIn("0 insertadas", salida)
        self.assertEqual(len(self.consultar(m.observacion)), 8)
        self.assertEqual(len(self.consultar(m.ejecucion)), 2)

    def test_estado(self):
        codigo, salida = self.cli("estado")
        self.assertEqual((codigo, salida.strip()), (0, "No hay ejecuciones registradas."))
        self.cli("ejecutar", "--config", str(self.config))
        codigo, salida = self.cli("estado", "--ultimas", "3")
        self.assertEqual(codigo, 0)
        self.assertIn("parcial", salida)
        self.assertIn("rechazo_fecha_anomala", salida)
        self.assertIn("completitud", salida)

    def test_fallo_de_validacion_queda_registrado(self):
        config = self.escribir_config(f0={"transformacion": {"perfil": "inec", "valor_max": 100}})
        codigo, salida = self.cli("ejecutar", "--config", str(config))
        self.assertEqual(codigo, 1)
        self.assertIn("fuera de rango", salida)
        [ejecucion] = self.consultar(m.ejecucion)
        self.assertEqual(ejecucion["estado"], "fallida")
        [error] = self.consultar(m.error_ejecucion)
        self.assertEqual(error["tipo_error"], "ErrorValidacion")
        self.assertIsNotNone(error["columna"])
        self.assertEqual(self.consultar(m.observacion), [])

    def test_configuracion_invalida(self):
        casos = {
            "no existe": self.dir / "falta.json",
            "una fuente": self._json({"fuentes": [{}]}),
            "campo desconocido": self.escribir_config(f0={"color": "rojo"}),
            "archivo ausente": self.escribir_config(f1={"archivo": "data/raw/no_existe.csv"}),
        }
        for nombre, ruta in casos.items():
            with self.subTest(nombre):
                codigo, salida = self.cli("ejecutar", "--config", str(ruta))
                self.assertEqual(codigo, 2)
                self.assertIn("Configuración inválida", salida)
        self.assertEqual(self.consultar(m.ejecucion), [])

    def _json(self, contenido):
        ruta = self.dir / "otro.json"
        ruta.write_text(json.dumps(contenido), encoding="utf-8")
        return ruta


class PruebasConfiguracionDelProyecto(unittest.TestCase):
    def test_config_loja_es_valida(self):
        from src.rutas import ROOT
        config = json.loads((ROOT / "config" / "etl_loja.json").read_text(encoding="utf-8"))
        self.assertEqual([f["transformacion"]["perfil"] for f in config["fuentes"]], ["inec", "sri"])
        self.assertTrue(all(f["archivo"].startswith("data/raw/") for f in config["fuentes"]))


if __name__ == "__main__":
    unittest.main()
