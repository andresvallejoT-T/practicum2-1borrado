# Avance semana 9 (30 nov – 6 dic): carga idempotente

**Rama:** `semana-09-carga-idempotente` (sale de `transformacion-inec-sri`)
**Entregable del plan:** carga idempotente en la base de datos.

## Qué se hizo

1. **Tablas con SQLAlchemy.** `src/load/modelo.py` define las 10 tablas del
   diagrama E-R. El nuevo `python -m src.load.generar_ddl` genera
   `sql/01_esquema.sql` para PostgreSQL desde ese modelo, y una prueba avisa
   si el modelo y el SQL dejan de coincidir.
2. **Control de duplicados** (hash + clave natural + versión de fuente):
   - Cada archivo se identifica por su **hash SHA-256**
     (`version_fuente.hash_sha256` es único). Si se vuelve a cargar el mismo
     archivo, aunque tenga otro nombre, no se crea otra versión ni se insertan filas.
   - Cada observación tiene la **clave natural** (indicador, territorio, año,
     versión): `uq_observacion_version`.
   - Un archivo **modificado** crea una versión nueva. El cruce entre fuentes
     usa la última versión publicada, sin duplicar filas.
   - El mismo archivo con otra fecha de publicación se rechaza.
   - La carga es **atómica**: si una fuente falla, no se guarda nada de ninguna.
   - Cada archivo se archiva en `.local/archivos/<hash>.<extensión>`
     (copia local versionada, mitigación del riesgo "cambios de formato").
3. **Documento de reglas v1** (pendiente de la semana 8):
   [docs/reglas_transformacion.md](../reglas_transformacion.md).
4. **Planificación oficial** del grupo en `PLANIFICACION.md`, con el estado y la
   rama de cada semana.

## Evidencia

`tests/test_carga.py` (8 pruebas):

| Prueba | Resultado |
|---|---|
| Misma carga dos veces | 1.ª: 8 filas insertadas; 2.ª: 0, mismas versiones |
| Mismo contenido con otro nombre | 0 filas, sin versión nueva |
| Archivo modificado | Versión nueva; el cruce usa la nueva (3 RUC en lugar de 2) |
| Mismo archivo con otra fecha | Rechazado; la base no cambia |
| SQL sincronizado con el modelo | OK |
| **Archivos reales** (INEC 3.3 + SRI Loja) | 1.ª carga: 6 018 observaciones; 2.ª: 0 |

## Cómo mostrarlo

```powershell
.\.venv\Scripts\python.exe -m unittest -v tests.test_carga
.\.venv\Scripts\python.exe -m src.load.generar_ddl
```

Con PostgreSQL local (`local.py iniciar`), puedes cargar dos veces desde el
tablero (`local.py web`) y revisar en pgAdmin que las tablas `version_fuente` y
`observacion` no crecen la segunda vez.
