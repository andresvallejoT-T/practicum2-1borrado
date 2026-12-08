"""Muestra lo que extrae el Extractor de un archivo CSV o Excel.

Desde la raíz del proyecto:

    python -m src.extract data/raw/SRI_RUC_Loja.csv
    python -m src.extract data/raw/Tabulados_Estimacion_Proyeccion_v2.xlsx --hojas
    python -m src.extract data/raw/Tabulados_Estimacion_Proyeccion_v2.xlsx --hoja 3.3 --filas 3
"""
import argparse
from pathlib import Path
import sys
import time

from src.extract.Extractor import Extractor
from src.rutas import ROOT


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m src.extract", description="Prueba de extracción")
    parser.add_argument("archivo", type=Path, help="Ruta del CSV o Excel (relativa a la raíz o absoluta)")
    parser.add_argument("--hoja", help="Hoja de Excel a leer")
    parser.add_argument("--hojas", action="store_true", help="Solo lista las hojas del Excel")
    parser.add_argument("--filas", type=int, default=2, help="Filas de ejemplo a mostrar (por defecto 2)")
    args = parser.parse_args(argv)

    ruta = args.archivo if args.archivo.is_absolute() else ROOT / args.archivo
    extractor = Extractor()
    try:
        formato = extractor.formato(ruta.name)
        if args.hojas:
            if formato != "XLSX":
                raise ValueError("--hojas solo aplica a archivos Excel")
            print("\n".join(extractor.listar_hojas(ruta.read_bytes())))
            return 0
        inicio = time.perf_counter()
        filas = extractor.leer_archivo(ruta, hoja=args.hoja)
        segundos = time.perf_counter() - inicio
    except (OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print(f"Archivo:  {ruta.name} ({formato}{', hoja ' + args.hoja if args.hoja else ''})")
    print(f"Filas:    {len(filas):,}  (leídas en {segundos:.1f} s)")
    columnas = list(filas[0]) if filas else []
    print(f"Columnas: {len(columnas)}")
    for nombre in columnas[:12]:
        print(f"  - {nombre}")
    if len(columnas) > 12:
        print(f"  ... y {len(columnas) - 12} más")
    for numero, fila in enumerate(filas[:args.filas], start=1):
        print(f"\nFila {numero}:")
        for nombre in columnas[:12]:
            print(f"  {nombre}: {fila[nombre]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
