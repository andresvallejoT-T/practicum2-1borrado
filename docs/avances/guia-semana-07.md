# Guía de la semana 7: extractor de CSV y Excel

**Rama:** `reestructura-extractor-excel`
**Entregable del plan:** extractor funcional para las dos fuentes.

## 1. Qué hay en esta rama

- El proyecto ordenado en la estructura `opendata-etl`:
  `src/extract`, `src/transform`, `src/load`, `src/api`, `src/dashboard`,
  `data/raw`, `docs`, `sql` y `tests`.
- Un **extractor** (`src/extract/Extractor.py`) que lee:
  - **CSV**: detecta el separador (`,` `;` tab o `|`) y la codificación (UTF-8 o Windows-1252).
  - **Excel `.xlsx`**: se elige la hoja, se detecta dónde empieza la tabla, se
    unen los encabezados de varias filas combinadas
    (`Estimaciones - 2010 - Hombre`) y se omiten las notas al pie.
- El tablero acepta CSV y Excel y muestra un selector de hoja.
- Un comando para probar la extracción en la terminal: `python -m src.extract`.

**Límite de esta semana:** el programa **extrae** los dos archivos reales, pero
todavía no los transforma. Si intentas integrarlos en el tablero, la validación
avisa que falta el código DPA. Eso se resuelve en la semana 8.

## 2. Cómo funciona

```text
data/raw/SRI_RUC_Loja.csv ───────────────┐
                                         ├─► Extractor ─► lista de filas {columna: valor}
data/raw/Tabulados_...xlsx (hoja 3.3) ───┘
```

Las dos fuentes salen con la misma forma: una fila por registro y los
valores como texto. Así la transformación no depende del formato de origen.

## 3. Instalación (una sola vez por computadora)

1. Instala [Git](https://git-scm.com/downloads/win) y
   [Python](https://www.python.org/downloads/windows/) **de 64 bits, versión
   3.11 a 3.14**, marcando *Add python.exe to PATH*.
2. Clona el proyecto en una **ruta corta**. Si la ruta es muy larga, Windows
   no deja cargar las librerías de pandas.

   ```powershell
   mkdir C:\proyectos -Force; cd C:\proyectos
   git clone https://github.com/andresvallejoT-T/practicum2-1borrado.git
   cd practicum2-1borrado
   git checkout reestructura-extractor-excel
   ```

3. Elige cómo instalarlo:

   **Opción A, completa con PostgreSQL (recomendada para presentar).**
   Instala Python, PostgreSQL 17 portátil (dentro de `.local`, no toca otros
   programas), crea la base y carga una demo. Tarda entre 5 y 10 minutos la
   primera vez.

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\00_instalar_todo.ps1 -ConDemo
   ```

   Agrega `-SinPgAdmin` si no quieres instalar pgAdmin. Al final debe decir
   `Preparacion completada`.

   **Opción B, rápida sin PostgreSQL.** Solo instala Python y las librerías;
   los datos se guardan en el archivo `opendata_etl.db` (SQLite).

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\01_dependencias.ps1
   ```

   Al final debe decir `No broken requirements found`.

## 4. Qué poner en cada lugar

| Qué | Dónde |
|---|---|
| Catastro del SRI | `data\raw\SRI_RUC_Loja.csv` |
| Tabulados del INEC | `data\raw\Tabulados_Estimacion_Proyeccion_v2.xlsx` |

`data/raw/` no se sube a GitHub porque los archivos pesan 88 y 56 MB. Cada
integrante los copia ahí.

## 5. Cómo verlo funcionar

### a) En la terminal (lo principal de esta semana)

```powershell
.\.venv\Scripts\python.exe -m src.extract data\raw\SRI_RUC_Loja.csv
.\.venv\Scripts\python.exe -m src.extract data\raw\Tabulados_Estimacion_Proyeccion_v2.xlsx --hojas
.\.venv\Scripts\python.exe -m src.extract data\raw\Tabulados_Estimacion_Proyeccion_v2.xlsx --hoja 3.3
```

Deberías ver:

| Archivo | Filas | Columnas | Tiempo aprox. |
|---|---|---|---|
| SRI (CSV) | 265 281 | 21 (`NUMERO_RUC`, `RAZON_SOCIAL`, …) | 3–4 s |
| INEC hoja 3.3 | 1 327 | 83 (`Código Provincia`, …, `Estimaciones - 2010 - Total`, …) | 1 s |
| INEC hoja 3.1 | 22 543 | 83 | 10 s |

Si no indicas la hoja, el programa lista las 39 hojas del libro y pide una.

### b) Con las pruebas

```powershell
.\.venv\Scripts\python.exe -m unittest -v tests.test_extractor
```

Incluye una prueba con los archivos reales, que se omite si no están en `data\raw`.

### c) En el tablero (opcional esta semana)

Enciéndelo según la opción que instalaste y deja la terminal abierta:

```powershell
# Opción A (PostgreSQL):
.\.venv\Scripts\python.exe local.py web
# Opción B (SQLite):
.\.venv\Scripts\python.exe -m streamlit run src\dashboard\app.py
```

Abre <http://localhost:8501>. Para ver el flujo completo usa los ejemplos
sintéticos (en *Descargar ejemplos sintéticos para probar*):

| Campo | Fuente 1 | Fuente 2 |
|---|---|---|
| Nombre | Demo INEC | Demo SRI |
| Publicador / URL / Licencia | cualquier texto | cualquier texto |
| Fecha de actualización | 2026-11-26 | 2026-11-26 |
| Estructura | agregada | registro |
| Código del indicador | demo_poblacion | demo_ruc |
| Nombre del indicador / Unidad | Población ficticia / personas | Contribuyentes ficticios / contribuyentes |
| Archivo | `data\ejemplos\poblacion_demo.csv` | `data\ejemplos\ruc_demo.csv` |

Pulsa **Validar compatibilidad** y luego **Integrar las dos fuentes**. Para
cerrar el tablero, presiona `Ctrl + C` en la terminal. Con la opción A, apaga
PostgreSQL al terminar:

```powershell
.\.venv\Scripts\python.exe local.py detener
```

## 6. Problemas frecuentes

| Problema | Solución |
|---|---|
| `DLL load failed … nombre demasiado largo` | Clona el proyecto en una ruta corta como `C:\proyectos` |
| `py` no encuentra Python 3.11 | El script usa la primera versión instalada entre 3.11 y 3.14 |
| `No existe el archivo` | Revisa el nombre exacto en `data\raw` |
| `tiene 39 hojas; indica cuál leer` | Agrega `--hoja 3.3` (o la hoja que necesites) |
| `.xls no está soportado` | Abre el archivo en Excel y guárdalo como `.xlsx` |
| Puerto 8501 ocupado | `... streamlit run src\dashboard\app.py --server.port 8502` |
