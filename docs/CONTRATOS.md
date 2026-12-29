# Contratos de campos del catalogo de productos (Q-026b)

Documenta el contrato de campos 1.1.0, el indice de alias determinista, el
generador y la verificacion local del repositorio `g360-master-data`.

## Alcance

Publica el contrato de campos del catalogo maestro de productos sin cambiar el
contenido del catalogo (`output/catalogo_productos.json`) ni modificar
repositorios consumidores (`g360-stock-api`, `g360-cli`, etc.).

## Archivos entregables

| Archivo | Contenido |
|---|---|
| `contracts/catalogo-productos.json` | Contrato de campos 1.1.0 (envelope, fields, producerRef, artifactRef, consumers). |
| `output/catalogo_productos.field-aliases.json` | Indice de alias determinista (schemaVersion 1.0.0, contractVersion 3.8.0, 35 campos). |
| `scripts/generar_field_aliases.py` | Generador del indice de alias (stdlib, sin red, sin g360). |
| `scripts/tests/test_field_aliases.py` | Tests del generador (determinismo, LF, 35 campos, tipos/required, hash). |
| `scripts/tests/test_contrato_catalogo.py` | Tests del contrato (envelope, bindings, joinKey, drift read-only, fixture). |
| `scripts/tests/fixtures/catalogo_sintetico.json` | Fixture 100% sintetico para conciliacion SKU offline. |
| `docs/CONTRATOS.md` | Este documento. |

## Contrato 1.1.0 (`contracts/catalogo-productos.json`)

Claves raíz (exactamente estas, sin `schema`, `schemaRef` ni `samples`):

- `schemaVersion`: `"1.1.0"`
- `id`: `"catalogo-productos"`
- `version`: `"3.8.0"`
- `title`: `"Catálogo maestro de productos"`
- `kind`: `"json"`
- `status`: `"active"`
- `producers`: `["g360-master-data"]`
- `fields`: 35 campos `{pointer: "/<canonical>", required: <bool>}`. `dimensiones_caja` es `required: false` (todos los valores son `null` en los 3656 registros). Los otros 34 son `required: true`.
- `producerRef`: `{repo, path, script, contractVersionPointer, aliasIndex:{path, sha256}}`. `path` es el artefacto; `script` es `scripts/generar_catalogo_base.py` (el lector de encabezados documentado es `scripts/contratos.py`).
- `artifactRef`: `{path: "output/catalogo_productos.json", sha256, itemsPointer: "/productos"}`. El sha256 pinnea los bytes exactos del artefato (ver integridad abajo).
- `consumers`: un único objeto `{repo: "g360-stock-api", expectsVersion: "3.8.0", bindings:{...}, joinKey:{field:"sku", producerPath:"/sku", consumerPath:"/productos/*/sku"}}`.

### `required = true` no significa "valor útil"

`required: true` solo significa que la clave está presente en todos los registros del
artefacto, no que el valor sea utilizable. Ejemplo: `derivado_de` es `""` en
3656/3656 y sigue `required: true`. `dimensiones_caja` tiene todos los valores
`null`, por eso es `required: false` y `type: "null"` en el índice de alias.

## Índice de alias (`output/catalogo_productos.field-aliases.json`)

Estructura: `{schemaVersion: "1.0.0", contractVersion: "3.8.0", fields:[{canonical, aliases, type, required}]}`.

- Los 35 `canonical` coinciden con `contract.fields`.
- `type` y `required` se derivan de los valores reales del artefacto (boolean antes que integer; `null` ignorado para inferir tipo; si todos son `null` -> `"null"`; mezcla de tipos no-null -> error).
- `aliases` se listan en el ORDEN de la tabla de alias (prioridad), no alfabeticamente.
- `colNomAlmacen` NO está en el índice de alias: su valor vive en `metadata.almacenes.nombres`, fuera de los 35 campos por producto.
- Colisiones resueltas: `LINEA` pertenece solo a `linea`; `linea_nombre` queda sin alias propio salvo `colNomLinea`; `PRECIO` pertenece a `precio`, nunca a `precio_fijo` (se excluyen `PRECIO_FIJO`, `PRECIO_FINAL` y vigencias); `PEDIDO` es alias de `predespacho_snapshot`; `COMPROMISO` NO es alias de ningún campo (se quitó de `predespacho_snapshot` por colisión con el canónico `compromiso`, booleano — DEC-47): `normalizar_encabezado("COMPROMISO")` coincide con el canónico `compromiso`.

## Generador (`scripts/generar_field_aliases.py`)

