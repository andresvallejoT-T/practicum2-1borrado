"""Pruebas de la transformación de las fuentes INEC (Excel) y SRI (CSV).

Las pruebas con datos sintéticos siempre se ejecutan. Las de archivos reales
solo si están en data/raw/.
"""
from functools import lru_cache
from io import BytesIO
from pathlib import Path
import tempfile
import unittest

from openpyxl import Workbook

from src.extract.Extractor import Extractor
from src.load import modelo as m
from src.PipelineETL import ErrorValidacion, PipelineETL
from src.rutas import DATA_RAW
from src.transform.fuentes import (MAX_DETALLES_POR_MOTIVO, CatalogoDPA, DetalleRechazo,
                                   ErrorTransformacion, Territorio, TransformadorINEC,
                                   TransformadorSRI, clave_nombre)

# ------------------------------------------------------------ datos de prueba
COLS_ANCHAS = ["Código Provincia", "Provincia", "Código Cantón", "Cantón", "Etapa de vida",
               "Estimaciones - 2021 - Hombre", "Estimaciones - 2021 - Mujer", "Estimaciones - 2021 - Total",
               "Proyecciones - 2023 - Hombre", "Proyecciones - 2023 - Mujer", "Proyecciones - 2023 - Total"]


def fila(*valores, columnas=COLS_ANCHAS):
    return dict(zip(columnas, valores))


def inec_ancha():
    """Como la hoja 3.3 ya extraída: categorías, fila Total y Total Nacional."""
    return [
        fila("11", "Loja", "1101", "Loja", "Jóvenes de 18 a 29 años", "10", "11", "21", "12", "13", "25"),
        fila("11", "Loja", "1101", "Loja", "Total", "100", "110", "210", "120", "130", "250"),
        fila("11", "Loja", "1102", "Calvas", "Total", "20", "21", "41", "22", "23", "45"),
        fila("7", "El Oro", "0701", "Machala", "Total", "50", "51", "101", "52", "53", "105"),
        fila("Total Nacional", None, None, None, None, "170", "182", "352", "194", "206", "400"),
    ]


COLS_LARGAS = ["Código Provincia", "Provincia", "Código Cantón", "Cantón", "Año",
               "Indicadores de Estructura Demográfica - Razón de Dependencia Total",
               "Indicadores de Estructura Demográfica - Edad Media - Hombres",
               "Indicadores de Estructura Demográfica - Edad Media - Ambos Sexos"]


def inec_larga():
    return [fila("11", "Loja", "1101", "Loja", "2021", "50.5", "28", "29.5", columnas=COLS_LARGAS),
            fila("11", "Loja", "1101", "Loja", "2022", "49.75", "28.2", "29.7", columnas=COLS_LARGAS)]


def catalogo():
    return CatalogoDPA([Territorio("1101", "Loja", "Loja"), Territorio("1102", "Calvas", "Loja"),
                        Territorio("1701", "Distrito Metropolitano De Quito", "Pichincha"),
                        Territorio("1715", "Puerto Quito", "Pichincha"),
                        Territorio("0809", "Rioverde", "Esmeraldas"),
                        Territorio("0907", "Alfredo Baquerizo Moreno (Jujan)", "Guayas"),
                        Territorio("1914", "Zamora", "Zamora Chinchipe")])


def sri(ruc="1104301732001", prov="LOJA", canton="LOJA", fecha="2021-12-27 00:00:00", estado="ACTIVO"):
    return {"NUMERO_RUC": ruc, "RAZON_SOCIAL": "X", "ESTADO_CONTRIBUYENTE": estado,
            "FECHA_INICIO_ACTIVIDADES": fecha, "DESCRIPCION_PROVINCIA_EST": prov,
            "DESCRIPCION_CANTON_EST": canton, "DESCRIPCION_PARROQUIA_EST": "X"}


