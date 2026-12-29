"""Tests del generador de indice de alias (scripts/generar_field_aliases.py).

Determinismo byte a byte, LF/newline, 35 campos, tipos/required derivados del
artefacto real, hash del indice == contrato, ausencia de colisiones
normalizadas y CODIGO -> sku (paridad con normalizar_encabezado).

Casos tmp_path: campo faltante en un registro -> required=false; mezcla de
tipos -> falla; catalogo vacio -> falla; campo todo null -> type null y
required=false; true no se confunde con int.

Los catalogo sinteticos de tmp_path rellenan los 35 canónicos (DEC-61:
"canonicos == exactamente los 35 de la tabla") para aislar la inferencia de
tipo/required que se quiere probar.

Ejecutar: python -m pytest scripts/tests/test_field_aliases.py -v
"""

import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from contratos import normalizar_encabezado
import generar_field_aliases as gfa

RAIZ = Path(__file__).resolve().parent.parent.parent
CATALOGO = RAIZ / "output" / "catalogo_productos.json"
CONTRATO = RAIZ / "contracts" / "catalogo-productos.json"
SALIDA = RAIZ / "output" / "catalogo_productos.field-aliases.json"

CANONICOS_ESPERADOS = set(gfa.TABLA_ALIASES.keys())
CAMPOS_35 = sorted(CANONICOS_ESPERADOS)


def _sha256(ruta: Path) -> str:
    return hashlib.sha256(ruta.read_bytes()).hexdigest()


def _registros_de(ruta: Path):
    with ruta.open(encoding="utf-8") as f:
        return json.load(f)["productos"]


def _cat35(sobrescritura=None, n=2):
    """Catalogo con los 35 canónicos, rellenando valores no indicados con null."""
    base = {c: None for c in CAMPOS_35}
    if sobrescritura:
        base.update(sobrescritura)
    return [dict(base) for _ in range(n)]


# ─────────────────────────────────────────────────────────────────────────
# Determinismo byte a byte (dos corridas -> mismos bytes)
# ─────────────────────────────────────────────────────────────────────────

def test_determinismo_byte_a_byte():
    """Dos corridas del generador producen exactamente los mismos bytes."""
    campos1 = gfa.generar_datos(CATALOGO)
    campos2 = gfa.generar_datos(CATALOGO)
    assert campos1 is not None and campos2 is not None
    assert gfa.serializar(campos1) == gfa.serializar(campos2), (
        "el generador no es determinista byte a byte"
    )


# ─────────────────────────────────────────────────────────────────────────
# LF / newline final / sin CR
# ─────────────────────────────────────────────────────────────────────────

def test_alias_index_lf_y_newline_final():
    """El indice generado es UTF-8 sin BOM, sin CR y con newline final."""
    datos = gfa.generar_datos(CATALOGO)
    assert datos is not None
    bytes_generados = gfa.serializar(datos)
    assert b"\r" not in bytes_generados, "el indice no debe contener CR"
    assert not bytes_generados.startswith(b"\xef\xbb\xbf"), "sin BOM"
    assert bytes_generados.endswith(b"\n"), "debe terminar en newline"


# ─────────────────────────────────────────────────────────────────────────
# 35 campos y orden Unicode de canonicales
# ─────────────────────────────────────────────────────────────────────────

def test_son_35_campos_orden_unicode():
    """Exactamente 35 campos, canonicales ordenados por orden Unicode."""
    datos = gfa.generar_datos(CATALOGO)
    assert datos is not None
    canonicales = [c["canonical"] for c in datos]
    assert len(canonicales) == 35, f"se esperaban 35 campos, hay {len(canonicales)}"
    assert canonicales == sorted(canonicales), "canonicales no ordenados por Unicode"
    assert set(canonicales) == CANONICOS_ESPERADOS


# ─────────────────────────────────────────────────────────────────────────
# Tipos y required derivados del artefacto real
# ─────────────────────────────────────────────────────────────────────────

