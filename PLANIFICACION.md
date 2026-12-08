# Planificación

Objetivo: integrar el catastro RUC del SRI (Loja) con las proyecciones de
población del INEC por cantón (código DPA) y año, y publicarlo en una API y un
tablero.

| Fase | Módulo | Estado |
|---|---|---|
| Estructura del proyecto | carpetas `src/`, `data/`, `docs/`, `sql/`, `tests/` | Hecho |
| Extracción | `src/extract/Extractor.py` (CSV y Excel) | Hecho: lee ambos archivos reales |
| Transformación | `src/transform/fuentes.py` (perfiles INEC y SRI) + `Transformador.py` | Hecho: ambos archivos se transforman, cargan y cruzan por DPA/año |
| Carga | `src/load/` + `sql/01_esquema.sql` | Hecho: carga atómica, métricas de filas filtradas y rechazadas |
| API y tablero | `src/api/`, `src/dashboard/` | Funcionan sobre lo cargado |
| Pruebas | `tests/` | Extractor, transformación, pipeline y tablero; incluyen los archivos reales si están en `data/raw/` |

## Resultado con los archivos reales

Con la hoja `3.3` (población total) y el SRI de Loja desde 2010:

- INEC: 5 746 observaciones (221 cantones × 26 años), 0 rechazadas.
- SRI: 272 observaciones (16 cantones de Loja × 17 años) de RUC nuevos por
  año. Hubo 46 filas rechazadas por fechas anómalas y una completitud de 99,98 %.
- 272 coincidencias cantón/año entre las dos fuentes. Una segunda carga no
  duplica datos.

## Próximos pasos

1. Decidir el indicador final del SRI: RUC nuevos por año (por defecto) o solo
   activos (`estados: ["ACTIVO"]`).
2. Calcular indicadores derivados, como RUC nuevos por cada 1 000 habitantes, en
   la API o el tablero.
3. Revisar con el equipo los cantones del SRI que no tienen DPA (p. ej. `SEVILLA DON
   BOSCO` y `BORBON`, que son parroquias) si se incluyen otras provincias.
