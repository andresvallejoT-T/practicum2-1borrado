"""Genera sql/01_esquema.sql (PostgreSQL) a partir de src/load/modelo.py.

Uso, desde la raíz del proyecto:

    python -m src.load.generar_ddl

modelo.py es la definición principal; el archivo SQL es su equivalente para
leer o ejecutar en pgAdmin. Una prueba en tests/test_carga.py comprueba que
ambos no se desincronicen.
"""
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateTable

from src.load import modelo as m
from src.rutas import SQL

ENCABEZADO = "-- Esquema relacional generado desde src/load/modelo.py. No borra tablas existentes.\n"


def ddl() -> str:
    sentencias = [
        str(CreateTable(tabla, if_not_exists=True).compile(dialect=postgresql.dialect())).strip() + ";"
        for tabla in m.metadata.sorted_tables
    ]
    return ENCABEZADO + "\n" + "\n\n".join(sentencias) + "\n"


def main() -> None:
    destino = SQL / "01_esquema.sql"
    destino.write_text(ddl(), encoding="utf-8", newline="\n")
    print(f"Esquema escrito en {destino}")


if __name__ == "__main__":
    main()
