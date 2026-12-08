"""Punto de entrada único del pipeline ETL.

Desde la raíz del proyecto:

    python -m src.cli validar  --config config/etl_loja.json
    python -m src.cli ejecutar --config config/etl_loja.json
    python -m src.cli estado   [--ultimas 5]

Con PostgreSQL local usa el lanzador, que define DATABASE_URL:

    python local.py etl ejecutar --config config/etl_loja.json

Códigos de salida: 0 = ejecución exitosa o parcial, 1 = la ejecución falló
(validación o base de datos), 2 = configuración inválida.
"""
import argparse
import json
import logging
from pathlib import Path
import sys

from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError

from src.load import modelo as m
from src.PipelineETL import ErrorValidacion, PipelineETL
from src.rutas import LOCAL, ROOT

log = logging.getLogger("opendata_etl")

CAMPOS_FUENTE = {"nombre", "archivo", "hoja", "fila_encabezado", "metadatos", "transformacion", "reglas"}


class ErrorConfiguracion(ValueError):
    pass


def configurar_log(archivo: Path | None) -> None:
    log.handlers.clear()
    log.setLevel(logging.INFO)
    formato = logging.Formatter("%(asctime)s %(levelname)s %(message)s", "%Y-%m-%d %H:%M:%S")
    consola = logging.StreamHandler(sys.stdout)
    consola.setFormatter(formato)
    log.addHandler(consola)
    if archivo:
        archivo.parent.mkdir(parents=True, exist_ok=True)
        en_archivo = logging.FileHandler(archivo, encoding="utf-8")
        en_archivo.setFormatter(formato)
        log.addHandler(en_archivo)


