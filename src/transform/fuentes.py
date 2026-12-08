"""Transformación de las fuentes reales al formato que carga el pipeline.

El pipeline espera filas con estas columnas (todas como texto):

- agregada: codigo_dpa, territorio, provincia, anio, valor
- registro: codigo_dpa, territorio, provincia, anio, ruc

TransformadorINEC convierte una hoja del tabulado de Estimaciones y
Proyecciones (formato ancho por año o largo con columna Año).
TransformadorSRI convierte el catastro RUC: deriva el año de una fecha y
asigna el código DPA cruzando provincia + cantón con el catálogo del INEC.

Los errores de estructura (faltan columnas, indicador ambiguo, tipos
inválidos en el INEC) lanzan ErrorTransformacion. Las filas sueltas se
cuentan por motivo en dos grupos:

- `filtradas`: se descartan a propósito (otra categoría, otra área, años o
  estados fuera de lo pedido, fila Total Nacional).
- `rechazos`: datos inválidos (RUC mal formado, fecha ilegible o anómala,
  cantón sin código DPA). Afectan la métrica de completitud.
"""
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
import re
from typing import Any, Iterable, Mapping

from src.transform.Transformador import Transformador

Fila = Mapping[str, Any]

ANIO_MIN, ANIO_MAX = 1900, 2100


class ErrorTransformacion(ValueError):
    def __init__(self, mensaje, fila=None, columna=None, valor=None):
        super().__init__(mensaje)
        self.fila = fila
        self.columna = columna
        self.valor = str(valor) if valor is not None else None


# Reglas de validación cuyas filas rechazadas se registran en la bitácora
# (tabla error_ejecucion). motivo -> (código, nombre, descripción).
REGLAS_RECHAZO = {
    "campo_nulo": ("S00", "Campos obligatorios", "RUC, fecha, provincia y cantón deben tener valor"),
    "ruc_invalido": ("S01", "RUC de 13 dígitos", "El RUC debe tener exactamente 13 dígitos"),
    "fecha_invalida": ("S02", "Fecha legible", "La fecha debe tener formato AAAA-MM-DD [hh:mm:ss] o DD/MM/AAAA"),
    "fecha_anomala": ("S03", "Fecha plausible", "El año debe estar entre 1900 y el año actual"),
    "canton_sin_dpa": ("S06", "Cantón con código DPA", "Provincia y cantón deben existir en el catálogo del INEC"),
}

# Para no llenar la bitácora: se guarda el detalle de las primeras filas de
# cada motivo; el total siempre queda en las métricas.
MAX_DETALLES_POR_MOTIVO = 100


@dataclass(frozen=True)
class DetalleRechazo:
    motivo: str
    fila: int | None
    columna: str | None
    valor: str | None


@dataclass
class ResultadoTransformacion:
    filas: list[dict[str, str]]
    filas_entrada: int
    rechazos: Counter = field(default_factory=Counter)
    filtradas: Counter = field(default_factory=Counter)
    detalles: list[DetalleRechazo] = field(default_factory=list)

    def rechazar(self, motivo: str, fila: int | None = None, columna: str | None = None,
                 valor: Any = None) -> None:
        if motivo not in REGLAS_RECHAZO:
            raise ValueError(f"Motivo de rechazo sin regla: {motivo}")
        self.rechazos[motivo] += 1
        if self.rechazos[motivo] <= MAX_DETALLES_POR_MOTIVO:
            texto = None if valor is None else str(valor)[:500]
            self.detalles.append(DetalleRechazo(motivo, fila, columna, texto))

    @property
    def filas_rechazadas(self) -> int:
        return sum(self.rechazos.values())

    @property
    def filas_filtradas(self) -> int:
        return sum(self.filtradas.values())


# --------------------------------------------------------------- utilidades
def normalizar(texto: Any) -> str:
    """'Santo Domingo De Los Tsáchilas' -> 'santo_domingo_de_los_tsachilas'."""
    return Transformador._nombre_columna(str(texto or ""))


