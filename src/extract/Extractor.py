"""Extracción de fuentes CSV y Excel (.xlsx / .xlsm).

Todas las lecturas devuelven la misma forma: una lista de diccionarios
{columna: valor_texto_o_None}, para que la etapa de transformación no
dependa del formato de origen.

Los tabulados de Excel (por ejemplo los del INEC) suelen traer un bloque de
títulos arriba, encabezados repartidos en varias filas combinadas y notas al
final. El extractor detecta la tabla, une esos encabezados en un solo nombre
("Estimaciones - 2010 - Hombre") y descarta filas vacías y notas.
"""
import csv
from datetime import date, datetime, time
from io import BytesIO, StringIO
from pathlib import Path
from typing import Any

Registro = dict[str, str | None]

EXTENSIONES_CSV = {".csv", ".txt"}
EXTENSIONES_EXCEL = {".xlsx", ".xlsm"}
EXTENSIONES_SOPORTADAS = EXTENSIONES_CSV | EXTENSIONES_EXCEL

# Una fila es encabezado si tiene al menos este número de celdas con texto.
MIN_CELDAS_ENCABEZADO = 4


class Extractor:
    def __init__(self, fuente_datos: Any = None) -> None:
        self.fuente = fuente_datos

    # ------------------------------------------------------------------ general
    @staticmethod
    def formato(nombre_archivo: str) -> str:
        """Devuelve 'CSV' o 'XLSX' según la extensión, o lanza ValueError."""
        extension = Path(nombre_archivo).suffix.lower()
        if extension in EXTENSIONES_CSV:
            return "CSV"
        if extension in EXTENSIONES_EXCEL:
            return "XLSX"
        if extension == ".xls":
            raise ValueError(
                f"{nombre_archivo}: el formato .xls (Excel 97-2003) no está soportado; "
                "guárdalo como .xlsx desde Excel."
            )
        raise ValueError(
            f"Formato no soportado: {nombre_archivo}. Usa "
            + ", ".join(sorted(EXTENSIONES_SOPORTADAS))
        )

    def seleccionar_archivo(self) -> str | None:
        import tkinter as tk
        from tkinter import filedialog

        ventana = tk.Tk()
        ventana.withdraw()
        ventana.attributes("-topmost", True)
        try:
            escritorio = Path.home() / "Desktop"
            ruta = filedialog.askopenfilename(
                title="Selecciona el archivo de datos",
                initialdir=str(escritorio) if escritorio.is_dir() else str(Path.home()),
                filetypes=[
                    ("Datos (CSV o Excel)", "*.csv *.txt *.xlsx *.xlsm"),
                    ("Archivos CSV", "*.csv *.txt"),
                    ("Archivos Excel", "*.xlsx *.xlsm"),
                ],
            )
        finally:
            ventana.destroy()

        return ruta or None

    def leer_archivo(
        self,
        ruta_archivo: str | Path,
        hoja: str | None = None,
        fila_encabezado: int | None = None,
    ) -> list[Registro]:
        """Lee un CSV o un Excel desde disco según su extensión."""
        ruta = self._validar_ruta(ruta_archivo)
        return self.leer_contenido(ruta.read_bytes(), ruta.name, hoja, fila_encabezado)

    def leer_contenido(
        self,
        contenido: bytes,
        nombre_archivo: str,
        hoja: str | None = None,
        fila_encabezado: int | None = None,
    ) -> list[Registro]:
        """Lee bytes ya cargados (por ejemplo, un archivo subido al dashboard)."""
        if self.formato(nombre_archivo) == "CSV":
            return self.leer_csv_contenido(contenido, nombre_archivo)
        return self.leer_excel_contenido(contenido, nombre_archivo, hoja, fila_encabezado)

    @staticmethod
    def _validar_ruta(ruta_archivo: str | Path) -> Path:
        ruta = Path(ruta_archivo).expanduser()
        if not ruta.is_file():
            raise FileNotFoundError(f"No existe el archivo: {ruta}")
        return ruta

    @staticmethod
    def _validar_encabezados(encabezados: list[str], origen: str) -> None:
        if not encabezados or any(not nombre for nombre in encabezados):
            raise ValueError(f"{origen} contiene encabezados vacíos o inválidos.")
        repetidos = sorted({n for n in encabezados if encabezados.count(n) > 1})
        if repetidos:
            raise ValueError(f"{origen} contiene nombres de columna duplicados: {', '.join(repetidos)}")

    # ---------------------------------------------------------------------- CSV
    def leer_csv(self, ruta_archivo: str | Path) -> list[Registro]:
        ruta = self._validar_ruta(ruta_archivo)
        if ruta.suffix.lower() not in EXTENSIONES_CSV:
            raise ValueError(f"El archivo seleccionado no tiene extensión CSV: {ruta.name}")
        return self.leer_csv_contenido(ruta.read_bytes(), ruta.name)

    def leer_csv_contenido(self, contenido: bytes, nombre_archivo: str) -> list[Registro]:
        if Path(nombre_archivo).suffix.lower() not in EXTENSIONES_CSV:
            raise ValueError(f"El archivo seleccionado no tiene extensión CSV: {nombre_archivo}")

        try:
            texto = contenido.decode("utf-8-sig")
        except UnicodeDecodeError:
            texto = contenido.decode("cp1252")

        # Solo se usa la primera línea para detectar el separador: con muestras
        # grandes el Sniffer puede confundirse con comas dentro de los textos.
        primera_linea = texto.split("\n", 1)[0]
        try:
            dialecto = csv.Sniffer().sniff(primera_linea, delimiters=",;\t|")
        except csv.Error:
            dialecto = csv.excel

        lector = csv.DictReader(StringIO(texto, newline=""), dialect=dialecto)
        if lector.fieldnames is None:
            raise ValueError("El CSV está vacío o no contiene una fila de encabezados.")

        encabezados = [
            nombre.strip() if nombre is not None else "" for nombre in lector.fieldnames
        ]
        self._validar_encabezados(encabezados, "El CSV")

        registros: list[Registro] = []
        for numero_fila, fila in enumerate(lector, start=2):
            if None in fila:
                raise ValueError(
                    f"La fila {numero_fila} tiene más valores que columnas en el encabezado."
                )
            registros.append(
                {encabezados[indice]: valor for indice, valor in enumerate(fila.values())}
            )

        return registros

    # -------------------------------------------------------------------- Excel
    @staticmethod
    def _abrir_libro(contenido: bytes):
        try:
            from openpyxl import load_workbook
        except ImportError as exc:  # pragma: no cover - depende del entorno
            raise ImportError(
                "Para leer Excel instala openpyxl: python -m pip install -r requirements.txt"
            ) from exc
        return load_workbook(BytesIO(contenido), read_only=True, data_only=True)

    def listar_hojas(self, contenido: bytes) -> list[str]:
        libro = self._abrir_libro(contenido)
        try:
            return list(libro.sheetnames)
        finally:
            libro.close()

    def leer_excel(
        self,
        ruta_archivo: str | Path,
        hoja: str | None = None,
        fila_encabezado: int | None = None,
    ) -> list[Registro]:
        ruta = self._validar_ruta(ruta_archivo)
        return self.leer_excel_contenido(ruta.read_bytes(), ruta.name, hoja, fila_encabezado)

    def leer_excel_contenido(
        self,
        contenido: bytes,
        nombre_archivo: str,
        hoja: str | None = None,
        fila_encabezado: int | None = None,
    ) -> list[Registro]:
        """Lee una hoja de Excel como tabla.

        hoja: nombre de la hoja. Es obligatoria si el libro tiene varias.
        fila_encabezado: fila (1 = primera) donde empieza el encabezado. Si se
        omite se detecta como la primera fila con al menos 4 celdas de texto.
        """
        if Path(nombre_archivo).suffix.lower() not in EXTENSIONES_EXCEL:
            raise ValueError(f"El archivo seleccionado no es Excel (.xlsx/.xlsm): {nombre_archivo}")

        libro = self._abrir_libro(contenido)
        try:
            hojas = list(libro.sheetnames)
            if hoja is None:
                if len(hojas) != 1:
                    raise ValueError(
                        f"{nombre_archivo} tiene {len(hojas)} hojas; indica cuál leer. "
                        f"Hojas: {', '.join(hojas)}"
                    )
                hoja = hojas[0]
            if hoja not in hojas:
                raise ValueError(f"La hoja '{hoja}' no existe. Hojas: {', '.join(hojas)}")
            filas = [list(fila) for fila in libro[hoja].iter_rows(values_only=True)]
        finally:
            libro.close()

        return self._tabla_desde_filas(filas, f"La hoja '{hoja}'", fila_encabezado)

    @staticmethod
    def _texto(valor: Any) -> str | None:
        """Convierte una celda a texto sin perder información."""
        if valor is None:
            return None
        if isinstance(valor, bool):
            return "true" if valor else "false"
        if isinstance(valor, float) and valor.is_integer():
            return str(int(valor))
        if isinstance(valor, datetime):
            return valor.date().isoformat() if valor.time() == time() else valor.isoformat()
        if isinstance(valor, (date, time)):
            return valor.isoformat()
        texto = str(valor).strip()
        return texto or None

    def _tabla_desde_filas(
        self,
        filas: list[list[Any]],
        origen: str,
        fila_encabezado: int | None,
    ) -> list[Registro]:
        texto = [[self._texto(c) for c in fila] for fila in filas]

        # 1. Inicio del encabezado.
        if fila_encabezado is not None:
            if not 1 <= fila_encabezado <= len(texto):
                raise ValueError(f"{origen}: fila_encabezado fuera de rango ({fila_encabezado}).")
            inicio = fila_encabezado - 1
        else:
            inicio = next(
                (i for i, fila in enumerate(texto)
                 if sum(1 for c in fila if c is not None) >= MIN_CELDAS_ENCABEZADO),
                None,
            )
            if inicio is None:
                raise ValueError(f"{origen} no contiene una tabla con encabezados.")

        # Columnas de la tabla: desde la primera hasta la última con encabezado.
        cabecera = texto[inicio]
        columnas = [j for j, c in enumerate(cabecera) if c is not None]
        primera, ultima = columnas[0], columnas[-1]

        # 2. Fin del encabezado: la primera fila con valor en la primera columna.
        #    Las filas intermedias son subtítulos de celdas combinadas.
        datos = inicio + 1
        while datos < len(texto) and (
            primera >= len(texto[datos]) or texto[datos][primera] is None
        ):
            datos += 1
        bloque = texto[inicio:datos]

        # La última columna puede extenderse por subtítulos (p. ej. años).
        for fila in bloque:
            con_valor = [j for j, c in enumerate(fila) if c is not None]
            if con_valor:
                ultima = max(ultima, con_valor[-1])

        # 3. Unir encabezados de varias filas, rellenando celdas combinadas
        #    hacia la derecha ("Estimaciones" cubre todos los años).
        partes: list[list[str]] = [[] for _ in range(primera, ultima + 1)]
        for fila in bloque:
            anterior = None
            for posicion, j in enumerate(range(primera, ultima + 1)):
                valor = fila[j] if j < len(fila) else None
                if valor is not None:
                    anterior = valor
                elif anterior is not None and posicion > 0 and partes[posicion - 1] and \
                        partes[posicion - 1][-1] == anterior:
                    valor = anterior  # continuación de una celda combinada
                if valor is not None and (not partes[posicion] or partes[posicion][-1] != valor):
                    partes[posicion].append(valor)
        encabezados = [" - ".join(p) for p in partes]
        self._validar_encabezados(encabezados, origen)

        # 4. Filas de datos: se omiten vacías y notas (una sola celda con texto).
        registros: list[Registro] = []
        for fila in texto[datos:]:
            valores = [fila[j] if j < len(fila) else None for j in range(primera, ultima + 1)]
            if sum(1 for v in valores if v is not None) < 2:
                continue
            registros.append(dict(zip(encabezados, valores)))
        return registros
