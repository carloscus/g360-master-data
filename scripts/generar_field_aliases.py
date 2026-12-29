#!/usr/bin/env python3
"""
generar_field_aliases.py
~~~~~~~~~~~~~~~~~~~~~~~~

Genera el índice de alias determinista del catálogo maestro de productos
(`output/catalogo_productos.field-aliases.json`) a partir del artefacto
versionado (`output/catalogo_productos.json`).

Es independiente de Excel, de red y de `g360`: solo usa stdlib. Los tipos y
la obligatoriedad (`required`) se derivan de los valores reales del artefacto,
no se hardcodean.

Uso (desde la raiz del repo):

    python scripts/generar_field_aliases.py [--catalogo RUTA] [--salida RUTA] [--check]

Sin --check: escribe el índice de alias y imprime su SHA-256.
Con --check: no escribe; compara los bytes generados con lo que hay en disco.
  exit 0 = iguales, 1 = deriva / archivo faltante / error de validacion,
  2 = error de CLI (argparse).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import unicodedata
from pathlib import Path

# scripts/ esta en sys.path al ejecutar el script; se importa contratos para
# reutilizar normalizar_encabezado y garantizar paridad con los contratos de
# encabezados (DEC-61 / DEC-10).
try:  # pragma: no cover - solo falla fuera del contexto del repo
    from contratos import normalizar_encabezado
except ImportError:  # pragma: no cover
    def normalizar_encabezado(valor) -> str:
        """Fallback minimo solo si contratos no esta disponible (fuera del repo)."""
        if valor is None:
            return ""
        texto = str(valor).replace("\ufeff", "").replace("\xa0", " ")
        texto = unicodedata.normalize("NFKD", texto)
        texto = "".join(c for c in texto if not unicodedata.combining(c))
        return " ".join(texto.split()).strip().upper()

# ─────────────────────────────────────────────────────────────────────────
# Constantes del contrato
# ─────────────────────────────────────────────────────────────────────────

# VERSION vive en generar_catalogo_base.py (mismo directorio). Se importa para
# no declarar dos fuentes de verdad: si falla el import (script usado fuera del
# repo), se usa el literal 3.8.0 sincronizado con VERSION. Solo ImportError se
# silencia; cualquier otro error propaga.
try:  # pragma: no cover - solo falla fuera del contexto del repo
    from generar_catalogo_base import VERSION as CONTRATO_VERSION_ESPERADA
except ImportError:  # pragma: no cover
    # Fallback solo cuando el modulo no esta disponible (script usado fuera
    # del repo). Cualquier otro error (SyntaxError, etc.) debe propagarse, no
    # silenciarse con un 3.8.0 inventado.
    CONTRATO_VERSION_ESPERADA = "3.8.0"

SCHEMA_VERSION_ALIAS = "1.0.0"

# Tabla de alias canónicos (DEC-56 / DEC-62). Los aliases se listan en el
# ORDEN de la tabla (prioridad), no alfabetico. Las entradas con guion
# significa "sin alias" (se derivan de la misma fuente o son campos nuevos).
TABLA_ALIASES = {
    "sku": ["CODIGO", "SKU", "colIdArticulo"],
    "nombre": ["NOMBRE", "DESCRIPCION", "ARTICULO", "colNomArticulo"],
    "nombre_corto": [],
    "ean13": ["COD_EAN", "EAN13"],
    "ean14": ["COD_EAN_14", "EAN14"],
    "categoria": [],
    "categoria_venta": [],
    "linea": ["LINEA", "colIdLinea"],
    "linea_nombre": ["colNomLinea"],
    "grupo": ["GRUPO", "colNomGrupo"],
    "grupo_id": ["colIdGrupo"],
    "tipo": ["TIPO", "colNomTipo"],
    "tipo_id": ["colIdTipo"],
    "familia": ["FAMILIA", "colNomFamilia"],
    "familia_id": ["colIdFamilia"],
    "um": ["UM", "UNIDAD DE MEDIDA", "U.M.", "colIdUM"],
    "almacenes": ["ALMACEN", "colIdAlmacen"],
    "un_bx": ["UN_BX", "U_BX", "U/BOX", "UNIDADES_POR_CAJA"],
    "orden": ["ORDEN", "N", "N°", "NRO"],
    "estado_linea": ["ESTADO_LINEA", "ESTADO"],
    "peso_kg": ["CAN_KG_UM", "PESO", "PESO_KG"],
    "dimensiones_caja": ["LARGO_CM", "LARGO", "ANCHO_CM", "ANCHO", "ALTO_CM", "ALTO", "PESO_CAJA_KG", "PESO_CAJA", "M3_CAJA", "M3_UNIDAD"],
    "precio": ["PRECIO", "PRECIO_LISTA"],
    "descontinuado": ["FLG_DESCONTINUADO", "DESCONTINUADO"],
    "linea_codigo": [],
    "en_guia": [],
    "compromiso": [],
    "cotizable": [],
    "vigente": [],
    "por_activar": [],
    "derivado_de": [],
    "origen": [],
    "stock_snapshot": ["STOCK"],
    "predespacho_snapshot": ["PREDESPACHO", "PEDIDO"],
    "keywords": [],
}

CANONICOS_ESPERADOS = set(TABLA_ALIASES.keys())
NUM_CAMPOS_ESPERADO = len(CANONICOS_ESPERADOS)  # 35

# Rutas por defecto relativas a la RAIZ DEL REPO (no al cwd).
RAIZ_REPO = Path(__file__).resolve().parent.parent
DEFAULT_CATALOGO = RAIZ_REPO / "output" / "catalogo_productos.json"
DEFAULT_SALIDA = RAIZ_REPO / "output" / "catalogo_productos.field-aliases.json"

# Caracteres de control prohibidos en aliases (DEC-61).
_CARACTERES_CONTROL = set(chr(i) for i in range(0, 32)) | set(chr(i) for i in range(127, 160))


# ─────────────────────────────────────────────────────────────────────────
# Inferencia de tipo y required a partir del artefacto
# ─────────────────────────────────────────────────────────────────────────

def _tipo_de_valor(valor):
    """Devuelve el tipo canonico de un valor no nulo.

    bool se evalua ANTES que int porque isinstance(True, int) es True.
    """
    if isinstance(valor, bool):
        return "boolean"
    if isinstance(valor, int):
        return "integer"
    if isinstance(valor, float):
        return "number"
    if isinstance(valor, str):
        return "string"
    if isinstance(valor, list):
        return "array"
    if isinstance(valor, dict):
        return "object"
    return None


def inferir_tipo_y_requerido(registros, clave):
    """Inferencia de (type, required) para una clave sobre todos los registros.

    type:
      - ignora valores null para inferir;
      - si TODOS los valores son null -> "null";
      - mezcla de tipos no-null -> None (error, caller falla cerrado).
    required:
      - true solo si la clave esta en TODOS los registros Y no todos los
        valores son null (deriva dimensiones_caja=false sin hardcodear).
    """
    valores_no_nulos = []
    todos_null = True
    clave_presente = True
    for reg in registros:
        if clave not in reg:
            clave_presente = False
            continue
        valor = reg[clave]
        if valor is None:
            continue
        todos_null = False
        valores_no_nulos.append(valor)

    if todos_null:
        return "null", clave_presente and not todos_null  # required=false

    tipos = {_tipo_de_valor(v) for v in valores_no_nulos}
    tipos.discard(None)
    if len(tipos) != 1:
        return None, None  # mezcla de tipos: error

    tipo = next(iter(tipos))
    required = clave_presente and not todos_null
    return tipo, required


# ─────────────────────────────────────────────────────────────────────────
# Validaciones del índice
# ─────────────────────────────────────────────────────────────────────────

def _tiene_control(texto: str) -> bool:
    return any(c in _CARACTERES_CONTROL for c in texto)


def validar_y_construir_indices(registros, claves_reales):
    """Valida canónicos, aliases y colisiones; devuelve la lista de campos
    del índice de alias ordenada por orden Unicode de canonical."""
    # 1. El conjunto de claves de los registros debe ser exactamente los 35
    #    canónicos esperados (DEC-59 / DEC-61).
    if claves_reales != CANONICOS_ESPERADOS:
        faltantes = CANONICOS_ESPERADOS - claves_reales
        extras = claves_reales - CANONICOS_ESPERADOS
        detalle = []
        if faltantes:
            detalle.append(f"faltantes en registros: {sorted(faltantes)}")
        if extras:
            detalle.append(f"extra en registros: {sorted(extras)}")
        raise ValueError(
            "las claves de /productos no coinciden con los 35 canónicos del contrato: "
            + "; ".join(detalle)
        )

    # 2. Validar aliases: no vacíos, sin caracteres de control, únicos entre
    #    sí (tras normalizar).
    aliases_vistos = {}  # normalizado -> canonical dueño
    for canonical, aliases in TABLA_ALIASES.items():
        vistos_aqui = set()
        for alias in aliases:
            if not isinstance(alias, str) or alias == "":
                raise ValueError(f"alias vacio en canonical '{canonical}'")
            if _tiene_control(alias):
                raise ValueError(f"alias con caracter de control en '{canonical}': {alias!r}")
            n = normalizar_encabezado(alias)
            if n == "":
                raise ValueError(f"alias se normaliza a vacio en '{canonical}': {alias!r}")
            if n in vistos_aqui:
                raise ValueError(f"alias duplicado dentro de '{canonical}': {alias!r}")
            vistos_aqui.add(n)
            if n in aliases_vistos and aliases_vistos[n] != canonical:
                raise ValueError(
                    f"colisión de alias global: '{alias}' (canonico '{canonical}') "
                    f"choca con '{aliases_vistos[n]}'"
                )
            aliases_vistos[n] = canonical

    # 3. Validar sin colisión canonico<->alias tras normalizar.
    for canonical in CANONICOS_ESPERADOS:
        n_canon = normalizar_encabezado(canonical)
        if n_canon in aliases_vistos and aliases_vistos[n_canon] != canonical:
            raise ValueError(
                f"colisión canonico<->alias: canonical '{canonical}' choca con alias "
                f"de '{aliases_vistos[n_canon]}'"
            )

    # 4. Construir campos ordenados por orden Unicode de canonical, aliases en
    #    orden de tabla. type/required se derivan del artefacto.
    campos = []
    for canonical in sorted(CANONICOS_ESPERADOS):  # orden Unicode
        tipo, requerido = inferir_tipo_y_requerido(registros, canonical)
        if tipo is None:
            raise ValueError(
                f"mezcla de tipos no-null para el campo '{canonical}': "
                "fail closed (DEC-61)"
            )
        campos.append({
            "canonical": canonical,
            "aliases": list(TABLA_ALIASES[canonical]),
            "type": tipo,
            "required": bool(requerido),
        })
    return campos


# ─────────────────────────────────────────────────────────────────────────
# Serializacion y escritura atomica
# ─────────────────────────────────────────────────────────────────────────

def serializar(campos) -> bytes:
    """Serializa el índice de alias: indent=2, ensure_ascii=False, UTF-8 sin
    BOM, LF explicito, newline final, sin timestamps."""
    indice = {
        "schemaVersion": SCHEMA_VERSION_ALIAS,
        "contractVersion": CONTRATO_VERSION_ESPERADA,
        "fields": campos,
    }
    texto = json.dumps(indice, ensure_ascii=False, indent=2)
    # newline="\n" garantiza LF aunque el SO use CRLF.
    return (texto + "\n").encode("utf-8")


def escribir_atomico(ruta: Path, datos: bytes) -> None:
    """Escritura atomica: archivo temporal en el mismo directorio + os.replace."""
    tmp = ruta.with_name(ruta.name + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(datos.decode("utf-8"))
    os.replace(tmp, ruta)


# ─────────────────────────────────────────────────────────────────────────
# Orquestacion
# ─────────────────────────────────────────────────────────────────────────

def cargar_catalogo(ruta: Path):
    """Carga y valida el artefacto: UTF-8 estricto, metadata.contract_version
    == 3.8.0, /productos no vacio y cada registro objeto."""
    try:
        raw = ruta.read_bytes()
    except OSError as exc:
        print(f"ERROR: no se puede leer el catalogo {ruta}: {exc}", file=sys.stderr)
        return None
    try:
        texto = raw.decode("utf-8")  # UTF-8 estricto: falla si hay BOM/invalido
    except UnicodeDecodeError as exc:
        print(f"ERROR: el catalogo no es UTF-8 valido: {exc}", file=sys.stderr)
        return None
    if texto.startswith("\ufeff"):
        print("ERROR: el catalogo tiene BOM (UTF-8 estricto lo prohíbe)", file=sys.stderr)
        return None
    try:
        datos = json.loads(texto)
    except json.JSONDecodeError as exc:
        print(f"ERROR: el catalogo no es JSON valido: {exc}", file=sys.stderr)
        return None
    metadata = datos.get("metadata")
    if not isinstance(metadata, dict):
        print("ERROR: el catalogo no tiene metadata", file=sys.stderr)
        return None
    if metadata.get("contract_version") != CONTRATO_VERSION_ESPERADA:
        print(
            f"ERROR: metadata.contract_version='{metadata.get('contract_version')}' "
            f"!= '{CONTRATO_VERSION_ESPERADA}'",
            file=sys.stderr,
        )
        return None
    productos = datos.get("productos")
    if not isinstance(productos, list) or len(productos) == 0:
        print("ERROR: /productos ausente o vacio", file=sys.stderr)
        return None
    for i, reg in enumerate(productos):
        if not isinstance(reg, dict):
            print(f"ERROR: registro {i} de /productos no es un objeto", file=sys.stderr)
            return None
    return datos


def generar_datos(catalogo_path: Path):
    """Devuelve los campos del indice de alias listos para serializar, o None
    ante error de lectura/validacion (el caller main interpreta None como
    error, exit 1)."""
    datos = cargar_catalogo(catalogo_path)
    if datos is None:
        return None
    registros = datos["productos"]
    claves_reales = set()
    for reg in registros:
        claves_reales.update(reg.keys())
    try:
        campos = validar_y_construir_indices(registros, claves_reales)
    except ValueError:
        # Validacion fail-closed (mezcla de tipos, claves no-canónicas,
        # colisiones de alias): el caller (main) interpreta None como error.
        return None
    return campos


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Genera el índice de alias de campos del catálogo de productos."
    )
    parser.add_argument("--catalogo", default=str(DEFAULT_CATALOGO),
                        help="Ruta al catalogo (default: output/catalogo_productos.json)")
    parser.add_argument("--salida", default=str(DEFAULT_SALIDA),
                        help="Ruta de salida del indice de alias (default: output/catalogo_productos.field-aliases.json)")
    parser.add_argument("--check", action="store_true",
                        help="No escribe; compara bytes generados vs disco (exit 0/1/2)")
    try:
        args = parser.parse_args(argv)
    except SystemExit:
        return 2  # error de CLI

    catalogo_path = Path(args.catalogo)
    if not catalogo_path.is_absolute():
        catalogo_path = Path.cwd() / catalogo_path
    salida = Path(args.salida)
    if not salida.is_absolute():
        salida = Path.cwd() / salida

    resultado = generar_datos(catalogo_path)
    if resultado is None:
        return 1
    campos = resultado
    datos_generados = serializar(campos)
    sha_generado = hashlib.sha256(datos_generados).hexdigest()

    if args.check:
        # --check: no escribir, comparar con disco.
        if not salida.exists():
            print(f"ERROR: --check pero no existe {salida}", file=sys.stderr)
            return 1
        try:
            datos_disco = salida.read_bytes()
        except OSError as exc:
            print(f"ERROR: no se puede leer {salida}: {exc}", file=sys.stderr)
            return 1
        if datos_disco == datos_generados:
            print(f"OK: indice de alias sin cambios (sha256={sha_generado})")
            return 0
        else:
            sha_disco = hashlib.sha256(datos_disco).hexdigest()
            print(
                f"ERROR: deriva del indice de alias: disco sha256={sha_disco} "
                f"!= generado sha256={sha_generado}",
                file=sys.stderr,
            )
            return 1

    # Modo normal: escribir atomico e imprimir sha256 de los bytes escritos.
    try:
        escribir_atomico(salida, datos_generados)
    except OSError as exc:
        print(f"ERROR: no se pudo escribir {salida}: {exc}", file=sys.stderr)
        return 1
    print(f"sha256={sha_generado}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
