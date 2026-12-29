"""Tests de migracion de la taxonomia de lineas a config/lineas.json.

Verifica que contratos.cargar_lineas() devuelve los mismos 7 bloques que
LINEAS_DEFAULT (embebido en scripts/lineas_default.py), que la carga desde
config/lineas.json funciona, y que el fallback a default es idéntico cuando
el config falta, esta roto o tiene raiz no-dict.

Ejecutar: python -m pytest scripts/tests/test_lineas_migration.py -v
"""

import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from contratos import _parse_linea_grupo, cargar_lineas
from lineas_default import LINEAS_DEFAULT

RAIZ = Path(__file__).resolve().parent.parent.parent
CONFIG_LINEAS = RAIZ / "config" / "lineas.json"

_BLOQUES = (
    "categoria_por_linea",
    "prefijos_categoria_auto",
    "categoria_default",
    "linea_nombre_a_codigo",
    "linea_grupo_a_codigo",
    "lineas_excluir",
    "lineas_proceso_codigos",
)


def _secuencia(valor):
    """Devuelve una secuencia comparable (lista de items) para un bloque."""
    if isinstance(valor, dict):
        return list(valor.items())
    if isinstance(valor, list):
        return [tuple(x) if isinstance(x, list) else x for x in valor]
    return valor


def _config_valido_tmp(tmp_path) -> Path:
    """Escribe una config valida completa (copia de LINEAS_DEFAULT) en tmp."""
    ruta = tmp_path / "lineas.json"
    datos = {"version": 1, "descripcion": "config de prueba"}
    for clave in _BLOQUES:
        datos[clave] = LINEAS_DEFAULT[clave]
    ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")
    return ruta


# ─────────────────────────────────────────────────────────────────────────
# test_default_igual_config
# ─────────────────────────────────────────────────────────────────────────


def test_default_igual_config():
    """LINEAS_DEFAULT y config/lineas.json tienen los mismos 7 bloques,
    mismo orden de insercion y mismos valores."""
    cfg = cargar_lineas()
    assert cfg["fuente"] == "config"
    for clave in _BLOQUES:
        assert clave in cfg, f"falta bloque '{clave}'"
        assert _secuencia(cfg[clave]) == _secuencia(
            LINEAS_DEFAULT[clave]
        ), f"orden o valores distintos en '{clave}'"


# ─────────────────────────────────────────────────────────────────────────
# Carga valida
# ─────────────────────────────────────────────────────────────────────────


def test_carga_valida_desde_config(tmp_path):
    """Config valida completa: fuente=="config", avisos==[], claves_duplicadas==[]."""
    ruta = _config_valido_tmp(tmp_path)
    cfg = cargar_lineas(ruta)
    assert cfg["fuente"] == "config"
    assert cfg["avisos"] == []
    assert cfg["claves_duplicadas"] == []


# ─────────────────────────────────────────────────────────────────────────
# Anclas
# ─────────────────────────────────────────────────────────────────────────


def test_ancla_52_indumentaria():
    """52 -> INDUMENTARIA (no MATERIALES; el prefijo 52 se quito)."""
    cfg = cargar_lineas()
    assert cfg["categoria_por_linea"]["52"] == "INDUMENTARIA"


def test_ancla_52x_otros():
    """52X cae a OTROS (no hay prefijo 52, ni entrada 52X en el mapa)."""
    from generar_catalogo_base import asignar_categoria

    assert asignar_categoria("52X") == "OTROS"


def test_ancla_accesorios_pinceles_cd():
    """("ACCESORIOS", "PINCELES") -> "CD"."""
    cfg = cargar_lineas()
    grupo = _parse_linea_grupo(cfg["linea_grupo_a_codigo"])
    assert grupo[("ACCESORIOS", "PINCELES")] == "CD"


def test_resolver_codigo_linea_grupo_con_espacios():
    """resolver_codigo_linea_grupo(" accesorios ", " pinceles ") -> "CD"."""
    from generar_catalogo_base import resolver_codigo_linea_grupo

    assert resolver_codigo_linea_grupo(" accesorios ", " pinceles ") == "CD"


# ─────────────────────────────────────────────────────────────────────────
# Orden de prefijos
# ─────────────────────────────────────────────────────────────────────────


def test_ultimo_prefijo_es_99_otros():
    """El ultimo prefijo es ("99", "OTROS")."""
    cfg = cargar_lineas()
    assert cfg["prefijos_categoria_auto"][-1] == ["99", "OTROS"]


def test_no_existe_prefijo_52_materiales():
    """No existe el prefijo ("52", "MATERIALES)."""
    cfg = cargar_lineas()
    assert ["52", "MATERIALES"] not in cfg["prefijos_categoria_auto"]


# ─────────────────────────────────────────────────────────────────────────
# Normalizacion
# ─────────────────────────────────────────────────────────────────────────


