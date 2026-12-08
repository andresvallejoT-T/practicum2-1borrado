# Guía de la semana 9: carga idempotente en la base de datos

**Rama:** `semana-09-carga-idempotente` (incluye las semanas 7 y 8)
**Entregable del plan:** carga idempotente en PostgreSQL.

## 1. Qué hay en esta rama

- **Diez tablas** definidas con SQLAlchemy en `src/load/modelo.py`
  (fuente, version_fuente, indicador, territorio, observacion, ejecuciones,
  métricas y errores). `python -m src.load.generar_ddl` escribe el SQL
  equivalente en `sql/01_esquema.sql`.
- **Carga idempotente**: cargar el mismo archivo dos veces no duplica nada.
  - Cada archivo se identifica por su **huella SHA-256**. Si el contenido ya se
    cargó, aunque el archivo tenga otro nombre, no se crea una versión nueva.
  - Cada observación es única por (indicador, territorio, año, versión).
  - Un archivo **modificado** crea una versión nueva y el cruce usa la última.
  - La carga es **atómica**: si una fuente falla, no se guarda nada.
  - Cada archivo cargado se copia en `.local\archivos\<hash>.<extensión>`.
- Las reglas de transformación documentadas en
  [docs/reglas_transformacion.md](../reglas_transformacion.md).

## 2. Cómo funciona

```text
archivo ──► SHA-256 ──► ¿ya existe esa versión? ── sí ──► 0 filas nuevas
                               │
                               no
                               ▼
              version_fuente nueva ──► observaciones (clave única)
                                          │
                     todo en una sola transacción (las dos fuentes o nada)
```

## 3. Instalación

Esta semana conviene usar **PostgreSQL** (opción A) para ver las tablas.

```powershell
cd C:\proyectos\practicum2-1borrado
git checkout semana-09-carga-idempotente
```

- Si ya instalaste la opción A, no hace falta nada más.
- Si usaste la opción B o es una computadora nueva, ejecuta la opción A de la
  [guía de la semana 7](guia-semana-07.md#3-instalación-una-sola-vez-por-computadora):

  ```powershell
  powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\00_instalar_todo.ps1
  ```

  Crea PostgreSQL en `.local\pgsql`, el usuario y la base `opendata` en el
  puerto **55432**, las tablas y la conexión **OpenData local** en pgAdmin.
  La contraseña se genera sola y se guarda en `.local\conexion.json`.

## 4. Qué poner en cada lugar

| Qué | Dónde |
|---|---|
| Catastro del SRI | `data\raw\SRI_RUC_Loja.csv` |
| Tabulados del INEC | `data\raw\Tabulados_Estimacion_Proyeccion_v2.xlsx` |
| Base PostgreSQL y credenciales | `.local\` (las crea el instalador; no la borres ni la subas a GitHub) |

## 5. Cómo verlo funcionar

### a) Con las pruebas

```powershell
.\.venv\Scripts\python.exe -m unittest -v tests.test_carga
```

| Prueba | Resultado esperado |
|---|---|
| Misma carga dos veces | 1.ª: 8 filas; 2.ª: 0 y las mismas versiones |
| Mismo contenido con otro nombre | 0 filas, sin versión nueva |
| Archivo modificado | Versión nueva; el cruce usa la nueva |
| Mismo archivo con otra fecha | Rechazado; la base no cambia |
| SQL sincronizado con el modelo | OK |
| Archivos reales (INEC 3.3 + SRI de Loja) | 1.ª carga: 6 018 observaciones; 2.ª: 0 |

Las pruebas usan bases temporales: no tocan tus datos.

### b) En el tablero: cargar dos veces

```powershell
.\.venv\Scripts\python.exe local.py web
```

`local.py web` enciende PostgreSQL y abre el tablero en <http://localhost:8501>.

1. En **Integrar fuentes**, llena las dos fuentes reales como en la
   [guía de la semana 8](guia-semana-08.md#b-en-el-tablero-con-los-archivos-reales)
   y pulsa **Integrar las dos fuentes**. Aparece:
   `Carga completa: 6781 observaciones nuevas; …`
   (si ya habías cargado esos mismos archivos, sale 0 desde la primera vez).
2. Sin cambiar nada, pulsa **Integrar las dos fuentes** otra vez. Ahora dice
   `Carga completa: 0 observaciones nuevas; …`. Eso es la idempotencia.
3. En **Catálogo → Versiones de archivos** sigue habiendo **una** versión por
   archivo, con su hash.
4. Prueba también a subir el mismo CSV del SRI con otro nombre de archivo:
   tampoco se crea una versión nueva.

### c) En la base de datos

**Con pgAdmin**: ábrelo, entra en *Practicum → OpenData local → Databases →
opendata*, abre **Query Tool** y pega el contenido de
`sql\02_consultas_verificacion.sql` o `sql\03_consultas_relacionales.sql`. Ejecuta
con `F5`.

**Sin pgAdmin**, desde la terminal:

```powershell
.\.venv\Scripts\python.exe local.py sql
```

Consultas útiles para comprobar que no hay duplicados:

```sql
SELECT count(*) FROM version_fuente;   -- no cambia en la segunda carga
SELECT count(*) FROM observacion;      -- tampoco
SELECT indicador_id, territorio_id, anio, version_fuente_id, count(*)
FROM observacion GROUP BY 1, 2, 3, 4 HAVING count(*) > 1;  -- debe salir vacío
```

### d) Regenerar el esquema SQL

```powershell
.\.venv\Scripts\python.exe -m src.load.generar_ddl
git diff sql\01_esquema.sql
```

Si `git diff` no muestra cambios, el SQL coincide con el modelo.

### Apagar

`Ctrl + C` en la terminal del tablero y después:

```powershell
.\.venv\Scripts\python.exe local.py detener
```

## 6. Problemas frecuentes

| Problema | Solución |
|---|---|
| `Existe pgdata pero falta conexion.json` | Se borró `.local\conexion.json`. Restáuralo; las credenciales no se regeneran |
| pgAdmin no muestra *OpenData local* | Cierra pgAdmin y ejecuta `.\scripts\03_pgadmin.ps1` |
| `connection refused` en el puerto 55432 | Enciende la base con `.\.venv\Scripts\python.exe local.py iniciar` |
| `Este archivo ya está registrado con otra fuente o fecha de publicación` | Usa el mismo nombre de fuente y la fecha con la que lo cargaste la primera vez |
| Quiero empezar con la base vacía | Apaga la base y borra `.local\pgdata`, `.local\conexion.json` y `.local\archivos`; luego ejecuta `.\scripts\04_crear_base.ps1` |