def clave_nombre(texto: Any) -> str:
    """Clave para comparar nombres de territorios entre fuentes.

    Quita lo que va entre paréntesis y todos los separadores, para que
    'RIO VERDE' = 'Rioverde' y 'Alfredo Baquerizo Moreno (Jujan)' =
    'ALFREDO BAQUERIZO MORENO'.
    """
    sin_parentesis = re.sub(r"\(.*?\)", " ", str(texto or ""))
    return normalizar(sin_parentesis).replace("_", "")


def codigo_dpa(valor: Any, digitos: int, fila: int, columna: str) -> str:
    """Valida un código DPA y recupera ceros iniciales perdidos en Excel."""
    texto = str(valor if valor is not None else "").strip()
    if texto.endswith(".0"):
        texto = texto[:-2]
    if not texto.isdigit() or len(texto) > digitos:
        raise ErrorTransformacion(f"Código DPA inválido ({digitos} dígitos)", fila, columna, valor)
    texto = texto.zfill(digitos)
    if any(texto[i:i + 2] == "00" for i in range(0, digitos, 2)):
        raise ErrorTransformacion("Código DPA con segmento 00", fila, columna, valor)
    return texto


def entero_anio(valor: Any, fila: int, columna: str) -> int:
    texto = str(valor if valor is not None else "").strip()
    if not re.fullmatch(r"[0-9]{4}", texto) or not ANIO_MIN <= int(texto) <= ANIO_MAX:
        raise ErrorTransformacion(f"Año debe ser un entero entre {ANIO_MIN} y {ANIO_MAX}",
                                  fila, columna, valor)
    return int(texto)


def numero(valor: Any, fila: int, columna: str, minimo: Decimal | int | None = None,
           maximo: Decimal | int | None = None) -> Decimal:
    if valor is None or not str(valor).strip():
        raise ErrorTransformacion("Valor nulo", fila, columna)
    try:
        resultado = Decimal(str(valor).strip().replace(",", "."))
    except (InvalidOperation, AttributeError):
        raise ErrorTransformacion("Valor numérico inválido", fila, columna, valor) from None
    if not resultado.is_finite():
        raise ErrorTransformacion("Valor numérico no finito", fila, columna, valor)
    if minimo is not None and resultado < minimo:
        raise ErrorTransformacion(f"Valor fuera de rango: menor que {minimo}", fila, columna, valor)
    if maximo is not None and resultado > maximo:
        raise ErrorTransformacion(f"Valor fuera de rango: mayor que {maximo}", fila, columna, valor)
    return resultado


def texto_decimal(valor: Decimal) -> str:
    """Decimal -> texto sin notación científica ni ceros sobrantes."""
    texto = format(valor.normalize(), "f")
    return texto if texto != "-0" else "0"


def buscar_columna(columnas: Iterable[str], *candidatas: str, requerida: bool = True) -> str | None:
    """Devuelve la columna original cuyo nombre normalizado coincide."""
    por_nombre = {normalizar(c): c for c in columnas}
    for candidata in candidatas:
        if normalizar(candidata) in por_nombre:
            return por_nombre[normalizar(candidata)]
    if requerida:
        raise ErrorTransformacion(f"Falta la columna {candidatas[0]!r}", columna=candidatas[0])
    return None


# --------------------------------------------------------------------- INEC
COLUMNA_ANUAL = re.compile(r"^(?:.* - )?(\d{4}) - (hombre|mujer|total)$", re.IGNORECASE)
SEXOS = {"total": "total", "hombre": "hombre", "hombres": "hombre", "mujer": "mujer",
         "mujeres": "mujer", "ambos_sexos": "total"}


