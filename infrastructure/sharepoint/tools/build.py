#!/usr/bin/env python3
"""Genera los artefactos de aprovisionamiento a partir de schema.json.

Salidas (todas reproducibles, no editar a mano):
  field-definitions.json            XML CAML de cada campo + metadatos de comparación
  flow/flow-config.json             configuración que se pega en la acción "Esquema" del flujo
  flow/definition.json              definición de referencia del flujo (lenguaje de Logic Apps)
  flow/flow-actions.md              listado legible de cada acción, con entradas y expresiones
  rest-requests.json                catálogo de solicitudes REST que usa el flujo

Uso:  python3 infrastructure/sharepoint/tools/build.py [--check]
  --check  no escribe; falla si los archivos generados no coinciden con schema.json.

Sólo biblioteca estándar de Python 3.8+.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from xml.sax.saxutils import quoteattr, escape

ROOT = Path(__file__).resolve().parent.parent
SCHEMA_PATH = ROOT / "schema.json"

BASE_TEMPLATES = {"GenericList": 100, "DocumentLibrary": 101}

# Tipo lógico del esquema -> valores de TypeAsString que se aceptan como compatibles.
COMPATIBLE_TYPES = {
    "Text": ["Text"],
    "Note": ["Note"],
    "Integer": ["Number", "Integer"],
    "Currency": ["Currency"],
    "Boolean": ["Boolean"],
    "Date": ["DateTime"],
    "DateTime": ["DateTime"],
    "Choice": ["Choice"],
    "User": ["User"],
    "URL": ["URL"],
    "Any": ["*"],
}

NAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9]{0,31}$")
MAX_INDEXES_PER_LIST = 20  # límite documentado de SharePoint Online
UNIQUE_ALLOWED = {"Text", "Integer", "Currency", "Date", "DateTime", "Choice", "User"}
INDEX_FORBIDDEN = {"Note", "URL", "Any"}

DOCS = {
    "lists": "https://learn.microsoft.com/en-us/sharepoint/dev/sp-add-ins/working-with-lists-and-list-items-with-rest",
    "basic": "https://learn.microsoft.com/en-us/sharepoint/dev/sp-add-ins/complete-basic-operations-using-sharepoint-rest-endpoints",
    "fields": "https://learn.microsoft.com/en-us/previous-versions/office/developer/sharepoint-rest-reference/dn600182(v=office.15)",
    "odata": "https://learn.microsoft.com/en-us/sharepoint/dev/sp-add-ins/use-odata-query-operations-in-sharepoint-rest-requests",
    "pa_http": "https://learn.microsoft.com/sharepoint/dev/business-apps/power-automate/guidance/working-with-send-sp-http-request",
    "field_xml": "https://learn.microsoft.com/en-us/sharepoint/dev/schema/field-element-field",
}


class SchemaError(ValueError):
    pass


# --------------------------------------------------------------------------- esquema
def load_schema(path: Path = SCHEMA_PATH) -> dict:
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


def validate_schema(schema: dict) -> list:
    """Devuelve la lista de errores (vacía si el esquema es válido)."""
    errors = []
    prefix = schema.get("listPrefix", "Bonos_")
    titles = set()
    for lst in schema.get("lists", []):
        t = lst.get("title", "")
        if not t.startswith(prefix):
            errors.append(f"{t}: la lista no usa el prefijo {prefix}")
        if t in titles:
            errors.append(f"{t}: lista duplicada")
        titles.add(t)
        if lst.get("template") not in BASE_TEMPLATES:
            errors.append(f"{t}: plantilla desconocida {lst.get('template')}")
        names = set()
        indexes = 0
        for f in lst.get("fields", []):
            n, ty = f.get("name", ""), f.get("type")
            where = f"{t}.{n}"
            if not NAME_RE.match(n):
                errors.append(f"{where}: nombre interno inválido (letras/dígitos, máx. 32)")
            if n.lower() in names:
                errors.append(f"{where}: columna duplicada en la lista")
            names.add(n.lower())
            if ty not in COMPATIBLE_TYPES:
                errors.append(f"{where}: tipo desconocido {ty}")
                continue
            if ty == "Any" and not f.get("existingOnly"):
                errors.append(f"{where}: tipo Any sólo se permite con existingOnly")
            if f.get("unique"):
                if ty not in UNIQUE_ALLOWED:
                    errors.append(f"{where}: el tipo {ty} no admite unicidad")
                if not f.get("indexed"):
                    errors.append(f"{where}: unique requiere indexed")
                if not f.get("required"):
                    errors.append(f"{where}: unique requiere required (evita múltiples vacíos)")
            if f.get("indexed"):
                if ty in INDEX_FORBIDDEN:
                    errors.append(f"{where}: el tipo {ty} no se puede indexar")
                indexes += 1
            if ty == "Choice":
                ch = f.get("choices") or []
                if not ch:
                    errors.append(f"{where}: Choice sin opciones")
                if len(set(ch)) != len(ch):
                    errors.append(f"{where}: opciones duplicadas")
                if "default" in f and f["default"] not in ch:
                    errors.append(f"{where}: default fuera de las opciones")
            elif "choices" in f:
                errors.append(f"{where}: choices sólo aplica a Choice")
        if indexes > MAX_INDEXES_PER_LIST:
            errors.append(f"{t}: {indexes} índices > {MAX_INDEXES_PER_LIST}")
    return errors


# --------------------------------------------------------------------------- XML de campos
def _b(v: bool) -> str:
    return "TRUE" if v else "FALSE"


def field_xml(field: dict, defaults: dict) -> str:
    """XML CAML (elemento Field) para CreateFieldAsXml.

    DisplayName = Name = nombre interno. Sin AddFieldInternalNameHint, SharePoint deriva el
    nombre interno del DisplayName; al ser iguales (sin espacios ni acentos) el nombre interno
    resultante es exactamente `name`. El nombre visible se puede cambiar después sin afectar
    el nombre interno.
    """
    n, ty = field["name"], field["type"]
    attrs = [
        ("Name", n), ("StaticName", n), ("DisplayName", n),
        ("Required", _b(field.get("required", False))),
    ]
    if field.get("indexed"):
        attrs.append(("Indexed", "TRUE"))
    if field.get("unique"):
        attrs.append(("EnforceUniqueValues", "TRUE"))
    inner = ""
    if ty == "Text":
        attrs = [("Type", "Text")] + attrs + [("MaxLength", str(defaults.get("textMaxLength", 255)))]
    elif ty == "Note":
        attrs = [("Type", "Note")] + attrs + [("NumLines", str(defaults.get("noteLines", 6))), ("RichText", "FALSE"), ("AppendOnly", "FALSE")]
    elif ty == "Integer":
        attrs = [("Type", "Number")] + attrs + [("Decimals", "0")]
    elif ty == "Currency":
        attrs = [("Type", "Currency")] + attrs + [("Decimals", "2"), ("LCID", str(defaults.get("currencyLcid", 2058)))]
    elif ty == "Boolean":
        attrs = [("Type", "Boolean")] + attrs
    elif ty == "Date":
        attrs = [("Type", "DateTime")] + attrs + [("Format", "DateOnly")]
    elif ty == "DateTime":
        attrs = [("Type", "DateTime")] + attrs + [("Format", "DateTime")]
    elif ty == "Choice":
        attrs = [("Type", "Choice")] + attrs + [("Format", "Dropdown"), ("FillInChoice", "FALSE")]
        inner += "<CHOICES>" + "".join(f"<CHOICE>{escape(c)}</CHOICE>" for c in field["choices"]) + "</CHOICES>"
    elif ty == "User":
        attrs = [("Type", "User")] + attrs + [("List", "UserInfo"), ("ShowField", "ImnName"), ("UserSelectionMode", "PeopleOnly"), ("UserSelectionScope", "0"), ("Mult", "FALSE")]
    elif ty == "URL":
        attrs = [("Type", "URL")] + attrs + [("Format", "Hyperlink")]
    else:
        raise SchemaError(f"No se genera XML para el tipo {ty}")
    if "default" in field:
        d = field["default"]
        if isinstance(d, bool):
            d = "1" if d else "0"
        inner += f"<Default>{escape(str(d))}</Default>"
    attr_txt = " ".join(f"{k}={quoteattr(v)}" for k, v in attrs)
    return f"<Field {attr_txt}>{inner}</Field>" if inner else f"<Field {attr_txt} />"


def build_field_definitions(schema: dict) -> dict:
    defaults = schema.get("defaults", {})
    out = {"$comment": "GENERADO por tools/build.py desde schema.json. No editar.", "schemaVersion": schema["schemaVersion"], "lists": []}
    for lst in schema["lists"]:
        fields = []
        for f in lst["fields"]:
            creatable = not f.get("builtIn") and not f.get("existingOnly")
            fields.append({
                "internalName": f["name"],
                "logicalType": f["type"],
                "compatibleTypes": COMPATIBLE_TYPES[f["type"]],
                "required": f.get("required", False) if creatable else None,
                "indexed": bool(f.get("indexed") or f.get("unique")),
                "unique": bool(f.get("unique")),
                "create": creatable,
                "schemaXml": field_xml(f, defaults) if creatable else None,
            })
        out["lists"].append({"title": lst["title"], "baseTemplate": BASE_TEMPLATES[lst["template"]], "fields": fields})
    return out


# --------------------------------------------------------------------------- configuración del flujo
def build_flow_config(schema: dict) -> dict:
    fd = build_field_definitions(schema)
    vdef = schema.get("defaults", {}).get("versioning", {})
    lists = []
    for lst, gen in zip(schema["lists"], fd["lists"]):
        ver = {**vdef, **lst.get("versioning", {})}
        fields = []
        for g in gen["fields"]:
            adjust = {"__metadata": {"type": "SP.Field"}, "Indexed": True}
            if g["unique"]:
                adjust["EnforceUniqueValues"] = True
            fields.append({
                "internalName": g["internalName"],
                "displayName": g["internalName"],
                "create": g["create"],
                "compatibleTypes": g["compatibleTypes"],
                "required": g["required"],
                "indexed": g["indexed"],
                "unique": g["unique"],
                "createBody": {"parameters": {"__metadata": {"type": "SP.XmlSchemaFieldCreationInformation"}, "SchemaXml": g["schemaXml"]}} if g["create"] else None,
                "adjustBody": adjust if g["indexed"] else None,
            })
        lists.append({
            "title": lst["title"],
            "baseTemplate": gen["baseTemplate"],
            "description": lst.get("description", ""),
            "createBody": {
                "__metadata": {"type": "SP.List"},
                "AllowContentTypes": True,
                "BaseTemplate": gen["baseTemplate"],
                "ContentTypesEnabled": False,
                "Description": lst.get("description", ""),
                "Title": lst["title"],
            },
            "versioning": {"enabled": bool(ver.get("enabled")), "majorVersionLimit": ver.get("majorVersionLimit")},
            "versioningBody": {"__metadata": {"type": "SP.List"}, "EnableVersioning": True, "MajorVersionLimit": ver.get("majorVersionLimit", 50)},
            "auditItemsSelect": lst.get("auditItemsSelect", ""),
            "fieldNames": [f["internalName"] for f in fields if f["create"]],
            "fields": fields,
        })
    return {"schemaVersion": schema["schemaVersion"], "site": schema["site"], "listPrefix": schema["listPrefix"], "lists": lists}


# --------------------------------------------------------------------------- definición del flujo
H_GET = {"Accept": "application/json;odata=nometadata"}
H_POST = {"Accept": "application/json;odata=verbose", "Content-Type": "application/json;odata=verbose"}
H_MERGE = {**H_POST, "X-HTTP-Method": "MERGE", "IF-MATCH": "*"}
RETRY = {"type": "exponential", "count": 6, "interval": "PT10S", "minimumInterval": "PT5S", "maximumInterval": "PT2M"}
L = "items('Por_Cada_Lista')"
F = "items('Por_Cada_Campo')"
N = "first(body('Campo_Por_Nombre'))"
LIST_GUID = "lists(guid'@{body('GET_Lista')?['Id']}')"


def sp_http(method: str, uri: str, headers: dict, body: str | None = None) -> dict:
    params = {"dataset": "@variables('Sitio')", "parameters/method": method, "parameters/uri": uri, "parameters/headers": headers}
    if body is not None:
        params["parameters/body"] = body
    return {
        "type": "OpenApiConnection",
        "inputs": {
            "host": {"apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline", "connectionName": "shared_sharepointonline", "operationId": "HttpRequest"},
            "parameters": params,
            "authentication": "@parameters('$authentication')",
            "retryPolicy": RETRY,
        },
    }


def ok(action: str) -> str:
    sc = f"int(coalesce(outputs('{action}')?['statusCode'],0))"
    return f"and(greaterOrEquals({sc},200),less({sc},300))"


def err_detail(action: str) -> str:
    return f"@{{concat('HTTP ', string(outputs('{action}')?['statusCode']), ' ', take(string(outputs('{action}')?['body']), 800))}}"


def report(objeto: str, nombre: str, estado: str, accion: str, resultado: str, detalle: str) -> dict:
    """Agrega una entrada al reporte. Los argumentos ya son texto/expresiones de Power Automate."""
    return {"type": "AppendToArrayVariable", "inputs": {"name": "Reporte", "value": {
        "pasada": "@variables('Pasada')",
        "lista": f"@{{{L}?['title']}}" if objeto != "FLUJO" else "",
        "objeto": objeto, "nombre": nombre, "estado": estado,
        "accion": accion, "resultado": resultado, "detalle": detalle,
        "fechaUtc": "@{utcNow()}",
    }}}


def cond(expr: str, yes: dict, no: dict | None = None) -> dict:
    a = {"type": "If", "expression": {"and": [{"equals": [f"@{expr}", True]}]}, "actions": seq(yes)}
    a["else"] = {"actions": seq(no or {})}
    return a


def seq(actions: dict) -> dict:
    """Encadena las acciones en orden (runAfter = la anterior, Succeeded) salvo runAfter explícito."""
    prev = None
    for name, act in actions.items():
        if "runAfter" not in act:
            act["runAfter"] = {prev: ["Succeeded"]} if prev else {}
        prev = name
    return actions


def after(act: dict, prev: str, statuses: list) -> dict:
    act["runAfter"] = {prev: statuses}
    return act


ALL_DONE = ["Succeeded", "Failed", "TimedOut", "Skipped"]
SF = ["Succeeded", "Failed", "TimedOut"]


def write_or_plan(prefix: str, objeto: str, nombre: str, estado: str, accion: str, http: dict, detalle_plan: str, on_ok: dict | None = None) -> dict:
    """Patrón común: si EscribirAhora -> HTTP + reporte (APLICADO/ERROR); si no -> reporte PENDIENTE."""
    http_name = f"{prefix}_HTTP"
    yes = {
        http_name: http,
        f"{prefix}_Reportar": after(report(objeto, nombre, estado, accion, f"@{{if({ok(http_name)},'APLICADO','ERROR')}}", err_detail(http_name)), http_name, SF),
    }
    if on_ok:
        yes.update(on_ok)
    no = {f"{prefix}_Reportar_Pendiente": report(objeto, nombre, estado, accion, "PENDIENTE", detalle_plan)}
    return cond("variables('EscribirAhora')", yes, no)


def build_definition(flow_config: dict) -> dict:
    field_loop = {
        "Campo_Por_Nombre": {"type": "Query", "inputs": {"from": "@body('GET_Campos')?['value']", "where": f"@equals(item()?['InternalName'], {F}?['internalName'])"}},
        "Campo_Equivalente": {"type": "Query", "inputs": {"from": "@body('GET_Campos')?['value']", "where": (
            f"@and(not(equals(item()?['InternalName'], {F}?['internalName'])), equals(item()?['Hidden'], false), "
            f"or(equals(toLower(item()?['InternalName']), toLower({F}?['internalName'])), equals(toLower(item()?['Title']), toLower({F}?['displayName']))))")}},
        "Estado_Campo": {"type": "Compose", "inputs": (
            f"@if(greater(length(body('Campo_Por_Nombre')),0),"
            f" if(not(or(contains({F}?['compatibleTypes'],'*'), contains({F}?['compatibleTypes'], {N}?['TypeAsString']))), 'REVISAR',"
            f"  if(or(and({F}?['indexed'], not(equals({N}?['Indexed'], true))), and({F}?['unique'], not(equals({N}?['EnforceUniqueValues'], true)))), 'AJUSTAR', 'OK')),"
            f" if(or(greater(length(body('Campo_Equivalente')),0), not({F}?['create'])), 'REVISAR', 'FALTANTE'))")},
        "Segun_Estado": {"type": "Switch", "expression": "@outputs('Estado_Campo')", "cases": {
            "Caso_FALTANTE": {"case": "FALTANTE", "actions": seq({
                "Crear_Campo": write_or_plan(
                    "Crear_Campo", "CAMPO", f"@{{{F}?['internalName']}}", "FALTANTE", "CREAR",
                    sp_http("POST", f"_api/web/{LIST_GUID}/fields/createfieldasxml", H_POST, f"@{{string({F}?['createBody'])}}"),
                    f"@{{concat('Se creará con SchemaXml: ', {F}?['createBody']?['parameters']?['SchemaXml'])}}"),
            })},
            "Caso_AJUSTAR": {"case": "AJUSTAR", "actions": seq({
                "Ajustar_Campo": write_or_plan(
                    "Ajustar_Campo", "INDICE_UNICIDAD", f"@{{{F}?['internalName']}}", "PENDIENTE_INDICE_O_UNICIDAD", "ACTUALIZAR",
                    sp_http("POST", f"_api/web/{LIST_GUID}/fields/getbyinternalnameortitle('@{{{F}?['internalName']}}')", H_MERGE, f"@{{string({F}?['adjustBody'])}}"),
                    f"@{{concat('Actual Indexed=', string({N}?['Indexed']), ', EnforceUniqueValues=', string({N}?['EnforceUniqueValues']), '. Objetivo indexed=', string({F}?['indexed']), ', unique=', string({F}?['unique']))}}"),
            })},
            "Caso_OK": {"case": "OK", "actions": seq({
                "Reportar_Campo_OK": report(
                    "CAMPO", f"@{{{F}?['internalName']}}",
                    f"@{{if(and(not(equals({F}?['required'], null)), not(equals({F}?['required'], {N}?['Required']))), 'REQUERIDO_DIFIERE', 'EXISTE')}}",
                    "NINGUNA",
                    f"@{{if(and(not(equals({F}?['required'], null)), not(equals({F}?['required'], {N}?['Required']))), 'ADVERTENCIA', 'OK')}}",
                    f"@{{concat('Tipo=', {N}?['TypeAsString'], '; Required=', string({N}?['Required']), '; Indexed=', string({N}?['Indexed']), '; Unique=', string({N}?['EnforceUniqueValues']))}}"),
            })},
        }, "default": {"actions": seq({
            "Reportar_Campo_Revisar": report(
                "CAMPO", f"@{{{F}?['internalName']}}", "INCOMPATIBLE_O_EQUIVALENTE", "REVISAR", "REVISAR",
                f"@{{take(concat('Tipos aceptados: ', join({F}?['compatibleTypes'], '/'), if({F}?['create'], '', ' (columna existente, no se crea)'), '. Por nombre: ', string(body('Campo_Por_Nombre')), '. Equivalentes por título: ', string(body('Campo_Equivalente'))), 1500)}}"),
        })}},
    }

    list_available = {
        "GET_Lista": sp_http("GET", f"_api/web/lists/getbytitle('@{{{L}?['title']}}')?$select=Id,Title,BaseTemplate,EnableVersioning,MajorVersionLimit,ItemCount,HasUniqueRoleAssignments", H_GET),
        "Reportar_Estado_Lista": report(
            "LISTA", f"@{{{L}?['title']}}",
            f"@{{if(equals(body('GET_Lista')?['BaseTemplate'], {L}?['baseTemplate']), 'EXISTE', 'PLANTILLA_DIFERENTE')}}",
            "NINGUNA",
            f"@{{if(equals(body('GET_Lista')?['BaseTemplate'], {L}?['baseTemplate']), 'OK', 'REVISAR')}}",
            "@{concat('BaseTemplate=', string(body('GET_Lista')?['BaseTemplate']), '; Elementos=', string(body('GET_Lista')?['ItemCount']), '; Versionado=', string(body('GET_Lista')?['EnableVersioning']), '; MaxVersiones=', string(body('GET_Lista')?['MajorVersionLimit']), '; PermisosUnicos=', string(body('GET_Lista')?['HasUniqueRoleAssignments']))}"),
        "Si_Falta_Versionado": cond(
            f"and(equals({L}?['versioning']?['enabled'], true), not(equals(body('GET_Lista')?['EnableVersioning'], true)))",
            {"Versionado": write_or_plan(
                "Versionado", "VERSIONADO", f"@{{{L}?['title']}}", "VERSIONADO_DESACTIVADO", "ACTUALIZAR",
                sp_http("POST", f"_api/web/{LIST_GUID}", H_MERGE, f"@{{string({L}?['versioningBody'])}}"),
                f"@{{concat('Se habilitará versionado con ', string({L}?['versioning']?['majorVersionLimit']), ' versiones principales')}}")}),
        "Si_Muestra_Registros": cond(
            f"not(empty(coalesce({L}?['auditItemsSelect'], '')))",
            {
                "GET_Muestra": sp_http("GET", f"_api/web/{LIST_GUID}/items?$select=@{{{L}?['auditItemsSelect']}}&$top=50", H_GET),
                "Reportar_Muestra": after(report(
                    "MUESTRA_REGISTROS", f"@{{{L}?['title']}}", "LECTURA", "NINGUNA", "INFO",
                    "@{take(concat('HTTP ', string(outputs('GET_Muestra')?['statusCode']), ' ', string(outputs('GET_Muestra')?['body'])), 3000)}"), "GET_Muestra", SF),
            }),
        "GET_Campos": sp_http("GET", f"_api/web/{LIST_GUID}/fields?$select=Id,Title,InternalName,TypeAsString,Required,Indexed,EnforceUniqueValues,Hidden,ReadOnlyField", H_GET),
        "Por_Cada_Campo": {"type": "Foreach", "foreach": f"@{L}?['fields']", "actions": seq(field_loop), "runtimeConfiguration": {"concurrency": {"repetitions": 1}}},
    }

    list_loop = {
        "Lista_Existente": {"type": "Query", "inputs": {"from": "@body('GET_Listas')?['value']", "where": f"@equals(toLower(item()?['Title']), toLower({L}?['title']))"}},
        "Fijar_ListaDisponible": {"type": "SetVariable", "inputs": {"name": "ListaDisponible", "value": "@greater(length(body('Lista_Existente')), 0)"}},
        "Si_Falta_Lista": cond("not(variables('ListaDisponible'))", {
            "Crear_Lista": write_or_plan(
                "Crear_Lista", "LISTA", f"@{{{L}?['title']}}", "FALTANTE", "CREAR",
                sp_http("POST", "_api/web/lists", H_POST, f"@{{string({L}?['createBody'])}}"),
                f"@{{concat('Se creará (BaseTemplate ', string({L}?['baseTemplate']), ') con columnas: ', join({L}?['fieldNames'], ', '))}}",
                on_ok={"Fijar_Lista_Creada": after({"type": "SetVariable", "inputs": {"name": "ListaDisponible", "value": f"@{ok('Crear_Lista_HTTP')}"}}, "Crear_Lista_Reportar", ["Succeeded"])}),
        }),
        "Si_Lista_Disponible": cond("variables('ListaDisponible')", list_available),
    }

    pass_loop = {
        "Incrementar_Pasada": {"type": "IncrementVariable", "inputs": {"name": "Pasada", "value": 1}},
        "Fijar_EscribirAhora": {"type": "SetVariable", "inputs": {"name": "EscribirAhora", "value": "@and(variables('PuedeEscribir'), equals(variables('Pasada'), 1))"}},
        "GET_Listas": sp_http("GET", "_api/web/lists?$select=Id,Title,BaseTemplate,EnableVersioning,MajorVersionLimit,ItemCount,Hidden&$filter=startswith(Title,'Bonos_')", H_GET),
        "Por_Cada_Lista": {"type": "Foreach", "foreach": "@outputs('Esquema')?['lists']", "actions": seq(list_loop), "runtimeConfiguration": {"concurrency": {"repetitions": 1}}},
    }

    def var(name, typ, value):
        return {"type": "InitializeVariable", "inputs": {"variables": [{"name": name, "type": typ, "value": value}]}}

    def count(name, where):
        return {"type": "Query", "inputs": {"from": "@variables('Reporte')", "where": where}}

    finally_actions = {
        "Filtrar_Errores": count("e", "@equals(item()?['resultado'], 'ERROR')"),
        "Filtrar_Pendientes_Tras_Aplicar": count("p", "@and(equals(item()?['resultado'], 'PENDIENTE'), equals(item()?['pasada'], 2))"),
        "Filtrar_Pendientes_Plan": count("p", "@and(equals(item()?['resultado'], 'PENDIENTE'), equals(item()?['pasada'], 1))"),
        "Filtrar_Aplicados": count("a", "@equals(item()?['resultado'], 'APLICADO')"),
        "Filtrar_Revisar": count("r", "@and(equals(item()?['resultado'], 'REVISAR'), equals(item()?['pasada'], variables('Pasada')))"),
        "Filtrar_Advertencias": count("w", "@and(equals(item()?['resultado'], 'ADVERTENCIA'), equals(item()?['pasada'], variables('Pasada')))"),
        "Resumen": {"type": "Compose", "inputs": {
            "modo": "@variables('Modo')",
            "escrituraAutorizada": "@variables('PuedeEscribir')",
            "sitio": "@variables('Sitio')",
            "versionEsquema": "@outputs('Esquema')?['schemaVersion']",
            "fechaUtc": "@{utcNow()}",
            "pasadas": "@variables('Pasada')",
            "errores": "@length(body('Filtrar_Errores'))",
            "aplicados": "@length(body('Filtrar_Aplicados'))",
            "pendientesPlan": "@length(body('Filtrar_Pendientes_Plan'))",
            "pendientesTrasAplicar": "@length(body('Filtrar_Pendientes_Tras_Aplicar'))",
            "revisionRequerida": "@length(body('Filtrar_Revisar'))",
            "advertencias": "@length(body('Filtrar_Advertencias'))",
            "estadoFinal": ("@if(or(greater(length(body('Filtrar_Errores')),0), greater(length(body('Filtrar_Pendientes_Tras_Aplicar')),0)), 'FALLIDO', "
                            "if(greater(length(body('Filtrar_Revisar')),0), 'REVISION_REQUERIDA', "
                            "if(greater(length(body('Filtrar_Aplicados')),0), 'APLICADO', "
                            "if(greater(length(body('Filtrar_Pendientes_Plan')),0), 'CAMBIOS_PENDIENTES', 'SIN_CAMBIOS'))))"),
        }},
        "Reporte_Final": {"type": "Compose", "inputs": {"resumen": "@outputs('Resumen')", "detalle": "@variables('Reporte')"}},
        "Si_Fallo": cond("equals(outputs('Resumen')?['estadoFinal'], 'FALLIDO')", {
            "Terminar_Fallido": {"type": "Terminate", "inputs": {"runStatus": "Failed", "runError": {"code": "APROVISIONAMIENTO_FALLIDO", "message": "@{concat('Errores: ', string(outputs('Resumen')?['errores']), '; pendientes tras aplicar: ', string(outputs('Resumen')?['pendientesTrasAplicar']), '. Ver Reporte_Final.')}"}}},
        }),
    }

    actions = {
        "Inicializar_Sitio": var("Sitio", "string", flow_config["site"]),
        "Inicializar_Modo": var("Modo", "string", "@{toUpper(trim(coalesce(triggerBody()?['text'], 'AUDITAR')))}"),
        "Inicializar_PuedeEscribir": var("PuedeEscribir", "boolean", "@and(equals(variables('Modo'), 'APLICAR'), equals(trim(coalesce(triggerBody()?['text_1'], '')), 'APLICAR BONOS'))"),
        "Inicializar_Pasada": var("Pasada", "integer", 0),
        "Inicializar_TotalPasadas": var("TotalPasadas", "integer", "@if(variables('PuedeEscribir'), 2, 1)"),
        "Inicializar_EscribirAhora": var("EscribirAhora", "boolean", False),
        "Inicializar_ListaDisponible": var("ListaDisponible", "boolean", False),
        "Inicializar_Reporte": var("Reporte", "array", []),
        "Esquema": {"type": "Compose", "inputs": flow_config},
        "Validar_Modo": cond(
            "or(not(contains(createArray('AUDITAR', 'APLICAR'), variables('Modo'))), and(equals(variables('Modo'), 'APLICAR'), not(variables('PuedeEscribir'))))",
            {"Terminar_Modo_Invalido": {"type": "Terminate", "inputs": {"runStatus": "Failed", "runError": {"code": "MODO_INVALIDO", "message": "Modo debe ser AUDITAR o APLICAR. APLICAR exige Confirmacion = APLICAR BONOS. No se realizó ninguna operación."}}}}),
        "TRY": {"type": "Scope", "actions": seq({
            "Pasadas": {"type": "Until", "expression": "@greaterOrEquals(variables('Pasada'), variables('TotalPasadas'))", "limit": {"count": 2, "timeout": "PT2H"}, "actions": seq(pass_loop)},
        })},
        "CATCH": {"type": "Scope", "runAfter": {"TRY": ["Failed", "TimedOut", "Skipped"]}, "actions": seq({
            "Errores_TRY": {"type": "Query", "inputs": {"from": "@result('TRY')", "where": "@not(equals(item()?['status'], 'Succeeded'))"}},
            "Reportar_Error_General": {"type": "AppendToArrayVariable", "inputs": {"name": "Reporte", "value": {
                "pasada": "@variables('Pasada')", "lista": "", "objeto": "FLUJO", "nombre": "TRY", "estado": "FALLA_NO_CONTROLADA",
                "accion": "NINGUNA", "resultado": "ERROR", "detalle": "@{take(string(body('Errores_TRY')), 3000)}", "fechaUtc": "@{utcNow()}"}}},
        })},
        "FINALLY": {"type": "Scope", "runAfter": {"CATCH": ALL_DONE}, "actions": seq(finally_actions)},
    }
    seq(actions)
    actions["CATCH"]["runAfter"] = {"TRY": ["Failed", "TimedOut", "Skipped"]}
    actions["FINALLY"]["runAfter"] = {"CATCH": ALL_DONE}

    trigger = {"manual": {"type": "Request", "kind": "Button", "inputs": {"schema": {
        "type": "object",
        "properties": {
            "text": {"title": "Modo", "type": "string", "x-ms-dynamically-added": True, "description": "AUDITAR (sólo lectura) o APLICAR", "x-ms-content-hint": "TEXT", "enum": ["AUDITAR", "APLICAR"]},
            "text_1": {"title": "Confirmacion", "type": "string", "x-ms-dynamically-added": True, "description": "Sólo para APLICAR: escribe APLICAR BONOS", "x-ms-content-hint": "TEXT"},
        },
        "required": ["text"],
    }}}}

    return {
        "$comment": "GENERADO por tools/build.py. Definición de REFERENCIA (lenguaje de definición de flujos de Logic Apps / Power Automate). No es un paquete importable.",
        "properties": {
            "displayName": "BONOS - 02 - Aprovisionamiento SharePoint",
            "connectionReferences": {"shared_sharepointonline": {"connectionName": "<conexión SharePoint existente>", "source": "Embedded", "id": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline", "tier": "NotSpecified"}},
            "definition": {
                "$schema": "https://schema.management.azure.com/providers/Microsoft.Logic/schemas/2016-06-01/workflowdefinition.json#",
                "contentVersion": "1.0.0.0",
                "parameters": {"$connections": {"defaultValue": {}, "type": "Object"}, "$authentication": {"defaultValue": {}, "type": "SecureObject"}},
                "triggers": trigger,
                "actions": actions,
                "outputs": {},
            },
        },
    }


# --------------------------------------------------------------------------- utilidades de recorrido
def walk_actions(actions: dict, path=()):
    """Itera (nombre, acción, ruta_de_contenedores) en profundidad."""
    for name, act in actions.items():
        yield name, act, path
        for child_key, children in child_containers(act):
            yield from walk_actions(children, path + ((name, child_key),))


def child_containers(act: dict):
    t = act.get("type")
    if t in ("Scope", "Foreach", "Until"):
        yield "actions", act.get("actions", {})
    elif t == "If":
        yield "actions", act.get("actions", {})
        yield "else", act.get("else", {}).get("actions", {})
    elif t == "Switch":
        for cname, c in act.get("cases", {}).items():
            yield cname, c.get("actions", {})
        yield "default", act.get("default", {}).get("actions", {})


# --------------------------------------------------------------------------- documentos generados
def build_actions_md(defn: dict) -> str:
    lines = [
        "# Acciones del flujo BONOS - 02 - Aprovisionamiento SharePoint",
        "",
        "> GENERADO por `tools/build.py` a partir de `flow/definition.json`. No editar a mano.",
        "> Crea cada acción con el **mismo nombre** (las expresiones dependen de los nombres).",
        "> \"Dentro de\" indica el contenedor; \"Después de\" es la configuración *Run after*.",
        "",
        "Tipos: `HTTP SP` = SharePoint › *Enviar una solicitud HTTP a SharePoint*; `Query` = *Filtrar matriz*;",
        "`If` = *Condición*; `Foreach` = *Aplicar a cada uno* (Configuración › Control de simultaneidad = 1);",
        "`Until` = *Hacer hasta*; `Switch` = *Cambiar*; `Compose` = *Redactar*; `AppendToArrayVariable` = *Anexar a variable de matriz*.",
        "",
    ]
    d = defn["properties"]["definition"]
    for i, (name, act, path) in enumerate(walk_actions(d["actions"]), 1):
        where = " › ".join(f"{p} [{k}]" for p, k in path) or "raíz"
        t = act["type"]
        label = "HTTP SP" if t == "OpenApiConnection" else t
        lines.append(f"## {i}. `{name}` — {label}")
        lines.append("")
        lines.append(f"- Dentro de: {where}")
        ra = act.get("runAfter") or {}
        lines.append("- Después de: " + (", ".join(f"`{k}` ({'/'.join(v)})" for k, v in ra.items()) or "inicio del contenedor"))
        if t == "OpenApiConnection":
            p = act["inputs"]["parameters"]
            lines.append(f"- Dirección del sitio: `{p['dataset']}`")
            lines.append(f"- Método: **{p['parameters/method']}**")
            lines.append(f"- URI: `{p['parameters/uri']}`")
            lines.append("- Encabezados:")
            lines.append("  ```json\n  " + json.dumps(p["parameters/headers"], ensure_ascii=False) + "\n  ```")
            if "parameters/body" in p:
                lines.append(f"- Cuerpo: `{p['parameters/body']}`")
            lines.append("- Configuración › Directiva de reintentos: Exponencial, 6 reintentos, intervalo PT10S, mínimo PT5S, máximo PT2M")
        elif t in ("If",):
            lines.append(f"- Condición (modo avanzado / expresión): `{act['expression']['and'][0]['equals'][0][1:]}` es igual a `true`")
        elif t == "Foreach":
            lines.append(f"- Seleccionar una salida: `{act['foreach']}`")
            lines.append("- Simultaneidad: activada, grado de paralelismo **1**")
        elif t == "Until":
            lines.append(f"- Hasta: `{act['expression']}`; límite {act['limit']['count']} iteraciones, tiempo {act['limit']['timeout']}")
        elif t == "Switch":
            lines.append(f"- Activar: `{act['expression']}`; casos: " + ", ".join(f"`{c['case']}`" for c in act["cases"].values()) + " y predeterminado")
        elif t == "Compose" and name == "Esquema":
            lines.append("- Entradas: pegar el contenido completo de `flow/flow-config.json`.")
        elif "inputs" in act:
            lines.append("- Entradas:")
            lines.append("  ```json\n" + "\n".join("  " + ln for ln in json.dumps(act["inputs"], ensure_ascii=False, indent=2).splitlines()) + "\n  ```")
        lines.append("")
    return "\n".join(lines)


def build_rest_catalog(cfg: dict) -> dict:
    ex_list = next(l for l in cfg["lists"] if l["title"] == "Bonos_Matriz")
    ex_field = ex_list["fields"][0]
    return {
        "$comment": "GENERADO por tools/build.py. Solicitudes REST que ejecuta el flujo mediante 'Enviar una solicitud HTTP a SharePoint' (conexión corporativa, sin X-RequestDigest: el conector autentica con OAuth). URIs relativas al sitio.",
        "site": cfg["site"],
        "requests": [
            {"id": "R01_LISTAR_LISTAS_BONOS", "mode": "AUDITAR/APLICAR", "method": "GET",
             "uri": "_api/web/lists?$select=Id,Title,BaseTemplate,EnableVersioning,MajorVersionLimit,ItemCount,Hidden&$filter=startswith(Title,'Bonos_')",
             "headers": H_GET, "body": None, "docs": [DOCS["odata"], DOCS["pa_http"]],
             "notes": "startswith está soportado en $filter de SharePoint REST. Sólo devuelve listas con prefijo Bonos_."},
            {"id": "R02_LEER_LISTA", "mode": "AUDITAR/APLICAR", "method": "GET",
             "uri": "_api/web/lists/getbytitle('{titulo}')?$select=Id,Title,BaseTemplate,EnableVersioning,MajorVersionLimit,ItemCount,HasUniqueRoleAssignments",
             "headers": H_GET, "body": None, "docs": [DOCS["lists"]]},
            {"id": "R03_LEER_CAMPOS", "mode": "AUDITAR/APLICAR", "method": "GET",
             "uri": "_api/web/lists(guid'{listId}')/fields?$select=Id,Title,InternalName,TypeAsString,Required,Indexed,EnforceUniqueValues,Hidden,ReadOnlyField",
             "headers": H_GET, "body": None, "docs": [DOCS["fields"]],
             "notes": "Incluye campos ocultos a propósito, para no crear un campo cuyo nombre interno ya existe oculto. La equivalencia por título sólo considera campos visibles."},
            {"id": "R04_MUESTRA_CONCEPTOS", "mode": "AUDITAR/APLICAR", "method": "GET",
             "uri": "_api/web/lists(guid'{listId}')/items?$select={auditItemsSelect}&$top=50",
             "headers": H_GET, "body": None, "docs": [DOCS["lists"]],
             "notes": "Sólo Bonos_Conceptos. Lectura para verificar si Title contiene el código HUMAN. El resultado queda en el historial del flujo; no copiarlo al repositorio."},
            {"id": "W01_CREAR_LISTA", "mode": "APLICAR", "method": "POST", "uri": "_api/web/lists",
             "headers": H_POST, "body": ex_list["createBody"], "docs": [DOCS["lists"]],
             "notes": "Sólo para listas inexistentes (comparación por título sin distinguir mayúsculas). BaseTemplate 100 = lista, 101 = biblioteca."},
            {"id": "W02_HABILITAR_VERSIONADO", "mode": "APLICAR", "method": "POST", "uri": "_api/web/lists(guid'{listId}')",
             "headers": H_MERGE, "body": ex_list["versioningBody"], "docs": [DOCS["lists"], DOCS["basic"]],
             "notes": "X-HTTP-Method MERGE + IF-MATCH '*' (documentado). Para control estricto de concurrencia sustituir '*' por el ETag leído en R02."},
            {"id": "W03_CREAR_CAMPO", "mode": "APLICAR", "method": "POST", "uri": "_api/web/lists(guid'{listId}')/fields/createfieldasxml",
             "headers": H_POST, "body": ex_field["createBody"], "docs": [DOCS["fields"], DOCS["field_xml"]],
             "notes": "Sin 'Options': DisplayName = Name, así el nombre interno resultante es el del esquema. La verificación (pasada 2) confirma el nombre interno."},
            {"id": "W04_INDICE_UNICIDAD", "mode": "APLICAR", "method": "POST", "uri": "_api/web/lists(guid'{listId}')/fields/getbyinternalnameortitle('{internalName}')",
             "headers": H_MERGE, "body": {"__metadata": {"type": "SP.Field"}, "Indexed": True, "EnforceUniqueValues": True}, "docs": [DOCS["fields"], DOCS["basic"]],
             "notes": "Sólo en columnas existentes de tipo compatible. EnforceUniqueValues exige índice; fallará si hay valores duplicados (se reporta, no se corrige)."},
            {"id": "REF_CREAR_CARPETA_PERIODO", "mode": "BACKEND (no lo ejecuta este flujo)", "method": "POST", "uri": "_api/web/folders",
             "headers": H_POST, "body": {"__metadata": {"type": "SP.Folder"}, "ServerRelativeUrl": "/sites/Desarrollo/{urlBiblioteca}/{Anio}/{TipoNomina}/{NumeroPeriodo}/Originales"},
             "docs": ["https://learn.microsoft.com/en-us/sharepoint/dev/sp-add-ins/working-with-folders-and-files-with-rest"],
             "notes": "Referencia para el backend al crear un periodo real; crear cada nivel en orden. Leer la URL real de la biblioteca con GET _api/web/lists/getbytitle('Bonos_Soportes')/RootFolder?$select=ServerRelativeUrl."},
        ],
        "notUsedOnPurpose": [
            "DELETE de listas, columnas o elementos.",
            "Cambios de tipo de columna.",
            "Cambios de permisos (BreakRoleInheritance / RoleAssignments).",
            "Enlaces de uso compartido.",
            "Escritura o actualización de elementos de lista.",
        ],
    }


# --------------------------------------------------------------------------- main
def dump(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2) + "\n"


def outputs(schema: dict) -> dict:
    errors = validate_schema(schema)
    if errors:
        raise SchemaError("Esquema inválido:\n  - " + "\n  - ".join(errors))
    cfg = build_flow_config(schema)
    defn = build_definition(cfg)
    return {
        ROOT / "field-definitions.json": dump(build_field_definitions(schema)),
        ROOT / "flow" / "flow-config.json": dump(cfg),
        ROOT / "flow" / "definition.json": dump(defn),
        ROOT / "flow" / "flow-actions.md": build_actions_md(defn) + "\n",
        ROOT / "rest-requests.json": dump(build_rest_catalog(cfg)),
    }


def main(argv) -> int:
    check = "--check" in argv
    try:
        outs = outputs(load_schema())
    except SchemaError as exc:
        print(exc, file=sys.stderr)
        return 1
    stale = []
    for path, content in outs.items():
        if check:
            if not path.exists() or path.read_text(encoding="utf-8") != content:
                stale.append(str(path.relative_to(ROOT)))
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
            print("escrito", path.relative_to(ROOT))
    if stale:
        print("Desactualizados (ejecuta tools/build.py):", ", ".join(stale), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
