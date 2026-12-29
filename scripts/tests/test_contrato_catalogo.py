"""Tests del contrato 1.1.0 del catalogo de productos.

Verifica el envelope (versiones, pointers, required), los 30 bindings con
kind json-pointer y path /productos/*/<campo>, el joinKey (sku), el unico
consumer, y la reconciliacion sintetica del fixture usando el indice de
alias generado. Incluye el test read-only de drift (DEC-59) sobre los 3
archivos commiteados.

Ejecutar: python -m pytest scripts/tests/test_contrato_catalogo.py -v
"""

import hashlib
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from contratos import normalizar_encabezado

RAIZ = Path(__file__).resolve().parent.parent.parent
FIXTURE_ORIGEN = RAIZ / "scripts" / "tests" / "fixtures" / "catalogo_sintetico.json"
CATALOGO = RAIZ / "output" / "catalogo_productos.json"
ALIAS_INDEX = RAIZ / "output" / "catalogo_productos.field-aliases.json"
CONTRATO = RAIZ / "contracts" / "catalogo-productos.json"

ESPERADO_VERSION = "3.8.0"
ESPERADO_SHA_ARTIFACTO = "ebf149257a34341a815971bef973fff0dc1cb80c28bb9509e410cc16d60676d6"

CAMPOS_BINDING = [
    "sku", "nombre", "nombre_corto", "um", "linea_nombre", "linea_codigo",
    "grupo", "grupo_id", "tipo", "tipo_id", "familia", "familia_id",
    "categoria", "categoria_venta", "estado_linea", "un_bx", "peso_kg",
    "precio", "ean13", "ean14", "keywords", "orden", "descontinuado",
    "en_guia", "compromiso", "cotizable", "por_activar", "vigente",
    "origen", "derivado_de",
]


def _sha256(ruta: Path) -> str:
    return hashlib.sha256(ruta.read_bytes()).hexdigest()


def _cargar_json(ruta: Path):
    with ruta.open(encoding="utf-8") as f:
        return json.load(f)


def _leer_alias_index():
    return _cargar_json(ALIAS_INDEX)


def _alias_lookup():
    """Construye lookup canonical -> entrada del indice de alias."""
    indice = _leer_alias_index()
    lookup = {}
    for campo in indice["fields"]:
        lookup[campo["canonical"]] = campo
    return lookup, indice


# ─────────────────────────────────────────────────────────────────────────
# Envelope, versiones y pointers
# ─────────────────────────────────────────────────────────────────────────

def test_contrato_envelope_y_versiones():
    """schemaVersion 1.1.0, id, version, title, kind, status, producers."""
    contrato = _cargar_json(CONTRATO)
    assert contrato["schemaVersion"] == "1.1.0"
    assert contrato["id"] == "catalogo-productos"
    assert contrato["version"] == ESPERADO_VERSION
    assert contrato["title"] == "Catálogo maestro de productos"
    assert contrato["kind"] == "json"
    assert contrato["status"] == "active"
    assert contrato["producers"] == ["g360-master-data"]
    # No schema / schemaRef / samples (se omiten por diseno)
    assert "schema" not in contrato
    assert "schemaRef" not in contrato
    assert "samples" not in contrato


def test_producer_ref():
    """producerRef con repo, path, script, contractVersionPointer, aliasIndex."""
    contrato = _cargar_json(CONTRATO)
    pr = contrato["producerRef"]
    assert pr["repo"] == "g360-master-data"
    assert pr["path"] == "output/catalogo_productos.json"
    assert pr["script"] == "scripts/generar_catalogo_base.py"
    assert pr["contractVersionPointer"] == "/metadata/contract_version"
    assert pr["aliasIndex"]["path"] == "output/catalogo_productos.field-aliases.json"
    assert pr["aliasIndex"]["sha256"] == _sha256(ALIAS_INDEX)