class TransformadorINEC:
    """Hoja del tabulado INEC -> filas agregadas (codigo_dpa, anio, valor).

    Hojas anchas (1.x-3.6: una columna por año y sexo): se toma la fila cuya
    categoría (Edad / Etapa de vida / Grupo) es `categoria` (por defecto
    'Total') y la columna del `sexo` indicado.

    Hojas largas (x.7, x.8: columna Año): `indicador` es el final del nombre
    de la columna, p. ej. 'Razón de Dependencia Total' o
    'Edad Media - Ambos Sexos'.

    Si la hoja tiene columna Área (Urbano/Rural) hay que indicar `area`.
    """

    def __init__(self, sexo: str = "Total", categoria: str = "Total",
                 indicador: str | None = None, area: str | None = None,
                 valor_min: float | None = 0, valor_max: float | None = None) -> None:
        if normalizar(sexo) not in SEXOS:
            raise ErrorTransformacion(f"Sexo no reconocido: {sexo!r} (usa Total, Hombre o Mujer)")
        self.sexo = SEXOS[normalizar(sexo)]
        self.categoria = categoria
        self.indicador = indicador
        self.area = area
        self.valor_min = None if valor_min is None else Decimal(str(valor_min))
        self.valor_max = None if valor_max is None else Decimal(str(valor_max))
        if self.valor_min is not None and self.valor_max is not None and self.valor_min > self.valor_max:
            raise ErrorTransformacion("Rango de valores inválido: valor_min > valor_max")

    def transformar(self, filas: list[Fila]) -> ResultadoTransformacion:
        if not filas:
            raise ErrorTransformacion("La hoja del INEC no contiene filas")
        columnas = list(filas[0])
        col_cod_prov = buscar_columna(columnas, "Código Provincia")
        col_prov = buscar_columna(columnas, "Provincia")
        col_cod_canton = buscar_columna(columnas, "Código Cantón", requerida=False)
        col_canton = buscar_columna(columnas, "Cantón", requerida=False) if col_cod_canton else None
        col_area = buscar_columna(columnas, "Área", "Area", requerida=False)
        col_anio = buscar_columna(columnas, "Año", "Anio", requerida=False)

        filtradas: Counter = Counter()
        if col_area:
            if not self.area:
                valores = sorted({str(f.get(col_area)) for f in filas if f.get(col_area)})
                raise ErrorTransformacion(f"La hoja tiene columna Área; indica area ({', '.join(valores)})")
            filas_area = [f for f in filas if normalizar(f.get(col_area)) == normalizar(self.area)]
            filtradas["otra_area"] = len(filas) - len(filas_area)
            filas_base = filas_area
        else:
            filas_base = filas

        if col_anio:
            pares = self._largas(filas_base, columnas, col_anio)
        else:
            pares = self._anchas(filas_base, columnas, filtradas)

        salida: list[dict[str, str]] = []
        vistos: dict[tuple[str, int], Decimal] = {}
        filas_total_nacional = set()
        for numero_fila, fila, anio, valor_crudo, columna_valor in pares:
            prov = fila.get(col_cod_prov)
            if str(prov or "").strip().lower().startswith("total"):
                filas_total_nacional.add(numero_fila)
                continue
            cod_prov = codigo_dpa(prov, 2, numero_fila, col_cod_prov)
            provincia = self._nombre(fila.get(col_prov), numero_fila, col_prov)
            if col_cod_canton:
                codigo = codigo_dpa(fila.get(col_cod_canton), 4, numero_fila, col_cod_canton)
                if codigo[:2] != cod_prov:
                    raise ErrorTransformacion("El cantón no pertenece a la provincia indicada",
                                              numero_fila, col_cod_canton, codigo)
                territorio = self._nombre(fila.get(col_canton), numero_fila, col_canton)
            else:
                codigo, territorio = cod_prov, provincia
            valor = numero(valor_crudo, numero_fila, columna_valor, self.valor_min, self.valor_max)
            llave = (codigo, anio)
            if llave in vistos:
                raise ErrorTransformacion(f"Valor repetido para DPA {codigo} y año {anio}",
                                          numero_fila, columna_valor, valor_crudo)
            vistos[llave] = valor
            salida.append({"codigo_dpa": codigo, "territorio": territorio, "provincia": provincia,
                           "anio": str(anio), "valor": texto_decimal(valor)})
        if not salida:
            raise ErrorTransformacion("La transformación del INEC no produjo filas; revisa categoría y sexo")
        if filas_total_nacional:
            filtradas["total_nacional"] = len(filas_total_nacional)
        return ResultadoTransformacion(salida, len(filas), filtradas=+filtradas)

    @staticmethod
    def _nombre(valor: Any, fila: int, columna: str) -> str:
        texto = str(valor or "").strip()
        if not texto:
            raise ErrorTransformacion("Falta el nombre del territorio", fila, columna)
        return texto

    def _anchas(self, filas, columnas, filtradas):
        anuales = {}
        for columna in columnas:
            coincidencia = COLUMNA_ANUAL.match(columna.strip())
            if coincidencia and SEXOS[normalizar(coincidencia.group(2))] == self.sexo:
                anuales[columna] = int(coincidencia.group(1))
        if not anuales:
            raise ErrorTransformacion("No se encontraron columnas por año (… - AAAA - Total)")
        col_categoria = next((c for c in columnas if normalizar(c) in
                              {"edad", "etapa_de_vida", "grupo_de_edad", "grupos_quinquenales",
                               "grupo_quinquenal"}), None)
        for numero_fila, fila in enumerate(filas, start=1):
            if col_categoria:
                categoria = fila.get(col_categoria)
                total_nacional = str(fila.get(columnas[0]) or "").lower().startswith("total")
                if not total_nacional and normalizar(categoria) != normalizar(self.categoria):
                    filtradas["otra_categoria"] += 1
                    continue
            for columna, anio in anuales.items():
                yield numero_fila, fila, anio, fila.get(columna), columna

    def _largas(self, filas, columnas, col_anio):
        if not self.indicador:
            opciones = [c.split(" - ", 1)[-1] for c in columnas[columnas.index(col_anio) + 1:]]
            raise ErrorTransformacion("Indica el indicador a extraer. Opciones: " + "; ".join(opciones))
        objetivo = normalizar(self.indicador)
        candidatas = [c for c in columnas if normalizar(c) == objetivo or normalizar(c).endswith("_" + objetivo)]
        if len(candidatas) != 1:
            raise ErrorTransformacion(
                f"El indicador {self.indicador!r} coincide con {len(candidatas)} columnas: "
                + "; ".join(candidatas or ["ninguna"]))
        columna = candidatas[0]
        for numero_fila, fila in enumerate(filas, start=1):
            yield numero_fila, fila, entero_anio(fila.get(col_anio), numero_fila, col_anio), fila.get(columna), columna


