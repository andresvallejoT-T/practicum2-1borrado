# Guía de la semana 10: pipeline completo con bitácora

**Rama:** `semana-10-validacion-cli` (incluye las semanas 7, 8 y 9)
**Entregable del plan:** pipeline ETL de extremo a extremo con registro de ejecuciones.

## 1. Qué hay en esta rama

- **Un solo comando** ejecuta todo el ETL (`src/cli.py`) a partir de un
  archivo de configuración (`config/etl_loja.json`). Ya no hace falta llenar
  el tablero a mano.
- **Reglas de validación**: nulos, rangos, tipos y duplicados (ver
  [docs/reglas_transformacion.md](../reglas_transformacion.md)). Las filas que
  no cumplen se rechazan y se registran; no detienen la carga.
- **Bitácora** de cada ejecución en la base:
  - `ejecucion`: inicio, fin, duración, estado (`exitosa`, `parcial` si hubo
    rechazos, `fallida`) y filas leídas, cargadas y rechazadas;
  - `error_ejecucion`: cada fila rechazada con la fila de origen, la columna,
    el valor y la regla (hasta 100 por regla);
  - `metrica_calidad`: completitud, filtradas, rechazadas por motivo, etc.;
  - y una bitácora de texto en `.local\logs\etl.log`.
- **Ejecución programada** cada día con el Programador de tareas de Windows
  (`scripts\08_programar_etl.ps1`).

## 2. Cómo funciona

```text
config\etl_loja.json ──► src.cli validar   (revisa sin guardar nada)
                     └─► src.cli ejecutar  ──► Extraer ─► Transformar + validar ─► Cargar
                                                                │                    │
                                                   error_ejecucion        observacion, version_fuente
                                                                └──── ejecucion, metrica_calidad
                                                                           │
                              src.cli estado · tablero (Monitoreo) · API /api/v1/ejecuciones
```

## 3. Instalación

```powershell
cd C:\proyectos\practicum2-1borrado
git checkout semana-10-validacion-cli
```

