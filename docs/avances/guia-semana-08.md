# Guía de la semana 8: transformación de las fuentes reales

**Rama:** `transformacion-inec-sri` (incluye todo lo de la semana 7)
**Entregable del plan:** reglas de transformación con validación de tipos y pruebas.

## 1. Qué hay en esta rama

- `src/transform/fuentes.py` convierte cada archivo real al formato común
  `codigo_dpa, territorio, provincia, anio, valor` (o `ruc`):
  - **`TransformadorINEC`**: en las hojas anchas (3.1 a 3.6) toma la fila
    `Total` y el sexo elegido, y convierte cada columna de año en una fila.
    En las hojas largas (3.7, 3.8) usa la columna `Año` y el indicador que
    indiques. Quita `Total Nacional` y valida los códigos DPA, los años y los
    números.
  - **`CatalogoDPA`**: arma la lista de cantones con su código a partir de la
    hoja del INEC.
  - **`TransformadorSRI`**: valida el RUC (13 dígitos), saca el año de
    `FECHA_INICIO_ACTIVIDADES` y asigna el código DPA buscando la provincia y
    el cantón en el catálogo del INEC. El SRI no trae código DPA, por eso
    **necesita la otra fuente INEC**.
- El tablero tiene un selector **Transformación** por fuente: genérica, INEC o SRI.
- Las filas descartadas se cuentan aparte:
  - **filtradas**: no son las que se pidieron (otra categoría, otro año u otro estado);
  - **rechazadas**: tienen datos inválidos (RUC mal formado, fecha imposible, cantón sin DPA).

## 2. Cómo funciona

```text
INEC hoja 3.3 ──► Extractor ──► TransformadorINEC ──► (DPA, año, población)
                                       │
                                       └──► CatalogoDPA (cantón → código DPA)
                                                 │
SRI CSV ───────► Extractor ──► TransformadorSRI ◄┘ ──► (DPA, año, RUC)
                                                          │
                          PipelineETL ◄───────────────────┘
                 cuenta RUC distintos por cantón y año,
                 cruza con la población y guarda en la base
```

## 3. Instalación

Si ya instalaste la semana 7, solo cambia de rama:

```powershell
cd C:\proyectos\practicum2-1borrado
git checkout transformacion-inec-sri
```

Si es una computadora nueva, sigue la sección 3 de la
[guía de la semana 7](guia-semana-07.md) cambiando la rama por
`transformacion-inec-sri`.

## 4. Qué poner en cada lugar

| Qué | Dónde |
|---|---|
| Catastro del SRI | `data\raw\SRI_RUC_Loja.csv` |
| Tabulados del INEC | `data\raw\Tabulados_Estimacion_Proyeccion_v2.xlsx` |

## 5. Cómo verlo funcionar

### a) Con las pruebas (lo principal de esta semana)

```powershell
.\.venv\Scripts\python.exe -m unittest -v tests.test_transformacion
```

Prueban la validación de tipos (DPA con ceros, años, números negativos, RUC),
los filtros y, si los archivos están en `data\raw`, la transformación real de
las dos fuentes.

### b) En el tablero con los archivos reales

Enciende el tablero y deja la terminal abierta:

```powershell
# Con PostgreSQL (opción A de la instalación):
.\.venv\Scripts\python.exe local.py web
# Sin PostgreSQL (opción B):
.\.venv\Scripts\python.exe -m streamlit run src\dashboard\app.py
```

Abre <http://localhost:8501>, pestaña **Integrar fuentes**, y llena:

