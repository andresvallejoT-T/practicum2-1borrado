# Catálogo de fuentes

Los archivos se colocan en `data/raw/` (ignorado por git por su tamaño).

## 1. SRI – Catastro RUC de Loja

| Campo | Valor |
|---|---|
| Archivo | `SRI_RUC_Loja.csv` (≈ 88 MB) |
| Publicador | Servicio de Rentas Internas (SRI) |
| Formato | CSV, separador `|`, UTF-8 |
| Filas | 265 281 establecimientos (206 656 RUC distintos) |
| Granularidad | Un registro por **establecimiento** de un contribuyente |
| Lectura | `Extractor().leer_archivo(DATA_RAW / "SRI_RUC_Loja.csv")` (~3 s) |

Columnas: `NUMERO_RUC`, `RAZON_SOCIAL`, `CODIGO_JURISDICCION`,
`ESTADO_CONTRIBUYENTE`, `CLASE_CONTRIBUYENTE`, `FECHA_INICIO_ACTIVIDADES`,
`FECHA_ACTUALIZACION`, `FECHA_SUSPENSION_DEFINITIVA`,
`FECHA_REINICIO_ACTIVIDADES`, `OBLIGADO`, `TIPO_CONTRIBUYENTE`,
`NUMERO_ESTABLECIMIENTO`, `NOMBRE_FANTASIA_COMERCIAL`, `ESTADO_ESTABLECIMIENTO`,
`DESCRIPCION_PROVINCIA_EST`, `DESCRIPCION_CANTON_EST`,
`DESCRIPCION_PARROQUIA_EST`, `CODIGO_CIIU`, `ACTIVIDAD_ECONOMICA`,
`AGENTE_RETENCION`, `ESPECIAL`.

Transformación: perfil `sri` (`TransformadorSRI` en `src/transform/fuentes.py`).

Observaciones para la transformación:

- **No trae código DPA**, solo nombres en mayúsculas y sin tildes
  (`LOJA`, `CATAMAYO`…). El DPA se obtiene cruzando provincia + cantón con la
  tabla del INEC (los 16 cantones de Loja coinciden por nombre normalizado).
- **No trae una columna de año**: hay que derivarla, por ejemplo de
  `FECHA_INICIO_ACTIVIDADES` (formato `AAAA-MM-DD hh:mm:ss`). Hay fechas
  anómalas (años 1548, 1705…) que deben filtrarse.
- ~8 000 establecimientos están fuera de la provincia de Loja (Quito, Cuenca…);
  8 combinaciones provincia/cantón no coinciden con el INEC
  (p. ej. `QUITO` frente a `Distrito Metropolitano de Quito`) y 5 filas tienen
  provincia `ELECTRONICO`.
- El RUC es texto de 13 dígitos (no convertir a número).

## 2. INEC – Estimaciones y proyecciones de población (Revisión 2024)

| Campo | Valor |
|---|---|
| Archivo | `Tabulados_Estimacion_Proyeccion_v2.xlsx` (≈ 56 MB) |
| Publicador | Instituto Nacional de Estadística y Censos (INEC) |
| Formato | Excel, 39 hojas de tabulados con encabezados combinados |
| Lectura | `Extractor().leer_archivo(ruta, hoja="3.7")` |

Hojas útiles para cruzar con el SRI (nivel cantonal):

| Hoja | Contenido | Filas leídas | Forma |
|---|---|---|---|
| `3.1` | Edad simple por sexo, cantonal 2010-2035 | 22 543 | ancha: una columna por año × sexo |
| `3.3` | Etapas de vida por sexo, cantonal 2010-2035 | 1 327 | ancha |
| `3.7` | Indicadores demográficos, cantonal 2010-2035 | 5 746 | larga por año (columna `Año`) |
| `2.7` | Indicadores demográficos, provincial 1990-2035 | 1 104 | larga por año |

Las hojas `Índice`, `Metadatos`, `Guía Gráficos` y las de gráficos
(`x.9`–`x.12`) no son tablas de datos.

Transformación: perfil `inec` (`TransformadorINEC` en `src/transform/fuentes.py`).

Observaciones para la transformación:

- Trae `Código Provincia` (2 dígitos) y `Código Cantón` (4 dígitos) como texto
  con ceros iniciales: sirven directamente como `codigo_dpa`.
- Las hojas 3.1–3.6 están en **formato ancho** (`Estimaciones - 2010 - Total`,
  `Estimaciones - 2011 - Total`…): hay que despivotarlas a filas
  (`codigo_dpa`, `anio`, `valor`).
- Incluyen filas de subtotal (`Edad = Total`) y una fila final
  `Total Nacional`: deben filtrarse para no duplicar cifras.
- Los valores están al 30 de junio de cada año.
- Desde 2023 las columnas se llaman `Proyecciones - AAAA - …` en lugar de
  `Estimaciones - AAAA - …`. El transformador acepta ambos nombres.
