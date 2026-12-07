# Planificación

Objetivo: integrar el catastro RUC del SRI (Loja) con las proyecciones de
población del INEC por cantón (código DPA) y año, y publicarlo en una API y un
tablero.

| Fase | Módulo | Estado |
|---|---|---|
| Estructura del proyecto | carpetas `src/`, `data/`, `docs/`, `sql/`, `tests/` | Hecho |
| Extracción | `src/extract/Extractor.py` (CSV y Excel) | Hecho: lee ambos archivos reales |
| Transformación | `src/transform/Transformador.py` | Pendiente: adaptar a los archivos reales |
| Carga | `src/load/` + `sql/01_esquema.sql` | Funciona con datos en formato `codigo_dpa, anio, valor` |
| API y tablero | `src/api/`, `src/dashboard/` | Funcionan sobre lo cargado |
| Pruebas | `tests/` | Pruebas con datos sintéticos; faltan pruebas con los archivos reales |

## Próximos pasos (transformación)

1. **INEC**: elegir la hoja (p. ej. `3.1` o `3.3` para población total, `3.7`
   para indicadores), quitar las filas `Total`/`Total Nacional`, despivotar
   las columnas por año a filas y renombrar
   `Código Cantón → codigo_dpa`, `Cantón → territorio`, `Provincia → provincia`.
2. **SRI**: derivar `anio` de `FECHA_INICIO_ACTIVIDADES`, filtrar fechas
   anómalas y la provincia `ELECTRONICO`, y asignar `codigo_dpa` cruzando
   provincia + cantón normalizados con el catálogo del INEC.
3. Decidir el indicador del SRI: RUC nuevos por año (inicio de actividades) o
   RUC activos (según `ESTADO_CONTRIBUYENTE`).
4. Ejecutar `PipelineETL` con ambas fuentes y añadir pruebas en `tests/`.
