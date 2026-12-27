#!/usr/bin/env python3
"""Extrae los 7 bloques de taxonomia desde config/lineas.json y los escribe
en scripts/lineas_default.py.

La fuente de verdad es config/lineas.json (editada a mano). Este script solo
refleja ese config en scripts/lineas_default.py para que los consumidores que
aun leen el default tengan los mismos valores. No lee el generador por AST,
no escribe config/lineas.json y no ordena ni transforma las listas: escribe
los valores normalizados por contratos.cargar_lineas() (strip/upper, orden
estable).
"""

import json
from pathlib import Path

from contratos import cargar_lineas

RAIZ = Path(__file__).resolve().parent.parent
LINEAS_DEFAULT = RAIZ / "scripts" / "lineas_default.py"
CONFIG_LINEAS = RAIZ / "config" / "lineas.json"

BLOQUES = (
    "categoria_por_linea",
    "prefijos_categoria_auto",
    "categoria_default",
    "linea_nombre_a_codigo",
    "linea_grupo_a_codigo",
    "lineas_excluir",
    "lineas_proceso_codigos",
)


def extraer():
    config = cargar_lineas(CONFIG_LINEAS)
    if config["fuente"] != "config":
        motivo = config["avisos"][0] if config["avisos"] else "sin motivo"
        raise SystemExit(
            "config/lineas.json no cargo como fuente de configuracion "
            f"(fuente={config['fuente']}): {motivo}"
        )
    if config["claves_duplicadas"]:
        raise SystemExit(
            "config/lineas.json tiene claves duplicadas: "
            + "; ".join(config["claves_duplicadas"])
        )

    # Solo los 7 bloques, en orden estable (el de config), sin transformar.
    datos = {bloque: config[bloque] for bloque in BLOQUES}

    cuerpo = (
        "# Auto-generado por scripts/extraer_lineas.py desde config/lineas.json. "
        "No editar a mano.\n\n"
        "LINEAS_DEFAULT = "
        + json.dumps(datos, ensure_ascii=False, indent=2)
        + "\n"
    )
    LINEAS_DEFAULT.write_text(cuerpo, encoding="utf-8")
    print(f"Escrito {LINEAS_DEFAULT}")

    print("\nResumen de bloques extraídos:")
    for k in BLOQUES:
        v = datos[k]
        if isinstance(v, (dict, list)):
            print(f"  {k}: {len(v)} entradas")
        else:
            print(f"  {k}: {v!r}")


if __name__ == "__main__":
    extraer()