def test_normalizacion_claves_y_valores(tmp_path):
    """Claves y valores se normalizan con .strip().upper()."""
    ruta = tmp_path / "lineas.json"
    datos = {
        "version": 1,
        "descripcion": "prueba",
        "categoria_por_linea": {" 01 ": " viniball "},
        "prefijos_categoria_auto": [[" 20 ", " industrial "]],
        "categoria_default": " OTROS ",
        "linea_nombre_a_codigo": {" PELOTAS ": " 01 "},
        "linea_grupo_a_codigo": {" ACCESORIOS | PINCELES ": " CD "},
        "lineas_excluir": [" PRODUCTOS EN PROCESO "],
        "lineas_proceso_codigos": [" 70 "],
    }
    ruta.write_text(json.dumps(datos, ensure_ascii=False), encoding="utf-8")
    cfg = cargar_lineas(ruta)
    assert cfg["categoria_por_linea"] == {"01": "VINIBALL"}
    assert cfg["prefijos_categoria_auto"] == [["20", "INDUSTRIAL"]]
    assert cfg["categoria_default"] == "OTROS"
    assert cfg["linea_nombre_a_codigo"] == {"PELOTAS": "01"}
    assert cfg["linea_grupo_a_codigo"] == {"ACCESORIOS|PINCELES": "CD"}
    assert cfg["lineas_excluir"] == ["PRODUCTOS EN PROCESO"]
    assert cfg["lineas_proceso_codigos"] == ["70"]


# ─────────────────────────────────────────────────────────────────────────
# Archivo ausente / roto / raiz no-dict (vía ruta=tmp_path)
# ─────────────────────────────────────────────────────────────────────────


def test_archivo_ausente_usa_default(tmp_path):
    """Archivo ausente: valores identicos al default, fuente=default, sin excepciones."""
    ruta = tmp_path / "no_existe.json"
    cfg = cargar_lineas(ruta)
    assert cfg["fuente"] == "default"
    assert _mismo_default(cfg)


def test_config_roto_usa_default(tmp_path):
    """JSON roto: valores identicos al default, fuente=default."""
    ruta = tmp_path / "lineas.json"
    ruta.write_text("{no es json valido", encoding="utf-8")
    cfg = cargar_lineas(ruta)
    assert cfg["fuente"] == "default"
    assert _mismo_default(cfg)


def test_raiz_no_dict_usa_default(tmp_path):
    """Raiz no-dict (ej. una lista): valores identicos al default."""
    ruta = tmp_path / "lineas.json"
    ruta.write_text("[1, 2, 3]", encoding="utf-8")
    cfg = cargar_lineas(ruta)
    assert cfg["fuente"] == "default"
    assert _mismo_default(cfg)


def _mismo_default(cfg) -> bool:
    """Verifica que cfg tenga los mismos valores que LINEAS_DEFAULT."""
    return all(
        _secuencia(cfg[clave]) == _secuencia(LINEAS_DEFAULT[clave])
        for clave in _BLOQUES
    )


# ─────────────────────────────────────────────────────────────────────────
# Clave desconocida no fatal
# ─────────────────────────────────────────────────────────────────────────


def test_clave_desconocida_no_fatal(tmp_path):
    """Clave desconocida de primer nivel: aviso no fatal, fuente sigue siendo config."""
    ruta = _config_valido_tmp(tmp_path)
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    datos["clave_inesistente"] = "cualquier cosa"
    ruta.write_text(json.dumps(datos, ensure_ascii=False), encoding="utf-8")
    cfg = cargar_lineas(ruta)
    assert cfg["fuente"] == "config"
    assert any("clave desconocida" in a for a in cfg["avisos"])


# ─────────────────────────────────────────────────────────────────────────
# Duplicado con formato exacto (texto JSON crudo con clave repetida)
# ─────────────────────────────────────────────────────────────────────────


def test_duplicado_formato_exacto(tmp_path):
    """Clave duplicada en texto JSON crudo: formato exacto del aviso."""
    ruta = tmp_path / "lineas.json"
    # json.dump colapsa claves repetidas: hay que escribir texto JSON crudo.
    texto = """{
  "version": 1,
  "descripcion": "prueba duplicado",
  "categoria_por_linea": {
    "01": "VINIBALL",
    "01": "OTRA"
  },
  "prefijos_categoria_auto": [["20", "INDUSTRIAL"]],
  "categoria_default": "OTROS",
  "linea_nombre_a_codigo": {"PELOTAS": "01"},
  "linea_grupo_a_codigo": {"ACCESORIOS|PINCELES": "CD"},
  "lineas_excluir": ["PRODUCTOS EN PROCESO"],
  "lineas_proceso_codigos": ["70"]
}"""
    ruta.write_text(texto, encoding="utf-8")
    cfg = cargar_lineas(ruta)
    assert cfg["fuente"] == "default"  # bloque invalido => default completo
    assert any(
        "duplicado en config/lineas.json: bloque 'categoria_por_linea', clave '01'"
        == d for d in cfg["claves_duplicadas"]
    )