# ------------------------------------------------------------------- INEC
class PruebasINEC(unittest.TestCase):
    def test_hoja_ancha_total(self):
        r = TransformadorINEC().transformar(inec_ancha())
        self.assertEqual(len(r.filas), 6)  # 3 cantones x 2 años
        self.assertIn({"codigo_dpa": "1101", "territorio": "Loja", "provincia": "Loja",
                       "anio": "2023", "valor": "250"}, r.filas)
        self.assertEqual(r.filtradas["otra_categoria"], 1)
        self.assertEqual(r.filtradas["total_nacional"], 1)
        self.assertEqual(r.filas_rechazadas, 0)

    def test_estimaciones_y_proyecciones(self):
        anios = {f["anio"] for f in TransformadorINEC().transformar(inec_ancha()).filas}
        self.assertEqual(anios, {"2021", "2023"})

    def test_recupera_ceros_iniciales(self):
        filas = TransformadorINEC().transformar(inec_ancha()).filas
        self.assertIn("0701", {f["codigo_dpa"] for f in filas})  # provincia venía como "7"

    def test_sexo_y_categoria(self):
        r = TransformadorINEC(sexo="Mujer", categoria="Jóvenes de 18 a 29 años").transformar(inec_ancha())
        self.assertEqual([(f["anio"], f["valor"]) for f in r.filas], [("2021", "11"), ("2023", "13")])
        with self.assertRaises(ErrorTransformacion):
            TransformadorINEC(sexo="Otro")

    def test_tipos_invalidos(self):
        datos = inec_ancha()
        datos[1]["Proyecciones - 2023 - Total"] = "doscientos"
        with self.assertRaisesRegex(ErrorTransformacion, "numérico"):
            TransformadorINEC().transformar(datos)
        datos = inec_ancha()
        datos[1]["Proyecciones - 2023 - Total"] = "-5"
        with self.assertRaisesRegex(ErrorTransformacion, "fuera de rango"):
            TransformadorINEC().transformar(datos)
        datos[1]["Proyecciones - 2023 - Total"] = None
        with self.assertRaisesRegex(ErrorTransformacion, "nulo"):
            TransformadorINEC().transformar(datos)
        datos[1]["Proyecciones - 2023 - Total"] = "300"
        with self.assertRaisesRegex(ErrorTransformacion, "mayor que 280"):
            TransformadorINEC(valor_max=280).transformar(datos)
        with self.assertRaisesRegex(ErrorTransformacion, "Rango"):
            TransformadorINEC(valor_min=10, valor_max=1)
        datos = inec_ancha()
        datos[1]["Código Cantón"] = "11A1"
        with self.assertRaisesRegex(ErrorTransformacion, "DPA"):
            TransformadorINEC().transformar(datos)
        datos = inec_ancha()
        datos[1]["Código Cantón"] = "1201"
        with self.assertRaisesRegex(ErrorTransformacion, "no pertenece"):
            TransformadorINEC().transformar(datos)

    def test_duplicado(self):
        datos = inec_ancha()
        datos.append(dict(datos[1]))
        with self.assertRaisesRegex(ErrorTransformacion, "repetido"):
            TransformadorINEC().transformar(datos)

    def test_hoja_larga_con_indicador(self):
        r = TransformadorINEC(indicador="Razón de Dependencia Total").transformar(inec_larga())
        self.assertEqual([(f["anio"], f["valor"]) for f in r.filas], [("2021", "50.5"), ("2022", "49.75")])
        r = TransformadorINEC(indicador="Edad Media - Ambos Sexos").transformar(inec_larga())
        self.assertEqual(r.filas[0]["valor"], "29.5")

    def test_hoja_larga_sin_indicador_o_ambiguo(self):
        with self.assertRaisesRegex(ErrorTransformacion, "Opciones"):
            TransformadorINEC().transformar(inec_larga())
        with self.assertRaisesRegex(ErrorTransformacion, "coincide con 0"):
            TransformadorINEC(indicador="Edad Media").transformar(inec_larga())
        datos = inec_larga()
        datos[0]["Año"] = "20X1"
        with self.assertRaisesRegex(ErrorTransformacion, "Año"):
            TransformadorINEC(indicador="Razón de Dependencia Total").transformar(datos)

    def test_area_obligatoria(self):
        columnas = COLS_LARGAS[:4] + ["Área"] + COLS_LARGAS[4:6]
        datos = [fila("11", "Loja", "1101", "Loja", "Urbano", "2021", "40", columnas=columnas),
                 fila("11", "Loja", "1101", "Loja", "Rural", "2021", "60", columnas=columnas)]
        with self.assertRaisesRegex(ErrorTransformacion, "Área"):
            TransformadorINEC(indicador="Razón de Dependencia Total").transformar(datos)
        r = TransformadorINEC(indicador="Razón de Dependencia Total", area="Rural").transformar(datos)
        self.assertEqual([f["valor"] for f in r.filas], ["60"])
        self.assertEqual(r.filtradas["otra_area"], 1)

    def test_hoja_provincial(self):
        columnas = ["Código Provincia", "Provincia", "Año", "Indicadores - Razón de Dependencia Total"]
        datos = [fila(24, "Santa Elena", "2021", "47.1", columnas=columnas)]
        r = TransformadorINEC(indicador="Razón de Dependencia Total").transformar(datos)
        self.assertEqual(r.filas[0]["codigo_dpa"], "24")
        self.assertEqual(r.filas[0]["territorio"], "Santa Elena")

    def test_falta_columna(self):
        with self.assertRaisesRegex(ErrorTransformacion, "Código Provincia"):
            TransformadorINEC().transformar([{"Provincia": "Loja"}])