def test_tipos_y_requerido_del_artefacto_real():
    """tipos/required se derivan del artefacto real (3656 registros)."""
    datos = gfa.generar_datos(CATALOGO)
    assert datos is not None
    productos = _registros_de(CATALOGO)
    esperado = {
        "sku": ("string", True),
        "nombre": ("string", True),
        "nombre_corto": ("string", True),
        "ean13": ("string", True),
        "ean14": ("string", True),
        "categoria": ("string", True),
        "categoria_venta": ("string", True),
        "linea": ("string", True),
        "linea_nombre": ("string", True),
        "grupo": ("string", True),
        "grupo_id": ("string", True),
        "tipo": ("string", True),
        "tipo_id": ("string", True),
        "familia": ("string", True),
        "familia_id": ("string", True),
        "um": ("string", True),
        "almacenes": ("array", True),
        "un_bx": ("integer", True),
        "orden": ("integer", True),
        "estado_linea": ("string", True),
        "peso_kg": ("number", True),
        "dimensiones_caja": ("null", False),
        "precio": ("number", True),
        "descontinuado": ("boolean", True),
        "linea_codigo": ("string", True),
        "en_guia": ("boolean", True),
        "compromiso": ("boolean", True),
        "cotizable": ("boolean", True),
        "vigente": ("boolean", True),
        "por_activar": ("boolean", True),
        "derivado_de": ("string", True),
        "origen": ("string", True),
        "stock_snapshot": ("integer", True),
        "predespacho_snapshot": ("integer", True),
        "keywords": ("array", True),
    }
    por_canonico = {c["canonical"]: c for c in datos}
    for canon, (tipo, requerido) in esperado.items():
        campo = por_canonico[canon]
        assert campo["type"] == tipo, f"{canon}: type {campo['type']!r} != {tipo!r}"
        assert campo["required"] == requerido, f"{canon}: required {campo['required']} != {requerido}"
        if requerido:
            assert all(canon in r and r[canon] is not None for r in productos)
        else:
            assert all(r.get(canon) is None for r in productos)


# ─────────────────────────────────────────────────────────────────────────
# Hash del indice == contrato
# ─────────────────────────────────────────────────────────────────────────

def test_hash_indice_igual_al_contrato():
    """SHA-256 del indice generado == producerRef.aliasIndex.sha256."""
    datos = gfa.generar_datos(CATALOGO)
    assert datos is not None
    sha_generado = hashlib.sha256(gfa.serializar(datos)).hexdigest()
    with CONTRATO.open(encoding="utf-8") as f:
        contrato = json.load(f)
    sha_contrato = contrato["producerRef"]["aliasIndex"]["sha256"]
    assert sha_generado == sha_contrato, f"{sha_generado} != {sha_contrato}"
    assert _sha256(SALIDA) == sha_contrato


# ─────────────────────────────────────────────────────────────────────────
# Ausencia de colisiones normalizadas (paridad con contratos.py)
# ─────────────────────────────────────────────────────────────────────────

def test_sin_colisiones_normalizadas():
    """No hay colision canonico<->alias ni alias<->alias tras normalizar."""
    datos = gfa.generar_datos(CATALOGO)
    assert datos is not None
    normalizados = {}
    for campo in datos:
        canon = campo["canonical"]
        n_canon = normalizar_encabezado(canon)
        assert n_canon not in normalizados or normalizados[n_canon] == canon, (
            f"colision canonico: {canon} vs {normalizados[n_canon]}"
        )
        normalizados[n_canon] = canon
        for alias in campo["aliases"]:
            n_alias = normalizar_encabezado(alias)
            assert n_alias != "", f"alias se normaliza a vacio: {alias!r}"
            if n_alias in normalizados and normalizados[n_alias] != canon:
                raise AssertionError(
                    f"colision alias: '{alias}' ({canon}) choca con "
                    f"'{normalizados[n_alias]}'"
                )
            normalizados[n_alias] = canon


