# Avance semana 10 (7 – 13 dic): pipeline de extremo a extremo con bitácora

**Rama:** `semana-10-validacion-cli` (sale de `semana-09-carga-idempotente`)
**Entregable del plan:** pipeline ETL de extremo a extremo con registro de ejecuciones.

## Qué se hizo

1. **Reglas de validación** (nulos, rangos, tipos, duplicados). Ver
   [reglas_transformacion.md](../reglas_transformacion.md):
   - **Nulos:** RUC, fecha, provincia y cantón obligatorios en el SRI (S00).
     Un valor vacío en el INEC cancela la carga.
   - **Rangos:** `valor_min` y `valor_max` configurables en el INEC (por
     defecto ≥ 0). Años entre 1900 y el año actual en el SRI (S03).
   - **Tipos:** DPA, año, número y RUC (reglas R03–R06 y S01–S02).
   - **Duplicados:** un valor por DPA y año (R07), RUC contados una vez (S07)
     y archivos repetidos por hash (semana 9).
2. **Bitácora de ejecuciones.** Cada ejecución guarda en la base:
   - `ejecucion`: inicio, fin, duración, estado (`exitosa`, `parcial` si hubo
     filas rechazadas, `fallida`), filas leídas, cargadas y rechazadas.
   - `error_ejecucion`: cada fila rechazada con su fila de origen, columna,
     valor original y la regla que no cumplió. Se guardan hasta 100 filas por
     regla; el total queda en las métricas.
   - `metrica_calidad`: completitud, rechazadas, filtradas, duplicados,
     `rechazo_<motivo>`, etc.
   - Además, una bitácora de texto en `.local/logs/etl.log`.
3. **Punto de entrada único (CLI)**, `src/cli.py`, con la configuración en
   `config/etl_loja.json`:

   ```powershell
   .\.venv\Scripts\python.exe -m src.cli validar  --config config\etl_loja.json
   .\.venv\Scripts\python.exe -m src.cli ejecutar --config config\etl_loja.json
   .\.venv\Scripts\python.exe -m src.cli estado
   # con PostgreSQL local:
   .\.venv\Scripts\python.exe local.py etl ejecutar --config config\etl_loja.json
   ```

   Códigos de salida: 0 = exitosa o parcial, 1 = fallida, 2 = configuración inválida.
4. **Programación periódica (cron).** En Windows, `scripts/08_programar_etl.ps1`
   crea una tarea diaria en el Programador de tareas (`-Hora 02:00`; `-Quitar`
   la elimina). En Linux o macOS se usa cron:

   ```bash
   0 2 * * * cd /ruta/opendata-etl && DATABASE_URL=postgresql+psycopg://... .venv/bin/python -m src.cli ejecutar --config config/etl_loja.json
   ```

## Evidencia con los archivos reales (SQLite)

```text
validar   -> Compatibles: 272 coincidencias DPA/año; observaciones por fuente [5746, 272]
ejecutar  -> Ejecución 1 parcial: 266608 filas extraídas, 6018 insertadas, 46 rechazadas
ejecutar  -> Ejecución 2 parcial: 266608 filas extraídas, 0 insertadas (idempotente)
estado    -> 2 ejecuciones (~12 s cada una), 46 errores registrados con regla S03 (fecha anómala, p. ej. 1548-11-18)
```

Pruebas nuevas: `tests/test_cli.py` (7) y nuevas reglas en
`tests/test_transformacion.py`. La suite completa tiene 60 pruebas.

## Pendiente o a decidir

- Completar en `config/etl_loja.json` la URL exacta, la licencia y la fecha
  oficial de publicación de cada fuente (ahora tienen la fecha de descarga).
- Probar la tarea programada en el equipo de cada integrante. El script se
  revisó sin errores de sintaxis, pero no se registró ninguna tarea durante
  el desarrollo.
- Ejecutar la demo contra PostgreSQL con `local.py etl` (las pruebas usan SQLite).