# ------------------------------------------------------------------- SRI
class PruebasSRI(unittest.TestCase):
    def test_catalogo_nombres(self):
        c = catalogo()
        self.assertEqual(c.buscar("LOJA", "CALVAS").codigo_dpa, "1102")
        self.assertEqual(c.buscar("PICHINCHA", "QUITO").codigo_dpa, "1701")  # alias
        self.assertEqual(c.buscar("PICHINCHA", "PUERTO QUITO").codigo_dpa, "1715")
        self.assertEqual(c.buscar("ESMERALDAS", "RIO VERDE").codigo_dpa, "0809")  # sin espacios
        self.assertEqual(c.buscar("GUAYAS", "ALFREDO BAQUERIZO MORENO").codigo_dpa, "0907")
        self.assertIsNone(c.buscar("MORONA SANTIAGO", "SEVILLA DON BOSCO"))
        self.assertEqual(clave_nombre("Santo Domingo De Los Tsáchilas"), "santodomingodelostsachilas")

    def test_transformacion_basica(self):
        r = TransformadorSRI(catalogo(), anio_max=2026).transformar([sri()])
        self.assertEqual(r.filas, [{"codigo_dpa": "1101", "territorio": "Loja", "provincia": "Loja",
                                    "anio": "2021", "ruc": "1104301732001"}])

    def test_rechazos_y_filtros(self):
        filas = [sri(), sri(ruc="110430173200"), sri(ruc="ABC4301732001"),
                 sri(fecha="sin fecha"), sri(fecha="1548-01-01 00:00:00"),
                 sri(fecha="2005-03-01 00:00:00"), sri(prov="ELECTRONICO", canton="ELECTRONICO"),
                 sri(estado="SUSPENDIDO"), sri(prov="ZAMORA CHINCHIPE", canton="ZAMORA")]
        r = TransformadorSRI(catalogo(), anio_min=2010, anio_max=2026, estados=["ACTIVO"],
                             provincias=["LOJA", "ZAMORA CHINCHIPE", "ELECTRONICO"]).transformar(filas)
        self.assertEqual(len(r.filas), 2)
        self.assertEqual(dict(r.rechazos), {"ruc_invalido": 2, "fecha_invalida": 1,
                                            "fecha_anomala": 1, "canton_sin_dpa": 1})
        self.assertEqual(dict(r.filtradas), {"anio_fuera_de_rango": 1, "estado_excluido": 1})
        self.assertEqual(r.filas_entrada, len(filas))
        # Detalle para la bitácora: fila del archivo (la 2 es la primera de datos), columna y valor.
        self.assertIn(DetalleRechazo("ruc_invalido", 3, "NUMERO_RUC", "110430173200"), r.detalles)
        self.assertIn(DetalleRechazo("fecha_anomala", 6, "FECHA_INICIO_ACTIVIDADES", "1548-01-01 00:00:00"),
                      r.detalles)

    def test_campos_nulos(self):
        r = TransformadorSRI(catalogo(), anio_max=2026).transformar(
            [sri(), sri(ruc=""), sri(canton=None), sri(fecha="  ")])
        self.assertEqual(r.rechazos["campo_nulo"], 3)
        self.assertEqual([d.columna for d in r.detalles],
                         ["NUMERO_RUC", "DESCRIPCION_CANTON_EST", "FECHA_INICIO_ACTIVIDADES"])

    def test_tope_de_detalles(self):
        r = TransformadorSRI(catalogo(), anio_max=2026).transformar([sri()] + [sri(ruc="1")] * 150)
        self.assertEqual(r.rechazos["ruc_invalido"], 150)
        self.assertEqual(len(r.detalles), MAX_DETALLES_POR_MOTIVO)

    def test_formatos_de_fecha(self):
        self.assertEqual(TransformadorSRI.anio_de_fecha("2018-12-27"), 2018)
        self.assertEqual(TransformadorSRI.anio_de_fecha("27/12/2018"), 2018)
        self.assertIsNone(TransformadorSRI.anio_de_fecha("2018-13-40"))

    def test_sin_filas_validas(self):
        with self.assertRaisesRegex(ErrorTransformacion, "Ninguna fila"):
            TransformadorSRI(catalogo()).transformar([sri(ruc="1")])
        with self.assertRaisesRegex(ErrorTransformacion, "Rango"):
            TransformadorSRI(catalogo(), anio_min=2030, anio_max=2020)
        with self.assertRaisesRegex(ErrorTransformacion, "NUMERO_RUC"):
            TransformadorSRI(catalogo()).transformar([{"RUC": "1"}])

    def test_catalogo_desde_inec(self):
        c = CatalogoDPA.desde_inec(inec_ancha())
        self.assertEqual(len(c), 3)
        self.assertEqual(c.buscar("EL ORO", "MACHALA").codigo_dpa, "0701")