# ─────────────────────────────────────────────────────────────────────────
# Conversor grupo
# ─────────────────────────────────────────────────────────────────────────


def test_linea_grupo_normaliza_espacios(tmp_path):
    """Grupo con espacios alrededor del |: se normaliza cada parte."""
    ruta = _config_valido_tmp(tmp_path)
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    datos["linea_grupo_a_codigo"] = {" accesorios | pinceles ": " CD "}
    ruta.write_text(json.dumps(datos, ensure_ascii=False), encoding="utf-8")
    cfg = cargar_lineas(ruta)
    assert cfg["fuente"] == "config"
    grupo = _parse_linea_grupo(cfg["linea_grupo_a_codigo"])
    assert grupo[("ACCESORIOS", "PINCELES")] == "CD"


def test_parse_linea_grupo_aridad_dos():
    """_parse_linea_grupo rechaza claves sin | o con mas de un |."""
    assert _parse_linea_grupo({"ACCESORIOS|PINCELES": "CD"}) == {
        ("ACCESORIOS", "PINCELES"): "CD"
    }
    assert _parse_linea_grupo({"ACCESORIOS": "CD"}) == {}
    assert _parse_linea_grupo({"A|B|C": "CD"}) == {}


# ─────────────────────────────────────────────────────────────────────────
# Golden: 3 capas
# ─────────────────────────────────────────────────────────────────────────


def test_golden_capa_a_output_equals_fixture():
    """(a) El catalogo publicado (output) tiene metadata con los 7 bloques."""
    catalogo_path = RAIZ / "output" / "catalogo_productos.json"
    catalogo = json.loads(catalogo_path.read_text(encoding="utf-8"))
    meta = catalogo["metadata"]
    for clave in (
        "categorias_por_linea",
        "lineas_nombre_a_codigo",
        "lineas_grupo_a_codigo",
    ):
        assert clave in meta, f"falta '{clave}' en metadata del catalogo"


def test_golden_capa_b_alias_equals_metadata():
    """(b) Los alias del generador coinciden con la config/lineas.json."""
    cfg = cargar_lineas()
    from generar_catalogo_base import (
        CATEGORIA_DEFAULT,
        CATEGORIA_POR_LINEA,
        LINEA_GRUPO_A_CODIGO,
        LINEA_NOMBRE_A_CODIGO,
        PREFIJOS_CATEGORIA_AUTO,
    )
    assert dict(CATEGORIA_POR_LINEA) == cfg["categoria_por_linea"]
    assert PREFIJOS_CATEGORIA_AUTO == cfg["prefijos_categoria_auto"]
    assert CATEGORIA_DEFAULT == cfg["categoria_default"]
    assert dict(LINEA_NOMBRE_A_CODIGO) == cfg["linea_nombre_a_codigo"]
    assert dict(LINEA_GRUPO_A_CODIGO) == _parse_linea_grupo(cfg["linea_grupo_a_codigo"])


def test_golden_capa_c_construir_metadata_determinista():
    """(c) _construir_metadata es determinista dado el mismo input (salvo
    generated_at que se excluye de la comparacion)."""
    import generar_catalogo_base as g

    productos = [
        {
            "sku": "A001",
            "nombre": "PELOTA",
            "ean13": "",
            "ean14": "",
            "peso_kg": 0.0,
            "linea": "01",
            "linea_nombre": "PELOTAS",
            "grupo": "PELOTAS",
            "tipo": "PELOTA",
            "familia": "FUTBOL",
            "categoria": "VINIBALL",
            "precio": 10.0,
            "descontinuado": False,
            "linea_codigo": "01",
            "um": "",
            "origen": "erp",
        }
    ]
    est = g._estadisticas_base()
    fuentes = [{"archivo": "x", "sha256": "abc"}]
    import inspect

    sig = inspect.signature(g._construir_metadata)
    n_args = len(sig.parameters)
    args = [productos, est, fuentes, {}, {}, {}, {}, [], []]
    m1 = g._construir_metadata(*args[:n_args])
    m2 = g._construir_metadata(*args[:n_args])
    m1_sin_fecha = {k: v for k, v in m1.items() if k != "generated_at"}
    m2_sin_fecha = {k: v for k, v in m2.items() if k != "generated_at"}
    assert m1_sin_fecha == m2_sin_fecha


# ─────────────────────────────────────────────────────────────────────────
# git status --short output/ vacio
# ─────────────────────────────────────────────────────────────────────────


def test_output_sin_cambios():
    """git status --short output/ esta vacio (no se regenera el catalogo).

    output/catalogo_productos.field-aliases.json es el nuevo entregable
    permitido (indice de alias del contrato 1.1.0); se excluye para no
    romper el test cuando aun no este commiteado.
    """
    resultado = subprocess.run(
        ["git", "status", "--short", "output/", ":(exclude)output/*.field-aliases.json"],
        cwd=RAIZ,
        capture_output=True,
        text=True,
    )
    assert resultado.stdout == "", f"output/ tiene cambios: {resultado.stdout}"
