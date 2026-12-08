# Reglas de transformación y validación (v1)

Código: `src/transform/fuentes.py` (perfiles por fuente) y
`src/transform/Transformador.py` + `src/PipelineETL.py` (reglas comunes).

## Esquema común entre fuentes

Toda fuente se transforma a filas con estas columnas, guardadas como texto
hasta la carga:

| Columna | Tipo final | Regla |
|---|---|---|
| `codigo_dpa` | texto de 2, 4 o 6 dígitos | Código DPA del INEC; conserva ceros iniciales (`07`, `0701`); ningún segmento puede ser `00` |
| `territorio` | texto | Nombre oficial del territorio según el INEC |
| `provincia` | texto | Nombre de la provincia (para cantones y parroquias) |
| `anio` | entero 1900–2100 | Año de la observación |
| `valor` | número decimal finito | Solo en estructura **agregada** |
| `ruc` | texto de 13 dígitos | Solo en estructura **registro**; se cuentan RUC distintos por DPA y año |

## Reglas comunes (todas las fuentes)

| Código | Regla | Si no se cumple |
|---|---|---|
| R01 | Los nombres de columnas se normalizan: minúsculas, sin tildes, `ñ→n`, separadores `_` | — |
| R02 | No puede haber dos columnas con el mismo nombre tras normalizar | Error, carga cancelada |
| R03 | DPA y RUC nunca se convierten a número | Error |
| R04 | DPA con 2, 4 o 6 dígitos y sin segmento `00` | Error con fila y columna |
| R05 | Año entero entre 1900 y 2100 | Error con fila y columna |
| R06 | Valor numérico finito (acepta coma o punto decimal) | Error con fila y columna |
| R07 | Un mismo DPA y año no puede tener dos valores distintos | Error |
| R08 | Jerarquía territorial coherente (cantón dentro de su provincia, mismo nombre en todas las filas) | Error |
| R09 | Las dos fuentes deben compartir al menos un par DPA y año | Error de compatibilidad |

## Perfil INEC (`TransformadorINEC`)

| Código | Regla |
|---|---|
| I01 | En hojas por año (3.1–3.6), una columna `… - AAAA - Sexo` pasa a una fila por año. Se aceptan los prefijos `Estimaciones` (hasta 2022) y `Proyecciones` (desde 2023) |
| I02 | Se toma la fila de la categoría pedida (por defecto `Total`) y el sexo pedido (`Total`, `Hombre`, `Mujer`); las demás se cuentan como **filtradas** |
| I03 | En hojas con columna Año (x.7, x.8) se elige un indicador; si coincide con 0 o con varias columnas, error con la lista de opciones |
| I04 | Si la hoja tiene columna Área, hay que elegir `Urbano` o `Rural` |
| I05 | Se descarta la fila `Total Nacional` (filtrada) |
| I06 | Códigos que Excel guardó como número (`7`) se completan con ceros (`07`) |
| I07 | El código de cantón debe empezar por el código de su provincia |
| I08 | Valores nulos, no numéricos o fuera del rango `valor_min`–`valor_max` (por defecto ≥ 0) cancelan la carga |

## Perfil SRI (`TransformadorSRI`)

| Código | Regla | Clasificación |
|---|---|---|
| S00 | RUC, fecha, provincia y cantón no pueden estar vacíos | Rechazada |
| S01 | RUC de 13 dígitos | Rechazada si no |
| S02 | El año sale de `FECHA_INICIO_ACTIVIDADES` (`AAAA-MM-DD hh:mm:ss`, `AAAA-MM-DD`, `DD/MM/AAAA`) | Rechazada si la fecha es ilegible |
| S03 | Años anteriores a 1900 o futuros son fechas anómalas | Rechazada |
| S04 | Años fuera del rango pedido (`anio_min`, `anio_max`) | Filtrada |
| S05 | Estados (`ACTIVO`, `PASIVO`, `SUSPENDIDO`) y provincias opcionales | Filtrada |
| S06 | El DPA se asigna cruzando provincia + cantón con el catálogo del INEC, sin tildes ni espacios y con alias (`QUITO` → Distrito Metropolitano de Quito) | Rechazada si no hay coincidencia |
| S07 | Un RUC con varios establecimientos en el mismo cantón y año se cuenta una vez | Duplicado omitido |

## Indicadores de calidad que se registran

Por cada versión de fuente cargada (tabla `metrica_calidad`):
`completitud` (% de filas no rechazadas), `rechazadas_transformacion`,
`filtradas_transformacion`, `duplicados`, `territorios_sin_cruce` y
`observaciones_cargadas`.

## Bitácora de validación (desde la semana 10)

- Cada fila **rechazada** (reglas S00, S01, S02, S03, S06) se guarda en
  `error_ejecucion` con la fila del archivo, la columna, el valor original y la
  regla (`regla.codigo = validacion_S0x`). Se guardan hasta 100 filas por regla
  en cada ejecución; el total exacto queda en la métrica `rechazo_<motivo>`.
- Si hubo filas rechazadas, la ejecución queda en estado `parcial`. Si una
  regla cancela la carga, queda `fallida` y no se guarda ningún dato.