# ─────────────────────────────────────────────────────────────────────────
# CODIGO -> sku (paridad con normalizar_encabezado)
# ─────────────────────────────────────────────────────────────────────────

def test_codigo_resuelve_sku():
    """CODIGO es alias de sku (normalizar_encabezado solo normaliza, no resuelve)."""
    assert normalizar_encabezado("CODIGO") == "CODIGO"
    assert normalizar_encabezado("SKU") == "SKU"
    sku = next(c for c in gfa.generar_datos(CATALOGO) if c["canonical"] == "sku")
    assert "CODIGO" in sku["aliases"]
    assert "SKU" in sku["aliases"]
    assert "colIdArticulo" in sku["aliases"]


# ─────────────────────────────────────────────────────────────────────────
# Casos de error / borde en tmp_path (35 campos rellenos con null)
# ─────────────────────────────────────────────────────────────────────────

def test_campo_faltante_requerido_falso(tmp_path):
    """Campo ausente en un registro -> required=false (clave no esta en todos)."""
    productos = _cat35({"sku": "A", "nombre": "N"})
    productos[1].pop("sku")  # sku falta en el segundo registro
    ruta = tmp_path / "catalogo.json"
    _escribir_catalogo(ruta, productos)
    datos = gfa.generar_datos(ruta)
    assert datos is not None
    por_canonico = {c["canonical"]: c for c in datos}
    assert por_canonico["sku"]["required"] is False
    assert por_canonico["sku"]["type"] == "string"


def test_mezcla_de_tipos_falla(tmp_path):
    """Mezcla de tipos no-null para una misma clave -> el generador falla."""
    productos = _cat35({"peso_kg": 1.5})
    productos[1]["peso_kg"] = "pesado"  # str vs number
    ruta = tmp_path / "catalogo.json"
    _escribir_catalogo(ruta, productos)
    assert gfa.generar_datos(ruta) is None


def test_catalogo_vacio_falla(tmp_path):
    """Catalogo sin productos -> falla (claves != 35 canónicos)."""
    ruta = tmp_path / "catalogo.json"
    _escribir_catalogo(ruta, [])
    assert gfa.generar_datos(ruta) is None


def test_campo_todo_null_type_null_requerido_falso(tmp_path):
    """Campo con todos los valores null -> type 'null' y required=false."""
    productos = _cat35({"dimensiones_caja": None})
    ruta = tmp_path / "catalogo.json"
    _escribir_catalogo(ruta, productos)
    datos = gfa.generar_datos(ruta)
    assert datos is not None
    por_canonico = {c["canonical"]: c for c in datos}
    assert por_canonico["dimensiones_caja"]["type"] == "null"
    assert por_canonico["dimensiones_caja"]["required"] is False


def test_true_no_se_confunde_con_int(tmp_path):
    """boolean se detecta antes que integer (isinstance(True, int) es True)."""
    productos = _cat35({"vigente": True})
    productos[1]["vigente"] = False
    ruta = tmp_path / "catalogo.json"
    _escribir_catalogo(ruta, productos)
    datos = gfa.generar_datos(ruta)
    assert datos is not None
    por_canonico = {c["canonical"]: c for c in datos}
    assert por_canonico["vigente"]["type"] == "boolean"


def test_generar_datos_catalogo_inexistente(tmp_path):
    """Catalogo que no existe -> None (error, exit 1)."""
    ruta = tmp_path / "no_existe.json"
    assert gfa.generar_datos(ruta) is None


def _escribir_catalogo(ruta, productos, contract_version="3.8.0"):
    datos = {
        "metadata": {"version": contract_version, "contract_version": contract_version},
        "productos": productos,
    }
    ruta.write_text(json.dumps(datos, ensure_ascii=False), encoding="utf-8")