# --------------------------------------------------------- pipeline completo
@lru_cache(maxsize=1)
def inec_xlsx() -> bytes:
    """Se genera una vez: openpyxl guarda la hora en el archivo y cambiaría el hash."""
    libro = Workbook()
    hoja = libro.active
    hoja.title = "3.3"
    hoja.append([None, "Tabla N°:", "3.3"])
    hoja.append([])
    hoja.append([None, "Código Provincia", "Provincia", "Código Cantón", "Cantón", "Etapa de vida", "Estimaciones"])
    hoja.append([None, None, None, None, None, None, 2021, None, None, 2023])
    hoja.append([None, None, None, None, None, None, "Hombre", "Mujer", "Total", "Hombre", "Mujer", "Total"])
    for f in inec_ancha():
        hoja.append([None, *f.values()])
    hoja.append([None, "Nota: valores al 30 de junio."])
    salida = BytesIO()
    libro.save(salida)
    return salida.getvalue()


def sri_csv() -> bytes:
    lineas = ["NUMERO_RUC|ESTADO_CONTRIBUYENTE|FECHA_INICIO_ACTIVIDADES|DESCRIPCION_PROVINCIA_EST|DESCRIPCION_CANTON_EST",
              "1100000000001|ACTIVO|2021-01-05 00:00:00|LOJA|LOJA",
              "1100000000001|ACTIVO|2021-01-05 00:00:00|LOJA|LOJA",  # 2.º establecimiento, mismo RUC
              "1100000000002|ACTIVO|2021-06-01 00:00:00|LOJA|LOJA",
              "1100000000003|PASIVO|2023-02-01 00:00:00|LOJA|CALVAS",
              "1100000000004|ACTIVO|1548-01-01 00:00:00|LOJA|LOJA"]
    return ("\n".join(lineas) + "\n").encode("utf-8")


