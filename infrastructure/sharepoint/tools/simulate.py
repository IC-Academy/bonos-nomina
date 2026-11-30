#!/usr/bin/env python3
"""Simulador local del flujo AUDITAR/APLICAR.

Reproduce en Python la misma lógica de decisión del flujo (flow/definition.json) sobre una
"foto" del sitio (JSON con listas y campos tal como los devuelve la API REST con
odata=nometadata). Sirve para revisar el plan y probar idempotencia sin tocar SharePoint.

No sustituye la prueba real en Power Automate: valida la lógica, no las expresiones.

Uso:
  python3 tools/simulate.py fixtures/estado-inicial.ejemplo.json            # AUDITAR
  python3 tools/simulate.py fixtures/estado-inicial.ejemplo.json --aplicar  # APLICAR simulado (2 pasadas)
"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import build  # noqa: E402


def field_state(f: dict, fields: list) -> tuple:
    by_name = [x for x in fields if x["InternalName"] == f["internalName"]]
    equiv = [x for x in fields if x["InternalName"] != f["internalName"] and not x.get("Hidden")
             and (x["InternalName"].lower() == f["internalName"].lower() or x["Title"].lower() == f["displayName"].lower())]
    if by_name:
        n = by_name[0]
        if "*" not in f["compatibleTypes"] and n["TypeAsString"] not in f["compatibleTypes"]:
            return "REVISAR", n
        if (f["indexed"] and n.get("Indexed") is not True) or (f["unique"] and n.get("EnforceUniqueValues") is not True):
            return "AJUSTAR", n
        return "OK", n
    if equiv or not f["create"]:
        return "REVISAR", None
    return "FALTANTE", None


def _new_field(f: dict) -> dict:
    import xml.etree.ElementTree as ET
    el = ET.fromstring(f["createBody"]["parameters"]["SchemaXml"])
    return {
        "Title": el.get("DisplayName"), "InternalName": el.get("DisplayName"),  # sin Options: deriva de DisplayName
        "TypeAsString": el.get("Type"), "Required": el.get("Required") == "TRUE",
        "Indexed": el.get("Indexed") == "TRUE", "EnforceUniqueValues": el.get("EnforceUniqueValues") == "TRUE",
        "Hidden": False,
    }


def run(cfg: dict, state: dict, aplicar: bool) -> tuple:
    """Devuelve (reporte, resumen, estado_final). `state` no se modifica."""
    state = copy.deepcopy(state)
    report = []
    total = 2 if aplicar else 1
    for pasada in range(1, total + 1):
        write = aplicar and pasada == 1
        site_lists = {l["Title"].lower(): l for l in state["lists"] if l["Title"].startswith("Bonos_")}

        def rep(lista, objeto, nombre, estado, accion, resultado, detalle=""):
            report.append({"pasada": pasada, "lista": lista, "objeto": objeto, "nombre": nombre, "estado": estado,
                           "accion": accion, "resultado": resultado, "detalle": detalle})

        for L in cfg["lists"]:
            t = L["title"]
            sl = site_lists.get(t.lower())
            if sl is None:
                if write:
                    sl = {"Title": t, "BaseTemplate": L["baseTemplate"], "EnableVersioning": False, "MajorVersionLimit": 0,
                          "ItemCount": 0, "fields": [{"Title": "Title", "InternalName": "Title", "TypeAsString": "Text", "Required": True,
                                                       "Indexed": False, "EnforceUniqueValues": False, "Hidden": False}]}
                    state["lists"].append(sl)
                    rep(t, "LISTA", t, "FALTANTE", "CREAR", "APLICADO")
                else:
                    rep(t, "LISTA", t, "FALTANTE", "CREAR", "PENDIENTE", ", ".join(L["fieldNames"]))
                    continue
            same_tpl = sl["BaseTemplate"] == L["baseTemplate"]
            rep(t, "LISTA", t, "EXISTE" if same_tpl else "PLANTILLA_DIFERENTE", "NINGUNA", "OK" if same_tpl else "REVISAR",
                f"Elementos={sl.get('ItemCount')}")
            if L["versioning"]["enabled"] and sl.get("EnableVersioning") is not True:
                if write:
                    sl["EnableVersioning"] = True
                    sl["MajorVersionLimit"] = L["versioningBody"]["MajorVersionLimit"]
                    rep(t, "VERSIONADO", t, "VERSIONADO_DESACTIVADO", "ACTUALIZAR", "APLICADO")
                else:
                    rep(t, "VERSIONADO", t, "VERSIONADO_DESACTIVADO", "ACTUALIZAR", "PENDIENTE")
            for f in L["fields"]:
                st, n = field_state(f, sl["fields"])
                name = f["internalName"]
                if st == "FALTANTE":
                    if write:
                        sl["fields"].append(_new_field(f))
                        rep(t, "CAMPO", name, st, "CREAR", "APLICADO")
                    else:
                        rep(t, "CAMPO", name, st, "CREAR", "PENDIENTE", f["createBody"]["parameters"]["SchemaXml"])
                elif st == "AJUSTAR":
                    if write:
                        n["Indexed"] = True
                        if f["unique"]:
                            n["EnforceUniqueValues"] = True
                        rep(t, "INDICE_UNICIDAD", name, "PENDIENTE_INDICE_O_UNICIDAD", "ACTUALIZAR", "APLICADO")
                    else:
                        rep(t, "INDICE_UNICIDAD", name, "PENDIENTE_INDICE_O_UNICIDAD", "ACTUALIZAR", "PENDIENTE")
                elif st == "OK":
                    differs = f["required"] is not None and f["required"] != n.get("Required")
                    rep(t, "CAMPO", name, "REQUERIDO_DIFIERE" if differs else "EXISTE", "NINGUNA",
                        "ADVERTENCIA" if differs else "OK", f"Tipo={n['TypeAsString']}")
                else:
                    rep(t, "CAMPO", name, "INCOMPATIBLE_O_EQUIVALENTE", "REVISAR", "REVISAR",
                        f"Encontrado={n['TypeAsString'] if n else 'equivalente/no existe'}")
    last = total

    def cnt(pred):
        return sum(1 for r in report if pred(r))

    errores = cnt(lambda r: r["resultado"] == "ERROR")
    pend_tras = cnt(lambda r: r["resultado"] == "PENDIENTE" and r["pasada"] == 2)
    pend_plan = cnt(lambda r: r["resultado"] == "PENDIENTE" and r["pasada"] == 1)
    aplicados = cnt(lambda r: r["resultado"] == "APLICADO")
    revisar = cnt(lambda r: r["resultado"] == "REVISAR" and r["pasada"] == last)
    if errores or pend_tras:
        final = "FALLIDO"
    elif revisar:
        final = "REVISION_REQUERIDA"
    elif aplicados:
        final = "APLICADO"
    elif pend_plan:
        final = "CAMBIOS_PENDIENTES"
    else:
        final = "SIN_CAMBIOS"
    summary = {"modo": "APLICAR" if aplicar else "AUDITAR", "errores": errores, "aplicados": aplicados, "pendientesPlan": pend_plan,
               "pendientesTrasAplicar": pend_tras, "revisionRequerida": revisar, "estadoFinal": final}
    return report, summary, state


def main(argv) -> int:
    if not argv:
        print(__doc__)
        return 2
    cfg = json.loads((ROOT / "flow" / "flow-config.json").read_text(encoding="utf-8"))
    state = json.loads(Path(argv[0]).read_text(encoding="utf-8"))
    report, summary, _ = run(cfg, state, "--aplicar" in argv)
    for r in report:
        if r["resultado"] not in ("OK",):
            print(f"[p{r['pasada']}] {r['resultado']:<11} {r['lista']:<22} {r['objeto']:<16} {r['nombre']:<22} {r['estado']}")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 1 if summary["estadoFinal"] == "FALLIDO" else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
