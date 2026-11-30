#!/usr/bin/env python3
"""Inserta la definición del flujo en un paquete exportado por el propio tenant.

Por qué así: no se puede garantizar la estructura de un paquete .zip escrito desde cero.
En cambio, un paquete exportado desde Power Automate (Exportar › Paquete (.zip)) trae la
estructura y las referencias de conexión válidas para ese entorno. Este script sólo
sustituye el disparador y las acciones dentro de su definition.json y conserva todo lo demás.

Pasos:
  1. En Power Automate crea un flujo de prueba "BONOS - 02 - Aprovisionamiento SharePoint":
     disparador manual + una acción "Enviar una solicitud HTTP a SharePoint" (GET _api/web/title)
     con la conexión corporativa. Guárdalo.
  2. Exportar › Paquete (.zip). Descárgalo.
  3. python3 infrastructure/sharepoint/tools/inject_package.py <exportado.zip> -o BONOS-02-aprovisionamiento.zip
  4. Importar › Importar paquete (heredado) › selecciona BONOS-02-aprovisionamiento.zip,
     configuración "Actualizar" sobre el flujo de prueba y la conexión SharePoint existente.

El zip resultante contiene el sitio y la estructura de listas (sin datos reales ni secretos).
No lo subas al repositorio.
"""
from __future__ import annotations

import argparse
import json
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFINITION = HERE.parent / "flow" / "definition.json"
SP_API = "shared_sharepointonline"


class PackageError(RuntimeError):
    pass


def _find_definition(names):
    hits = [n for n in names if n.startswith("Microsoft.Flow/flows/") and n.endswith("/definition.json")]
    if len(hits) != 1:
        raise PackageError(f"Se esperaba exactamente un Microsoft.Flow/flows/*/definition.json; encontrados: {hits}")
    return hits[0]


def _sp_connection_key(props: dict) -> str:
    refs = props.get("connectionReferences") or {}
    keys = [k for k, v in refs.items() if SP_API in json.dumps(v).lower() or SP_API in k.lower()]
    if not keys:
        raise PackageError("El paquete no trae una referencia de conexión de SharePoint. Agrega al flujo de prueba una acción de SharePoint antes de exportar.")
    return keys[0]


def _rename_connection(node, key: str):
    if isinstance(node, dict):
        host = node.get("host")
        if isinstance(host, dict) and host.get("connectionName") == SP_API:
            host["connectionName"] = key
        for v in node.values():
            _rename_connection(v, key)
    elif isinstance(node, list):
        for v in node:
            _rename_connection(v, key)


def inject(src: Path, dst: Path, definition_path: Path = DEFINITION) -> dict:
    ours = json.loads(definition_path.read_text(encoding="utf-8"))["properties"]
    with zipfile.ZipFile(src) as zin:
        target = _find_definition(zin.namelist())
        pkg = json.loads(zin.read(target).decode("utf-8-sig"))
        props = pkg.get("properties")
        if not isinstance(props, dict) or "definition" not in props:
            raise PackageError(f"{target} no tiene properties.definition")
        key = _sp_connection_key(props)
        new_def = json.loads(json.dumps(ours["definition"]))
        _rename_connection(new_def, key)
        old_def = props["definition"]
        old_def["triggers"] = new_def["triggers"]
        old_def["actions"] = new_def["actions"]
        params = old_def.setdefault("parameters", {})
        for p, v in new_def["parameters"].items():
            params.setdefault(p, v)
        props["displayName"] = ours["displayName"]
        with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zout:
            for item in zin.infolist():
                data = json.dumps(pkg, ensure_ascii=False).encode("utf-8") if item.filename == target else zin.read(item.filename)
                zout.writestr(item, data)
    return {"definition": target, "connectionKey": key, "actions": len(new_def["actions"])}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("exported_zip", type=Path)
    ap.add_argument("-o", "--output", type=Path, required=True)
    a = ap.parse_args(argv)
    try:
        info = inject(a.exported_zip, a.output)
    except (PackageError, zipfile.BadZipFile, KeyError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(f"OK: {a.output} (definición {info['definition']}, conexión '{info['connectionKey']}', {info['actions']} acciones raíz)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