def metadatos(nombre, codigo, estructura):
    return {"nombre": nombre, "publicador": "Prueba", "url_descarga": "local", "licencia": "CC0",
            "fecha_actualizacion": "2026-01-01", "indicador_codigo": codigo, "indicador_nombre": codigo,
            "unidad": "u", "estructura": estructura}


def fuentes_reales_sinteticas():
    return [{"nombre": "INEC", "archivo": "inec.xlsx", "hoja": "3.3", "contenido": inec_xlsx(),
             "metadatos": metadatos("INEC", "inec_poblacion", "agregada"), "transformacion": {"perfil": "inec"}},
            {"nombre": "SRI", "archivo": "sri.csv", "contenido": sri_csv(),
             "metadatos": metadatos("SRI", "sri_ruc_nuevos", "registro"),
             "transformacion": {"perfil": "sri", "anio_min": 2010}}]


class PruebasPipeline(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.motor = PipelineETL(conexion_db="sqlite:///" + str(Path(self.temp.name) / "t.db"))

    def tearDown(self):
        self.motor.persistencia.engine.dispose()
        self.temp.cleanup()

    def test_previsualizar(self):
        r = self.motor.previsualizar(fuentes_reales_sinteticas())
        self.assertEqual(r["observaciones"], [6, 2])  # SRI: (1101, 2021) y (1102, 2023)
        self.assertEqual(r["coincidencias_dpa_anio"], 2)

    def test_ejecutar_y_cruzar(self):
        r = self.motor.ejecutar_dos_fuentes_csv(fuentes_reales_sinteticas())
        self.assertEqual(r["filas_insertadas"], 8)
        cruce = self.motor.persistencia.cruzar_indicadores("inec_poblacion", "sri_ruc_nuevos", 2021)
        self.assertEqual([(c["codigo_dpa"], int(c["valor_a"]), int(c["valor_b"])) for c in cruce],
                         [("1101", 210, 2)])  # 2 RUC distintos aunque haya 3 establecimientos
        metricas = {(x["version_fuente_id"], x["metrica"]): x["valor"]
                    for x in self.motor.persistencia.listar(m.metrica_calidad)}
        version_sri = r["versiones"][1]
        self.assertEqual(int(metricas[(version_sri, "rechazadas_transformacion")]), 1)  # año 1548
        self.assertEqual(float(metricas[(version_sri, "completitud")]), 80.0)

    def test_sri_sin_inec(self):
        fuentes = fuentes_reales_sinteticas()
        fuentes[0]["transformacion"] = {"perfil": "generico"}
        with self.assertRaisesRegex(ErrorValidacion, "perfil INEC"):
            self.motor.previsualizar(fuentes)

    def test_estructura_incompatible(self):
        fuentes = fuentes_reales_sinteticas()
        fuentes[0]["metadatos"]["estructura"] = "registro"
        with self.assertRaisesRegex(ErrorValidacion, "agregada"):
            self.motor.previsualizar(fuentes)

    def test_opcion_desconocida(self):
        fuentes = fuentes_reales_sinteticas()
        fuentes[0]["transformacion"]["color"] = "rojo"
        with self.assertRaisesRegex(ErrorValidacion, "Opciones"):
            self.motor.previsualizar(fuentes)

    def test_perfil_generico_sin_transformacion(self):
        fuentes = fuentes_reales_sinteticas()
        for f in fuentes:
            f["transformacion"] = {"perfil": "generico"}
        with self.assertRaisesRegex(ErrorValidacion, "DPA"):  # columnas crudas: sin codigo_dpa
            self.motor.previsualizar(fuentes)
        fuentes[0]["transformacion"] = {"perfil": "desconocido"}
        with self.assertRaisesRegex(ErrorValidacion, "desconocido"):
            self.motor.previsualizar(fuentes)

    def test_no_modifica_las_fuentes(self):
        fuentes = fuentes_reales_sinteticas()
        self.motor.previsualizar(fuentes)
        self.assertNotIn("_raw", fuentes[0])


class PruebasTablero(unittest.TestCase):
    def test_carga_con_perfiles_inec_y_sri(self):
        import os
        from streamlit.testing.v1 import AppTest
        import streamlit as st
        from src.rutas import ROOT
        temp = tempfile.TemporaryDirectory()
        anterior = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(temp.name) / "t.db")
        st.cache_resource.clear()
        try:
            app = AppTest.from_file(str(ROOT / "src" / "dashboard" / "app.py")).run(timeout=60)
            for idx, fuente in enumerate(fuentes_reales_sinteticas()):
                meta = fuente["metadatos"]
                for campo, valor in (("nombre", meta["nombre"]), ("publicador", meta["publicador"]),
                                     ("url", meta["url_descarga"]), ("licencia", meta["licencia"])):
                    app.text_input(key=f"{campo}_{idx}_Nueva fuente").set_value(valor)
                app.selectbox(key=f"estructura_{idx}_Nueva fuente").set_value(meta["estructura"])
                app.text_input(key=f"indicador_{idx}").set_value(meta["indicador_codigo"])
                app.text_input(key=f"indicador_nombre_{idx}").set_value(meta["indicador_nombre"])
                app.text_input(key=f"unidad_{idx}").set_value(meta["unidad"])
                app.selectbox(key=f"perfil_{idx}").set_value(fuente["transformacion"]["perfil"])
                app.file_uploader(key=f"archivo_fuente_{idx}").set_value(
                    (fuente["archivo"], fuente["contenido"], "application/octet-stream"))
            app.run(timeout=60)
            self.assertEqual(app.selectbox(key="hoja_0").value, "3.3")
            next(b for b in app.button if b.label == "Integrar las dos fuentes").click().run(timeout=60)
            self.assertFalse(app.exception, [e.message for e in app.exception])
            self.assertFalse(app.error, [e.value for e in app.error])
            self.assertTrue(any("Carga completa" in s.value for s in app.success))
        finally:
            st.cache_resource.clear()
            if anterior is None:
                os.environ.pop("DATABASE_URL", None)
            else:
                os.environ["DATABASE_URL"] = anterior
            temp.cleanup()