Si es una computadora nueva, instala con la opción A de la
[guía de la semana 7](guia-semana-07.md#3-instalación-una-sola-vez-por-computadora).
Los comandos `local.py` necesitan PostgreSQL. Los comandos `python -m src.cli`
funcionan también sin PostgreSQL: en ese caso guardan en `opendata_etl.db` (SQLite).

## 4. Qué poner en cada lugar

| Qué | Dónde |
|---|---|
| Catastro del SRI | `data\raw\SRI_RUC_Loja.csv` |
| Tabulados del INEC | `data\raw\Tabulados_Estimacion_Proyeccion_v2.xlsx` |
| Configuración del pipeline | `config\etl_loja.json` |

Campos de cada fuente en `config\etl_loja.json`:

| Campo | Qué poner | Valor actual |
|---|---|---|
| `nombre` | Nombre de la fuente | INEC Estimaciones y Proyecciones de Población / SRI Catastro RUC Loja |
| `archivo` | Ruta relativa a la raíz del proyecto | `data/raw/...` |
| `hoja` | Solo Excel: hoja a leer | `3.3` |
| `metadatos.url_descarga` | Página exacta de descarga | **Por completar** (hoy es la portada del sitio) |
| `metadatos.licencia` | Licencia publicada | **Por completar** |
| `metadatos.fecha_actualizacion` | Fecha oficial de publicación (AAAA-MM-DD) | 2026-11-11 (fecha de descarga) |
| `metadatos.estructura` | `agregada` (INEC) o `registro` (SRI) | ya puesto |
| `metadatos.indicador_codigo` | Código único del indicador | `inec_poblacion_total`, `sri_ruc_nuevos` |
| `transformacion` | Perfil y filtros | INEC: sexo Total, valor ≥ 0. SRI: desde 2010, solo provincia LOJA |

Si cambias `fecha_actualizacion` después de cargar un archivo, la siguiente
carga de ese mismo archivo se rechaza (ver la semana 9).

## 5. Cómo verlo funcionar

### a) Ejecutar el ETL desde la terminal (lo principal de esta semana)

Con PostgreSQL, `local.py etl` enciende la base y pasa el resto al CLI:

```powershell
.\.venv\Scripts\python.exe local.py etl validar  --config config\etl_loja.json
.\.venv\Scripts\python.exe local.py etl ejecutar --config config\etl_loja.json
.\.venv\Scripts\python.exe local.py etl estado
```

Sin PostgreSQL (SQLite), cambia `local.py etl` por `-m src.cli`:

```powershell
.\.venv\Scripts\python.exe -m src.cli validar  --config config\etl_loja.json
.\.venv\Scripts\python.exe -m src.cli ejecutar --config config\etl_loja.json
.\.venv\Scripts\python.exe -m src.cli estado --ultimas 5
```

Resultado esperado con la base vacía:

| Comando | Qué debe decir |
|---|---|
| `validar` | Compatibles: **272** coincidencias DPA/año; 5 746 observaciones del INEC y 272 del SRI. No guarda nada |
| `ejecutar` (1.ª vez) | Ejecución **parcial**: 266 608 filas extraídas, **6 018** insertadas, **46** rechazadas |
| `ejecutar` (2.ª vez) | **0** insertadas: el archivo ya estaba cargado |
| `estado` | Tabla de ejecuciones (id, estado, segundos, filas) y métricas de calidad de la última |

Es `parcial` y no `exitosa` porque 46 establecimientos tienen fechas de inicio
imposibles (por ejemplo, 1548-11-18). Se rechazan con la regla S03 y el resto se carga.

Códigos de salida, útiles en scripts: `0` exitosa o parcial, `1` fallida,
`2` configuración inválida. Para verlo: `echo $LASTEXITCODE`.

La bitácora de texto está en `.local\logs\etl.log`:

```powershell
Get-Content .local\logs\etl.log -Tail 20
```

### b) Ver la bitácora en el tablero

```powershell
.\.venv\Scripts\python.exe local.py web
```

En <http://localhost:8501>:

- **Monitoreo**: ejecuciones con su estado, métricas de calidad y errores
  (fila, columna, valor y regla de cada rechazo).
- **Cruce territorial**: indicadores `inec_poblacion_total` y
  `sri_ruc_nuevos`, año 2024; muestra los 16 cantones de Loja (1101 a 1116).
- **Datos** y **Catálogo**: las observaciones y las versiones cargadas.

### c) Consultar por la API

En otra terminal:

```powershell
.\.venv\Scripts\python.exe local.py api
```

Abre <http://localhost:8000/docs> para probar cada ruta desde el navegador.

| Ruta | Qué devuelve |
|---|---|
| `/health` | Estado del servicio y de la base |
| `/api/v1/ejecuciones` | Bitácora de ejecuciones |
| `/api/v1/errores` | Filas rechazadas con su regla |
| `/api/v1/metricas` | Métricas de calidad |
| `/api/v1/fuentes`, `/versiones`, `/indicadores`, `/territorios`, `/reglas` | Catálogos |
| `/api/v1/observaciones?codigo_dpa=1101&anio=2024` | Datos filtrados |
| `/api/v1/cruce?indicador_a=inec_poblacion_total&indicador_b=sri_ruc_nuevos&anio=2024` | Cruce por cantón (Loja: 257 110 personas y 4 215 RUC nuevos) |

### d) Programar la ejecución diaria

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\08_programar_etl.ps1 -Hora 02:00
```

Crea la tarea **OpenData ETL** en el Programador de tareas, que ejecuta
`local.py etl ejecutar --config config\etl_loja.json` todos los días. Solo
corre si tu sesión de Windows está abierta y no pide permisos de administrador.

- Para probarla ya: abre *Programador de tareas*, busca **OpenData ETL** y pulsa
  *Ejecutar*. Luego revisa `local.py etl estado`.
- Opciones: `-Config` (otro JSON) y `-Nombre` (otro nombre de tarea).
- Para quitarla:

  ```powershell
  powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\08_programar_etl.ps1 -Quitar
  ```

En Linux o macOS, lo equivalente es una línea de cron:

```bash
0 2 * * * cd /ruta/opendata-etl && .venv/bin/python -m src.cli ejecutar --config config/etl_loja.json
```

### e) Pruebas

```powershell
.\.venv\Scripts\python.exe -m unittest discover -v tests
```

Son 60 pruebas; una se omite si no hay PostgreSQL (la de concurrencia).

### Apagar

`Ctrl + C` en las terminales del tablero y de la API, y después:

```powershell
.\.venv\Scripts\python.exe local.py detener
```

## 6. Problemas frecuentes

| Problema | Solución |
|---|---|
| Salida `2` y `Configuración inválida` en la bitácora | Revisa el JSON: comas, comillas y que existan los archivos de `archivo` |
| `No hay ejecuciones registradas` | Aún no se ejecutó `ejecutar` en esa base (PostgreSQL y SQLite son bases distintas) |
| `estado` no muestra lo que cargué en el tablero | Usa `local.py etl estado` si el tablero corre con `local.py web` |
| La tarea programada no corre | Tu sesión debe estar abierta a esa hora; revisa *Historial* en el Programador de tareas |
| Puerto 8000 u 8501 ocupado | Cierra la otra terminal que lo usa o reinicia la computadora |
| Otros errores | Revisa las guías de las semanas [7](guia-semana-07.md), [8](guia-semana-08.md) y [9](guia-semana-09.md) |
