#!/usr/bin/env python3
"""Extrae los 7 bloques de taxonomia de scripts/generar_catalogo_base.py y
escribe scripts/lineas_default.py y config/lineas.json con los mismos valores.

No se escribe a mano: lee los literales del fuente con AST para evitar
errores de copia. Usar cada vez que cambie la taxonomia del generador.
"""

import ast
import json
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
GENERADOR = RAIZ / "scripts" / "generar_catalogo_base.py"
LINEAS_DEFAULT = RAIZ / "scripts" / "lineas_default.py"
CONFIG_LINEAS = RAIZ / "config" / "lineas.json"

BLOQUES = (
    "CATEGORIA_POR_LINEA",
    "PREFIJOS_CATEGORIA_AUTO",
    "CATEGORIA_DEFAULT",
    "LINEA_NOMBRE_A_CODIGO",
    "LINEA_GRUPO_A_CODIGO",
    "LINEAS_EXCLUIR",
    "LINEAS_PROCESO_CODIGOS",
)


def _valores(arbol, nombre):
    """Devuelve el valor literal de una asignacion a nivel de modulo."""
    for nodo in arbol.body:
        if isinstance(nodo, ast.Assign):
            for target in nodo.targets:
                if isinstance(target, ast.Name) and target.id == nombre:
                    return nodo.value
        elif isinstance(nodo, ast.AnnAssign):
            if isinstance(nodo.target, ast.Name) and nodo.target.id == nombre:
                return nodo.value
    return None


def _literal_a_python(valor):
    """Convierte un nodo AST literal en su equivalente Python."""
    if isinstance(valor, ast.Constant):
        return valor.value
    if isinstance(valor, ast.Dict):
        return {_literal_a_python(k): _literal_a_python(v) for k, v in zip(valor.keys, valor.values)}
    if isinstance(valor, ast.List):
        return [_literal_a_python(e) for e in valor.elts]
    if isinstance(valor, ast.Set):
        return [_literal_a_python(e) for e in valor.elts]
    if isinstance(valor, ast.Tuple):
        return tuple(_literal_a_python(e) for e in valor.elts)
    raise ValueError(f"literal no soportado: {ast.dump(valor)}")


def extraer():
    arbol = ast.parse(GENERADOR.read_text(encoding="utf-8"))
    datos = {}
    for nombre in BLOQUES:
        nodo = _valores(arbol, nombre)
        if nodo is None:
            raise SystemExit(f"no se encontro {nombre} en {GENERADOR}")
        datos[nombre] = _literal_a_python(nodo)

    # Mapeo a los nombres de clave del config/default
    config = {
        "categoria_por_linea": datos["CATEGORIA_POR_LINEA"],
        "prefijos_categoria_auto": [
            [p, c] for p, c in datos["PREFIJOS_CATEGORIA_AUTO"]
        ],
        "categoria_default": datos["CATEGORIA_DEFAULT"],
        "linea_nombre_a_codigo": datos["LINEA_NOMBRE_A_CODIGO"],
        "linea_grupo_a_codigo": {
            f"{lin}|{grupo}": cod for (lin, grupo), cod in datos["LINEA_GRUPO_A_CODIGO"].items()
        },
        "lineas_excluir": sorted(datos["LINEAS_EXCLUIR"]),
        "lineas_proceso_codigos": sorted(datos["LINEAS_PROCESO_CODIGOS"]),
    }

    # scripts/lineas_default.py: constante LINEAS_DEFAULT con los mismos 7 bloques
    lineas_default = {
        "categoria_por_linea": datos["CATEGORIA_POR_LINEA"],
        "prefijos_categoria_auto": [
            [p, c] for p, c in datos["PREFIJOS_CATEGORIA_AUTO"]
        ],
        "categoria_default": datos["CATEGORIA_DEFAULT"],
        "linea_nombre_a_codigo": datos["LINEA_NOMBRE_A_CODIGO"],
        "linea_grupo_a_codigo": {
            f"{lin}|{grupo}": cod for (lin, grupo), cod in datos["LINEA_GRUPO_A_CODIGO"].items()
        },
        "lineas_excluir": sorted(datos["LINEAS_EXCLUIR"]),
        "lineas_proceso_codigos": sorted(datos["LINEAS_PROCESO_CODIGOS"]),
    }

    # Orden de inserción estable para la serializacion
    orden = [
        "categoria_por_linea",
        "prefijos_categoria_auto",
        "categoria_default",
        "linea_nombre_a_codigo",
        "linea_grupo_a_codigo",
        "lineas_excluir",
        "lineas_proceso_codigos",
    ]
    config_ordenado = {k: config[k] for k in orden}
    default_ordenado = {k: lineas_default[k] for k in orden}

    # Escribir scripts/lineas_default.py
    cuerpo = (
        '# Auto-generado por scripts/extraer_lineas.py desde '
        'scripts/generar_catalogo_base.py. No editar a mano.\n'
        '\n'
        'LINEAS_DEFAULT = ' + json.dumps(default_ordenado, ensure_ascii=False, indent=2) + "\n"
    )
    LINEAS_DEFAULT.write_text(cuerpo, encoding="utf-8")
    print(f"Escrito {LINEAS_DEFAULT}")

    # Escribir config/lineas.json con metadatos
    config_con_meta = {
        "version": 1,
        "descripcion": (
            "Taxonomia de lineas (linea->categoria, prefijos, default, nombres, "
            "grupo->codigo, excluir, procesos). EDITAR AQUI: el generador y el "
            "validador leen este archivo via contratos.cargar_lineas(). "
            "El API de stock (g360-stock-api/app/core/constants.py) replica esta "
            "misma taxonomia: si cambia el schema, validar_taxonomia.py detecta "
            "la divergencia y bloquea la subida del catalogo."
        ),
    }
    config_con_meta.update(config_ordenado)
    CONFIG_LINEAS.write_text(
        json.dumps(config_con_meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"Escrito {CONFIG_LINEAS}")

    # Resumen
    print("\nResumen de bloques extraídos:")
    for k in orden:
        v = config_ordenado[k]
        if isinstance(v, dict) or isinstance(v, list):
            print(f"  {k}: {len(v)} entradas")
        else:
            print(f"  {k}: {v!r}")


if __name__ == "__main__":
    extraer()