# ------------------------------------------------------- archivos reales
XLSX = DATA_RAW / "Tabulados_Estimacion_Proyeccion_v2.xlsx"
CSV = DATA_RAW / "SRI_RUC_Loja.csv"


@unittest.skipUnless(XLSX.exists() and CSV.exists(), "Coloca los archivos reales en data/raw/")
class PruebasArchivosReales(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        e = Extractor()
        cls.inec = e.leer_archivo(XLSX, hoja="3.3")
        cls.sri = e.leer_archivo(CSV)

    def test_inec_poblacion_total(self):
        r = TransformadorINEC().transformar(self.inec)
        self.assertEqual(r.filas_rechazadas, 0)
        self.assertEqual(len(r.filas), 221 * 26)  # 221 cantones, 2010-2035
        loja_2010 = next(f for f in r.filas if f["codigo_dpa"] == "1101" and f["anio"] == "2010")
        self.assertEqual(loja_2010["valor"], "230305")

    def test_sri_todos_los_cantones_de_loja(self):
        r = TransformadorSRI(CatalogoDPA.desde_inec(self.inec), provincias=["LOJA"]).transformar(self.sri)
        self.assertEqual(r.rechazos.get("canton_sin_dpa", 0), 0)
        self.assertEqual(r.rechazos.get("ruc_invalido", 0), 0)
        self.assertEqual(len({f["codigo_dpa"] for f in r.filas}), 16)
        self.assertTrue(all(f["codigo_dpa"].startswith("11") for f in r.filas))


if __name__ == "__main__":
    unittest.main()