def test_artifact_ref():
    """artifactRef con path, sha256 pinned e itemsPointer."""
    contrato = _cargar_json(CONTRATO)
    ar = contrato["artifactRef"]
    assert ar["path"] == "output/catalogo_productos.json"
    assert ar["sha256"] == ESPERADO_SHA_ARTIFACTO
    assert ar["itemsPointer"] == "/productos"


def test_consumidor_unico_y_versions():
    """Un solo consumer: g360-stock-api, expectsVersion == version del contrato."""
    contrato = _cargar_json(CONTRATO)
    consumidores = contrato["consumers"]
    assert len(consumidores) == 1
    c = consumidores[0]
    assert c["repo"] == "g360-stock-api"
    assert c["expectsVersion"] == ESPERADO_VERSION


# ─────────────────────────────────────────────────────────────────────────
# Bindings y joinKey
# ─────────────────────────────────────────────────────────────────────────

def test_bindings_exactos_y_30():
    """Exactamente los 30 bindings, kind json-pointer, path /productos/*/<campo>."""
    contrato = _cargar_json(CONTRATO)
    c = contrato["consumers"][0]
    bindings = c["bindings"]
    assert set(bindings.keys()) == set(CAMPOS_BINDING), (
        f"bindings: {sorted(bindings.keys())}"
    )
    assert len(bindings) == 30
    for campo in CAMPOS_BINDING:
        b = bindings[campo]
        assert b["kind"] == "json-pointer", f"{campo}: kind {b.get('kind')}"
        assert b["path"] == f"/productos/*/{campo}", f"{campo}: path {b.get('path')}"


def test_join_key():
    """joinKey: field sku, producerPath /sku, consumerPath /productos/*/sku."""
    contrato = _cargar_json(CONTRATO)
    c = contrato["consumers"][0]
    jk = c["joinKey"]
    assert jk["field"] == "sku"
    assert jk["producerPath"] == "/sku"
    assert jk["consumerPath"] == "/productos/*/sku"


# ─────────────────────────────────────────────────────────────────────────
# Fields vs alias index vs registros del artefacto (DEC-59 punto 3)
# ─────────────────────────────────────────────────────────────────────────

def test_fields_requeridos_y_alias_index_coinciden_con_registros():
    """set(contract.fields) == set(aliasIndex canonicos) == 35 claves de /productos."""
    contrato = _cargar_json(CONTRATO)
    indice = _leer_alias_index()
    datos = _cargar_json(CATALOGO)
    productos = datos["productos"]

    claves_contrato = set(contrato["fields"].keys())
    claves_alias = {c["canonical"] for c in indice["fields"]}
    claves_registros = set()
    for reg in productos:
        claves_registros.update(reg.keys())

    assert claves_contrato == claves_alias
    assert claves_contrato == claves_registros
    assert len(claves_contrato) == 35


def test_required_coherente_con_contrato_y_artefacto():
    """contract.fields[].required == true salvo dimensiones_caja (false)."""
    contrato = _cargar_json(CONTRATO)
    datos = _cargar_json(CATALOGO)
    productos = datos["productos"]
    for nombre, definicion in contrato["fields"].items():
        requerido = definicion["required"]
        puntero = definicion["pointer"]
        clave = puntero.lstrip("/")
        if nombre == "dimensiones_caja":
            assert requerido is False
            assert all(r.get(clave) is None for r in productos)
        else:
            assert requerido is True, f"{nombre}: required {requerido}"
            assert all(clave in r and r[clave] is not None for r in productos)


# ─────────────────────────────────────────────────────────────────────────
# Version 3.8.0 en todos lados (DEC-59 punto 4)
# ─────────────────────────────────────────────────────────────────────────

def test_version_coherente_en_todos_los_lugares():
    """version == expectsVersion == aliasIndex.contractVersion == metadata.contract_version == VERSION."""
    import generar_catalogo_base as gcb

    contrato = _cargar_json(CONTRATO)
    indice = _leer_alias_index()
    datos = _cargar_json(CATALOGO)

    assert contrato["version"] == ESPERADO_VERSION
    assert contrato["consumers"][0]["expectsVersion"] == ESPERADO_VERSION
    assert indice["contractVersion"] == ESPERADO_VERSION
    assert datos["metadata"]["contract_version"] == ESPERADO_VERSION
    assert gcb.VERSION == ESPERADO_VERSION