CLI: `python scripts/generar_field_aliases.py [--catalogo RUTA] [--salida RUTA] [--check]`
(defaults relativos a la raiz del repo).

- Lee el artefacto como UTF-8 estricto, valida `metadata.contract_version == "3.8.0"`, `/productos` no vacio y cada registro objeto.
- Deriva `type` por valores presentes (bool antes que int) y `required` (clave en todos los registros y no todos null).
- Valida que los canónicos sean exactamente los 35 y que no haya colisión canonico<->alias ni alias<->alias tras `normalizar_encabezado` (fail closed).
- Serializa: `indent=2`, `ensure_ascii=False`, UTF-8 sin BOM, LF explícito (`newline="\n"`), newline final, escritura atómica, sin timestamps.
- `--check`: no escribe; compara bytes generados vs disco. exit 0 = iguales, 1 = deriva/archivo faltante/error de validación, 2 = error de CLI.
- Modo normal imprime el SHA-256 de los bytes escritos.
- Sin red, sin dependencias nuevas, sin `g360`; `--check` 100% offline.

## Verificación local

Comando único (declara AGENTS.md):

```powershell
.\scripts\verificar.ps1
```

Ejecuta: `generar_field_aliases.py --check` (antes de pytest), `pytest scripts/tests` y `ruff check scripts`.

### `g360 contracts check` (modo local, NO --ecosystem)

Desde el worktree:

```powershell
g360 contracts check . --json
```

Debe devolver `summary.critical == 0` y `exitCode == 0`.

**No usar `--ecosystem`** hasta Q-026c-1: devuelve `USAGE_INDEX_MISSING` porque
`g360-stock-api` aún no tiene `contracts/usage-index.json`.

### Evidencia `resolveField`

Desde la raiz del workspace:

```powershell
node --input-type=module -e "import { resolveField } from './projects/g360-cli/src/lib/field-contracts.js'; import fs from 'fs'; const ai=JSON.parse(fs.readFileSync('projects/.trees/g360-master-data/feat-q026b-catalogo-campos/output/catalogo_productos.field-aliases.json','utf8')); console.log(JSON.stringify(resolveField(ai,'CODIGO')))"
```

Espera: `{canonical:"sku",type:"string",required:true}`.

## Integridad del artefacto (EOL / hash)

El contrato pinnea `artifactRef.sha256 = ebf149257a34341a815971bef973fff0dc1cb80c28bb9509e410cc16d60676d6`
y el índice de alias pinnea `producerRef.aliasIndex.sha256`. Cualquier cambio de
bytes invalida el contrato hasta actualizar los hashes.

### Clones viejos con `core.autocrlf=true`

Si el checkout del artefacto tiene CRLF (clones con `core.autocrlf=true`), el
hash falla con `ARTIFACT_HASH_MISMATCH`. Materializar LF:

```powershell
git checkout-index -f -- output/catalogo_productos.json
```

O borrar y hacer checkout de nuevo. Luego verificar: 4.704.943 bytes, 0 CR,
sha256 `ebf14925…`.

## Procedimiento obligatorio al regenerar el catalogo

El catalogo lleva `generated_at`, por lo que regenerarlo cambia sus bytes. Orden obligatorio:

1. Regenerar el catalogo (`scripts/generar_catalogo_base.py`).
2. Ejecutar `scripts/generar_field_aliases.py` (regenera el índice de alias).
3. Actualizar `artifactRef.sha256` y `producerRef.aliasIndex.sha256` en `contracts/catalogo-productos.json` con los hashes reales (nunca placeholders).
4. Ejecutar `scripts/generar_field_aliases.py --check`.
5. Ejecutar `.\scripts\verificar.ps1`.

**Deuda/riesgo documentado**: el hash fija los bytes, no autentica su origen. Un
artefacto regenerado invalida el contrato hasta actualizar los hashes. No hay
firmado de los artifacts en esta fase.

## Límites y seguridad

- Sin secretos, sin rutas absolutas de máquina, sin acceso de red en el código ni en los tests.
- Fixture 100% sintético (`scripts/tests/fixtures/catalogo_sintetico.json`): no representa datos reales.
- Los bindings `bindings[].path` y `joinKey.consumerPath` con `*`
  (`/productos/*/<campo>`) son punteros JSON lógicos sobre el payload que el
  productor conserva en memoria/cache, no rutas SQL ni destinos de `stock-api`.
- `contracts validate` devuelve exit 2 por diseño para 1.1.0: no usarlo.