def cargar_config(ruta: Path) -> list[dict]:
    """Lee el JSON y devuelve las fuentes con el contenido de cada archivo."""
    if not ruta.is_file():
        raise ErrorConfiguracion(f"No existe el archivo de configuración: {ruta}")
    try:
        config = json.loads(ruta.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ErrorConfiguracion(f"JSON inválido en {ruta}: {exc}") from exc
    fuentes = config.get("fuentes") if isinstance(config, dict) else None
    if not isinstance(fuentes, list) or len(fuentes) != 2:
        raise ErrorConfiguracion("La configuración debe tener una lista 'fuentes' con exactamente dos fuentes")
    resultado = []
    for i, fuente in enumerate(fuentes, start=1):
        if not isinstance(fuente, dict):
            raise ErrorConfiguracion(f"Fuente {i}: debe ser un objeto JSON")
        desconocidos = set(fuente) - CAMPOS_FUENTE - {"_nota"}
        if desconocidos:
            raise ErrorConfiguracion(f"Fuente {i}: campos desconocidos {sorted(desconocidos)}")
        for campo in ("nombre", "archivo", "metadatos"):
            if not fuente.get(campo):
                raise ErrorConfiguracion(f"Fuente {i}: falta '{campo}'")
        # Rutas relativas: respecto de la raíz del proyecto (p. ej. data/raw/...).
        archivo = Path(fuente["archivo"])
        if not archivo.is_absolute():
            archivo = ROOT / archivo
        if not archivo.is_file():
            raise ErrorConfiguracion(f"Fuente {i}: no existe {archivo}. Cópialo en data/raw/")
        datos = {k: v for k, v in fuente.items() if k in CAMPOS_FUENTE}
        datos["archivo"] = archivo.name
        datos["contenido"] = archivo.read_bytes()
        datos["metadatos"] = dict(fuente["metadatos"], nombre=fuente["nombre"])
        resultado.append(datos)
        mostrado = archivo.relative_to(ROOT) if archivo.is_relative_to(ROOT) else archivo
        log.info("Fuente %s: %s (%s bytes)", fuente["nombre"], mostrado, f"{len(datos['contenido']):,}")
    return resultado


def cmd_validar(motor: PipelineETL, args) -> int:
    resultado = motor.previsualizar(cargar_config(args.config))
    log.info("Compatibles: %s coincidencias DPA/año; observaciones por fuente %s",
             resultado["coincidencias_dpa_anio"], resultado["observaciones"])
    return 0


def cmd_ejecutar(motor: PipelineETL, args) -> int:
    fuentes = cargar_config(args.config)
    log.info("Iniciando ejecución ETL")
    try:
        r = motor.ejecutar_dos_fuentes_csv(fuentes)
    except (ErrorValidacion, ValueError) as exc:
        detalle = ""
        if getattr(exc, "fila", None) is not None or getattr(exc, "columna", None):
            detalle = f" (fila {exc.fila}, columna {exc.columna}, valor {exc.valor})"
        log.error("Ejecución fallida: %s%s. Ver: python -m src.cli estado", exc, detalle)
        return 1
    log.info("Ejecución %s %s: %s filas extraídas, %s insertadas, %s rechazadas, %s duplicados, "
             "%s coincidencias DPA/año", r["ejecucion_id"], r["estado"], r["filas_extraidas"],
             r["filas_insertadas"], r["filas_rechazadas"], r["duplicados_omitidos"],
             r["coincidencias_dpa_anio"])
    return 0


def cmd_estado(motor: PipelineETL, args) -> int:
    g = motor.persistencia
    ejecuciones = g.listar(m.ejecucion, args.ultimas)
    if not ejecuciones:
        print("No hay ejecuciones registradas.")
        return 0
    with g.engine.connect() as conn:
        errores = dict(conn.execute(select(m.error_ejecucion.c.ejecucion_id, func.count())
                                    .group_by(m.error_ejecucion.c.ejecucion_id)).all())
        metricas = conn.execute(select(m.metrica_calidad.c.ejecucion_id, m.fuente.c.nombre,
                                       m.metrica_calidad.c.metrica, m.metrica_calidad.c.valor)
                                .select_from(m.metrica_calidad.join(m.version_fuente).join(m.fuente))
                                .where(m.metrica_calidad.c.ejecucion_id.in_([e["id"] for e in ejecuciones]))
                                .order_by(m.fuente.c.nombre, m.metrica_calidad.c.metrica)).all()
    print(f"{'id':>4}  {'inicio (UTC)':19}  {'estado':8}  {'seg':>7}  {'leídas':>8}  {'cargadas':>8}  "
          f"{'rechaz.':>7}  {'errores':>7}")
    for e in ejecuciones:
        print(f"{e['id']:>4}  {e['inicio']:%Y-%m-%d %H:%M:%S}  {e['estado']:8}  "
              f"{float(e['duracion_segundos']):>7.1f}  {e['filas_leidas']:>8}  {e['filas_cargadas']:>8}  "
              f"{e['filas_rechazadas']:>7}  {errores.get(e['id'], 0):>7}")
    ultima = ejecuciones[0]["id"]
    print(f"\nMensaje de la ejecución {ultima}: {ejecuciones[0]['mensaje']}")
    filas = [(f, met, v) for eid, f, met, v in metricas if eid == ultima]
    if filas:
        print(f"Indicadores de calidad de la ejecución {ultima}:")
        ancho = max(len(f) for f, _, _ in filas)
        for fuente, metrica, valor in filas:
            print(f"  {fuente:{ancho}}  {metrica:28} {float(valor):>12,.2f}")
    return 0


def crear_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m src.cli", description="Pipeline OpenData ETL")
    parser.add_argument("--db", help="URL de la base (por defecto DATABASE_URL o SQLite local)")
    parser.add_argument("--log", type=Path, default=LOCAL / "logs" / "etl.log",
                        help="Archivo de bitácora de texto (por defecto .local/logs/etl.log)")
    sub = parser.add_subparsers(dest="comando", required=True)
    for nombre, ayuda in (("validar", "Comprueba la compatibilidad sin guardar nada"),
                          ("ejecutar", "Extrae, transforma, valida y carga las dos fuentes")):
        p = sub.add_parser(nombre, help=ayuda)
        p.add_argument("--config", type=Path, required=True, help="JSON con las dos fuentes")
    p = sub.add_parser("estado", help="Muestra las últimas ejecuciones y sus indicadores")
    p.add_argument("--ultimas", type=int, default=5)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = crear_parser().parse_args(argv)
    configurar_log(args.log)
    comandos = {"validar": cmd_validar, "ejecutar": cmd_ejecutar, "estado": cmd_estado}
    motor = None
    try:
        motor = PipelineETL(conexion_db=args.db)
        return comandos[args.comando](motor, args)
    except ErrorConfiguracion as exc:
        log.error("Configuración inválida: %s", exc)
        return 2
    except ErrorValidacion as exc:
        log.error("Validación: %s", exc)
        return 1
    except SQLAlchemyError as exc:
        log.error("Base de datos no disponible: %s", exc.__class__.__name__)
        return 1
    finally:
        if motor is not None:
            motor.persistencia.engine.dispose()
        for handler in log.handlers:
            handler.close()


if __name__ == "__main__":
    sys.exit(main())