# ---------------------------------------------------------------------- SRI
@dataclass(frozen=True)
class Territorio:
    codigo_dpa: str
    nombre: str
    provincia: str


class CatalogoDPA:
    """Provincia + cantón -> código DPA, construido con una hoja cantonal del INEC."""

    # Nombres del SRI que no coinciden con el INEC ni quitando separadores.
    ALIAS = {
        ("pichincha", "quito"): "distritometropolitanodequito",
        ("orellana", "orellana"): "franciscodeorellana",
    }

    def __init__(self, cantones: Iterable[Territorio]) -> None:
        self._por_nombre: dict[tuple[str, str], Territorio] = {}
        for t in cantones:
            self._por_nombre[(clave_nombre(t.provincia), clave_nombre(t.nombre))] = t
        if not self._por_nombre:
            raise ErrorTransformacion("El catálogo DPA está vacío")

    @classmethod
    def desde_inec(cls, filas: list[Fila]) -> "CatalogoDPA":
        if not filas:
            raise ErrorTransformacion("La hoja del INEC para el catálogo está vacía")
        columnas = list(filas[0])
        col_cod = buscar_columna(columnas, "Código Cantón")
        col_canton = buscar_columna(columnas, "Cantón")
        col_prov = buscar_columna(columnas, "Provincia")
        cantones = {}
        for numero_fila, fila in enumerate(filas, start=1):
            if not fila.get(col_cod):
                continue  # Total Nacional
            codigo = codigo_dpa(fila[col_cod], 4, numero_fila, col_cod)
            cantones[codigo] = Territorio(codigo, str(fila[col_canton]).strip(), str(fila[col_prov]).strip())
        return cls(cantones.values())

    def __len__(self) -> int:
        return len(self._por_nombre)

    def buscar(self, provincia: Any, canton: Any) -> Territorio | None:
        prov, cant = clave_nombre(provincia), clave_nombre(canton)
        alias = self.ALIAS.get((normalizar(provincia), normalizar(canton)))
        return self._por_nombre.get((prov, alias or cant))