# ─────────────────────────────────────────────────────────────────────────
# Test read-only de drift (DEC-59 puntos 1 y 2)
# ─────────────────────────────────────────────────────────────────────────

def test_artefacto_sin_crc_y_sha_pinado():
    """El artefacto en disco no tiene CR y su sha256 == artifactRef.sha256."""
    contrato = _cargar_json(CONTRATO)
    raw = CATALOGO.read_bytes()
    assert b"\r" not in raw, (
        "el artefacto contiene CR: hacer git checkout-index -f -- output/catalogo_productos.json "
        "(renormalizar) y volver a verificar"
    )
    assert _sha256(CATALOGO) == contrato["artifactRef"]["sha256"], (
        "ARTIFACT_HASH_MISMATCH: renormalizar el artefacto (git checkout-index -f)"
    )


def test_alias_index_sha_igual_al_contrato():
    """sha256 del indice de alias == producerRef.aliasIndex.sha256."""
    contrato = _cargar_json(CONTRATO)
    assert _sha256(ALIAS_INDEX) == contrato["producerRef"]["aliasIndex"]["sha256"]


# ─────────────────────────────────────────────────────────────────────────
# Conciliacion sintetica del fixture (colIdArticulo -> sku via alias index)
# ─────────────────────────────────────────────────────────────────────────

def _canonical_para_alias(alias_normalizado, lookup_por_normalizado):
    """Devuelve el canonical al que resuelve un alias normalizado."""
    return lookup_por_normalizado.get(alias_normalizado)


def test_conciliacion_sintetica_fixture(tmp_path):
    """Reconciliacion offline del fixture: match por sku y nombre, conjuntos no coincidentes."""
    # Copiar fixture a tmp_path (no leer el original directamente en la verificacion).
    fixture = shutil.copy(FIXTURE_ORIGEN, tmp_path / "catalogo_sintetico.json")
    datos = _cargar_json(Path(fixture))

    lookup_canonico, indice = _alias_lookup()

    # Index normalizado: alias normalizado -> canonical
    alias_a_canonico = {}
    for campo in indice["fields"]:
        alias_a_canonico[normalizar_encabezado(campo["canonical"])] = campo["canonical"]
        for alias in campo["aliases"]:
            alias_a_canonico[normalizar_encabezado(alias)] = campo["canonical"]

    # colIdArticulo resuelve a sku (verificado contra el alias index generado).
    assert normalizar_encabezado("colIdArticulo") in alias_a_canonico
    assert alias_a_canonico[normalizar_encabezado("colIdArticulo")] == "sku"

    kardex = datos["kardex"]
    catalogo = datos["catalogo"]

    # Index del catalogo por sku (normalizado, trim/mayusculas, conserva ceros).
    catalogo_por_sku = {}
    for reg in catalogo:
        sku = normalizar_encabezado(reg["sku"])
        catalogo_por_sku[sku] = reg

    matches = []
    solo_kardex = []
    for fila in kardex:
        clave = normalizar_encabezado(fila["colIdArticulo"])  # conserva ceros
        if clave in catalogo_por_sku:
            reg_cat = catalogo_por_sku[clave]
            # Match por sku y por nombre (normalizados).
            assert normalizar_encabezado(reg_cat["nombre"]) == normalizar_encabezado(
                fila["colNomArticulo"]
            )
            matches.append(clave)
        else:
            solo_kardex.append(clave)

    solo_catalogo = [
        normalizar_encabezado(reg["sku"])
        for reg in catalogo
        if normalizar_encabezado(reg["sku"]) not in {normalizar_encabezado(f["colIdArticulo"]) for f in kardex}
    ]

    assert len(matches) == 1
    assert "ART-001" in matches
    assert solo_kardex == ["SOLO-K"]
    assert solo_catalogo == ["SOLO-C"]