| Campo | Fuente 1 | Fuente 2 |
|---|---|---|
| Fuente | Nueva fuente | Nueva fuente |
| Nombre | INEC Proyecciones | SRI Catastro RUC Loja |
| Publicador | INEC | SRI |
| URL o procedencia | página de descarga del INEC | página de datos abiertos del SRI |
| Licencia | la que indique la página | la que indique la página |
| Fecha de actualización | fecha en que descargaste el archivo | la misma |
| Estructura | **agregada** | **registro** |
| Código único del indicador | `inec_poblacion_total` | `sri_ruc_nuevos` |
| Nombre del indicador | Población total | RUC nuevos por año |
| Unidad | personas | contribuyentes |
| Archivo | `Tabulados_Estimacion_Proyeccion_v2.xlsx` | `SRI_RUC_Loja.csv` |
| Hoja de Excel | **3.3** | (no aparece) |
| Transformación | **INEC – tabulado de población** | **SRI – catastro RUC** |
| Opciones | Sexo: Total; Indicador y Área vacíos | Desde el año: 2010; Estados vacío |
| Renombrar columnas | `{}` | `{}` |

1. Pulsa **Validar compatibilidad**. Debe decir algo como
   `Compatibles: 1035 coincidencias por DPA y año` y mostrar el detalle.
2. Pulsa **Integrar las dos fuentes**. Tarda alrededor de un minuto. Se
   insertan unas **6 781 observaciones**.
3. Revisa los resultados:
   - **Datos**: las observaciones. Filtra por un código DPA, por ejemplo `1101` (Loja).
   - **Cruce territorial**: elige `inec_poblacion_total` y `sri_ruc_nuevos`,
     año 2024. Para Loja (1101) muestra 257 110 personas frente a unos 4 215 RUC nuevos.
   - **Monitoreo**: la ejecución, sus métricas (completitud, filas
     filtradas y rechazadas) y los errores.

Las coincidencias son más de 272 porque aquí no se filtra la provincia: el
SRI también trae establecimientos de Loja abiertos en otros cantones del país.

### c) Desde Python, sin el tablero

```powershell
.\.venv\Scripts\python.exe
```

```python
from src.extract.Extractor import Extractor
from src.transform.fuentes import TransformadorINEC, CatalogoDPA, TransformadorSRI
from src.rutas import DATA_RAW

inec = Extractor().leer_archivo(DATA_RAW / "Tabulados_Estimacion_Proyeccion_v2.xlsx", hoja="3.3")
r_inec = TransformadorINEC(sexo="Total").transformar(inec)
print(len(r_inec.filas), r_inec.filas[0])

catalogo = CatalogoDPA.desde_inec(inec)
sri = Extractor().leer_archivo(DATA_RAW / "SRI_RUC_Loja.csv")
r_sri = TransformadorSRI(catalogo, anio_min=2010, provincias=["LOJA"]).transformar(sri)
print(len(r_sri.filas), r_sri.filas_rechazadas, r_sri.filas_filtradas)
```

Debe imprimir:

```text
5746 {'codigo_dpa': '0101', 'territorio': 'Cuenca', 'provincia': 'Azuay', 'anio': '2010', 'valor': '508534'}
151948 46 113287
```

Es decir, 5 746 filas de población (221 cantones × 26 años) y 151 948
establecimientos válidos de Loja; 46 rechazados y 113 287 filtrados (abiertos
antes de 2010 o fuera de Loja). Escribe `exit()` para salir.

Para apagar todo: `Ctrl + C` en la terminal del tablero y, con PostgreSQL,
`.\.venv\Scripts\python.exe local.py detener`.

## 6. Problemas frecuentes

| Problema | Solución |
|---|---|
| `El perfil SRI necesita una fuente con perfil INEC` | La otra fuente debe usar la transformación INEC con una hoja cantonal (3.x) |
| `El perfil INEC produce estructura agregada` (o SRI, registro) | Corrige la Estructura: INEC agregada, SRI registro |
| `Usa códigos de indicador distintos` | Cada fuente debe tener su propio código |
| `0 coincidencias` | Revisa que la hoja sea 3.3 y que el sexo sea Total |
| Integrar tarda mucho | Es normal: son 265 281 filas del SRI. No cierres la pestaña |
| Error de la semana 7 | Revisa la tabla de problemas de la [guía de la semana 7](guia-semana-07.md) |