class TransformadorSRI:
    """Catastro RUC -> filas de registro (codigo_dpa, anio, ruc).

    Cada fila es un establecimiento; el pipeline cuenta RUC distintos por
    cantón y año. El año sale de `columna_fecha` (por defecto el inicio de
    actividades, es decir, RUC nuevos por año).
    """

    COLUMNAS = {"ruc": "NUMERO_RUC", "provincia": "DESCRIPCION_PROVINCIA_EST",
                "canton": "DESCRIPCION_CANTON_EST", "estado": "ESTADO_CONTRIBUYENTE"}

    def __init__(self, catalogo: CatalogoDPA, columna_fecha: str = "FECHA_INICIO_ACTIVIDADES",
                 anio_min: int = ANIO_MIN, anio_max: int | None = None,
                 estados: Iterable[str] | None = None, provincias: Iterable[str] | None = None) -> None:
        self.catalogo = catalogo
        self.columna_fecha = columna_fecha
        self.anio_min = anio_min
        self.anio_max = anio_max if anio_max is not None else date.today().year
        if not ANIO_MIN <= self.anio_min <= self.anio_max <= ANIO_MAX:
            raise ErrorTransformacion("Rango de años inválido")
        self.estados = {normalizar(e) for e in estados} if estados else None
        self.provincias = {clave_nombre(p) for p in provincias} if provincias else None

    @staticmethod
    def anio_de_fecha(valor: Any) -> int | None:
        if isinstance(valor, (date, datetime)):
            return valor.year
        texto = str(valor or "").strip()
        for formato in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%d/%m/%Y", "%d/%m/%Y %H:%M:%S"):
            try:
                return datetime.strptime(texto, formato).year
            except ValueError:
                continue
        return None

    def transformar(self, filas: list[Fila]) -> ResultadoTransformacion:
        if not filas:
            raise ErrorTransformacion("El catastro del SRI no contiene filas")
        columnas = list(filas[0])
        col = {clave: buscar_columna(columnas, nombre) for clave, nombre in self.COLUMNAS.items()}
        col_fecha = buscar_columna(columnas, self.columna_fecha)

        resultado = ResultadoTransformacion([], len(filas))
        salida, filtradas = resultado.filas, resultado.filtradas
        hoy = date.today().year
        obligatorias = [col["ruc"], col_fecha, col["provincia"], col["canton"]]
        # La fila 1 del CSV es el encabezado: la primera fila de datos es la 2.
        for numero_fila, fila in enumerate(filas, start=2):
            nula = next((c for c in obligatorias if not str(fila.get(c) or "").strip()), None)
            if nula:
                resultado.rechazar("campo_nulo", numero_fila, nula)
                continue
            ruc = str(fila.get(col["ruc"])).strip()
            if not re.fullmatch(r"[0-9]{13}", ruc):
                resultado.rechazar("ruc_invalido", numero_fila, col["ruc"], ruc)
                continue
            if self.estados and normalizar(fila.get(col["estado"])) not in self.estados:
                filtradas["estado_excluido"] += 1
                continue
            if self.provincias and clave_nombre(fila.get(col["provincia"])) not in self.provincias:
                filtradas["provincia_excluida"] += 1
                continue
            anio = self.anio_de_fecha(fila.get(col_fecha))
            if anio is None:
                resultado.rechazar("fecha_invalida", numero_fila, col_fecha, fila.get(col_fecha))
                continue
            if not ANIO_MIN <= anio <= hoy:
                resultado.rechazar("fecha_anomala", numero_fila, col_fecha, fila.get(col_fecha))
                continue
            if not self.anio_min <= anio <= self.anio_max:
                filtradas["anio_fuera_de_rango"] += 1
                continue
            territorio = self.catalogo.buscar(fila.get(col["provincia"]), fila.get(col["canton"]))
            if territorio is None:
                resultado.rechazar("canton_sin_dpa", numero_fila, col["canton"],
                                   f'{fila.get(col["provincia"])} / {fila.get(col["canton"])}')
                continue
            salida.append({"codigo_dpa": territorio.codigo_dpa, "territorio": territorio.nombre,
                           "provincia": territorio.provincia, "anio": str(anio), "ruc": ruc})
        if not salida:
            raise ErrorTransformacion("Ninguna fila del SRI pasó la transformación: "
                                      + ", ".join(f"{k}={v}" for k, v in
                                                  (resultado.rechazos + filtradas).items()))
        return resultado
