"""Pruebas locales del aprovisionamiento SharePoint (sin red, sin SharePoint).

Ejecutar:  python3 -m unittest discover -s infrastructure/sharepoint/tools -v
"""
import copy
import json
import re
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build  # noqa: E402
import simulate  # noqa: E402

ROOT = build.ROOT
FIXTURE = ROOT / "fixtures" / "estado-inicial.ejemplo.json"


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


class TestEsquema(unittest.TestCase):
    def setUp(self):
        self.schema = build.load_schema()

    def test_esquema_valido(self):
        self.assertEqual(build.validate_schema(self.schema), [])

    def test_nueve_listas_mas_biblioteca(self):
        titles = [l["title"] for l in self.schema["lists"]]
        self.assertEqual(len(titles), 10)
        self.assertEqual(sum(1 for l in self.schema["lists"] if l["template"] == "DocumentLibrary"), 1)
        for t in ["Bonos_Matriz", "Bonos_Validaciones", "Bonos_Exportaciones", "Bonos_Soportes"]:
            self.assertIn(t, titles)

    def test_validacion_detecta_errores(self):
        bad = copy.deepcopy(self.schema)
        bad["lists"][0]["title"] = "OtroProyecto"
        bad["lists"][1]["fields"].append({"name": "Periodo ID", "type": "Text"})
        bad["lists"][1]["fields"].append({"name": "X", "type": "Note", "indexed": True})
        bad["lists"][1]["fields"].append({"name": "Y", "type": "Text", "unique": True})
        errs = "\n".join(build.validate_schema(bad))
        for frag in ["prefijo", "nombre interno inválido", "no se puede indexar", "unique requiere indexed"]:
            self.assertIn(frag, errs)

    def test_conceptos_existentes_no_se_crean(self):
        fd = build.build_field_definitions(self.schema)
        con = next(l for l in fd["lists"] if l["title"] == "Bonos_Conceptos")
        creatable = [f["internalName"] for f in con["fields"] if f["create"]]
        self.assertEqual(creatable, ["HomologadoHuman"], "Title es el identificador; no se crea CodigoHuman")
        h = next(f for f in con["fields"] if f["internalName"] == "HomologadoHuman")
        self.assertIn("<Default>0</Default>", h["schemaXml"], "Por defecto no homologado (bloqueado para exportación)")

    def test_ajustes_autorizados(self):
        fd = {l["title"]: {f["internalName"]: f for f in l["fields"]} for l in build.build_field_definitions(self.schema)["lists"]}
        mov = fd["Bonos_Movimientos"]
        self.assertTrue(mov["LlaveOrigen"]["unique"] and mov["LlaveOrigen"]["required"] and mov["LlaveOrigen"]["indexed"])
        self.assertTrue(mov["LlaveNegocio"]["indexed"])
        self.assertFalse(mov["LlaveNegocio"]["unique"], "La duplicidad de negocio se valida en backend, no se bloquea")
        usr = fd["Bonos_Usuarios"]
        self.assertTrue(usr["EntraObjectID"]["unique"] and usr["EntraObjectID"]["required"])
        self.assertFalse(usr["Correo"]["unique"])
        exp = next(f for f in next(l for l in self.schema["lists"] if l["title"] == "Bonos_Exportaciones")["fields"] if f["name"] == "Estatus")
        for estado in ("EN_PROCESO", "ERROR", "GENERADO"):
            self.assertIn(estado, exp["choices"])
        self.assertEqual(exp["default"], "EN_PROCESO")
        self.assertTrue(fd["Bonos_Exportaciones"]["LlaveIdempotencia"]["unique"])


class TestXml(unittest.TestCase):
    def test_xml_bien_formado_y_consistente(self):
        fd = build.build_field_definitions(build.load_schema())
        for lst in fd["lists"]:
            for f in lst["fields"]:
                if not f["create"]:
                    self.assertIsNone(f["schemaXml"])
                    continue
                el = ET.fromstring(f["schemaXml"])
                self.assertEqual(el.tag, "Field")
                self.assertEqual(el.get("Name"), f["internalName"])
                self.assertEqual(el.get("DisplayName"), f["internalName"], "DisplayName debe igualar el nombre interno")
                self.assertIn(el.get("Type"), f["compatibleTypes"])
                self.assertEqual(el.get("Indexed") == "TRUE", f["indexed"])
                self.assertEqual(el.get("EnforceUniqueValues") == "TRUE", f["unique"])

    def test_choice_y_default(self):
        x = build.field_xml({"name": "Estatus", "type": "Choice", "choices": ["A & B", "C"], "default": "C"}, {})
        el = ET.fromstring(x)
        self.assertEqual([c.text for c in el.find("CHOICES")], ["A & B", "C"])
        self.assertEqual(el.find("Default").text, "C")
        self.assertEqual(ET.fromstring(build.field_xml({"name": "Activo", "type": "Boolean", "default": True}, {})).find("Default").text, "1")


class TestDefinicionFlujo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = build.build_flow_config(build.load_schema())
        cls.defn = build.build_definition(cls.cfg)
        cls.actions = cls.defn["properties"]["definition"]["actions"]
        cls.all = list(build.walk_actions(cls.actions))
        cls.names = {n for n, _, _ in cls.all}

    def test_nombres_unicos(self):
        names = [n for n, _, _ in self.all]
        self.assertEqual(len(names), len(set(names)))

    def test_referencias_existen(self):
        text = json.dumps(self.actions, ensure_ascii=False)
        refs = set(re.findall(r"(?:body|outputs|items|result)\('([^']+)'\)", text))
        missing = refs - self.names
        self.assertFalse(missing, f"Referencias a acciones inexistentes: {missing}")

    def test_variables_inicializadas(self):
        text = json.dumps(self.actions, ensure_ascii=False)
        used = set(re.findall(r"variables\('([^']+)'\)", text))
        used |= {a["inputs"]["name"] for _, a, _ in self.all if a["type"] in ("SetVariable", "IncrementVariable", "AppendToArrayVariable")}
        init = {v["name"] for _, a, _ in self.all if a["type"] == "InitializeVariable" for v in a["inputs"]["variables"]}
        self.assertEqual(used - init, set())
        for n, a, path in self.all:
            if a["type"] == "InitializeVariable":
                self.assertEqual(path, (), f"{n}: InitializeVariable sólo en la raíz")

    def test_run_after_hermanos(self):
        def check(container):
            for name, act in container.items():
                for prev in (act.get("runAfter") or {}):
                    self.assertIn(prev, container, f"{name} corre después de {prev}, que no está en el mismo contenedor")
                for _, child in build.child_containers(act):
                    check(child)
        check(self.actions)

    def test_profundidad_maxima(self):
        depth = max(len(p) for _, _, p in self.all)
        self.assertLessEqual(depth, 8, "Power Automate admite hasta 8 niveles de anidamiento")

    def test_escrituras_solo_en_modo_aplicar(self):
        """AUDITAR es de sólo lectura por construcción: todo POST está bajo una condición EscribirAhora=true."""
        index = {n: a for n, a, _ in self.all}
        for name, act, path in self.all:
            if act["type"] != "OpenApiConnection":
                continue
            method = act["inputs"]["parameters"]["parameters/method"]
            self.assertIn(method, ("GET", "POST"))
            uri = act["inputs"]["parameters"]["parameters/uri"]
            self.assertTrue(uri.startswith("_api/web/"), uri)
            headers = act["inputs"]["parameters"]["parameters/headers"]
            self.assertNotEqual(headers.get("X-HTTP-Method"), "DELETE")
            if method == "POST":
                guarded = any(index[p]["type"] == "If" and k == "actions" and "variables('EscribirAhora')" in json.dumps(index[p]["expression"]) for p, k in path)
                self.assertTrue(guarded, f"{name}: escritura sin condición EscribirAhora")

    def test_bucles_secuenciales_y_reintentos(self):
        for name, act, _ in self.all:
            if act["type"] == "Foreach":
                self.assertEqual(act["runtimeConfiguration"]["concurrency"]["repetitions"], 1, name)
            if act["type"] == "OpenApiConnection":
                self.assertEqual(act["inputs"]["retryPolicy"]["type"], "exponential", name)

    def test_try_catch_finally(self):
        self.assertEqual(self.actions["CATCH"]["runAfter"], {"TRY": ["Failed", "TimedOut", "Skipped"]})
        self.assertEqual(set(self.actions["FINALLY"]["runAfter"]["CATCH"]), {"Succeeded", "Failed", "TimedOut", "Skipped"})

    def test_solo_listas_con_prefijo(self):
        for l in self.cfg["lists"]:
            self.assertTrue(l["title"].startswith("Bonos_"))
            self.assertEqual(l["createBody"]["Title"], l["title"])


class TestSimulacion(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = load(ROOT / "flow" / "flow-config.json")
        cls.state = load(FIXTURE)

    def test_auditar_no_escribe(self):
        before = copy.deepcopy(self.state)
        report, summary, after = simulate.run(self.cfg, self.state, aplicar=False)
        self.assertEqual(after, before)
        self.assertEqual(summary["estadoFinal"], "CAMBIOS_PENDIENTES")
        faltantes = {r["nombre"] for r in report if r["objeto"] == "LISTA" and r["estado"] == "FALTANTE"}
        self.assertEqual(faltantes, {"Bonos_Matriz", "Bonos_Validaciones", "Bonos_Exportaciones"})

    def test_aplicar_verifica_y_es_idempotente(self):
        _, s1, st1 = simulate.run(self.cfg, self.state, aplicar=True)
        self.assertEqual(s1["estadoFinal"], "APLICADO")
        self.assertEqual(s1["pendientesTrasAplicar"], 0)
        _, s2, st2 = simulate.run(self.cfg, st1, aplicar=True)
        self.assertEqual(s2["aplicados"], 0, "Una segunda ejecución no debe generar cambios")
        self.assertEqual(s2["estadoFinal"], "SIN_CAMBIOS")
        self.assertEqual(st2, st1)

    def test_no_duplica_columnas_ni_toca_otros_proyectos(self):
        _, _, st = simulate.run(self.cfg, self.state, aplicar=True)
        for l in st["lists"]:
            names = [f["InternalName"] for f in l["fields"]]
            self.assertEqual(len(names), len(set(names)), l["Title"])
        otro_antes = next(l for l in self.state["lists"] if l["Title"] == "OtroProyecto_Lista")
        otro_despues = next(l for l in st["lists"] if l["Title"] == "OtroProyecto_Lista")
        self.assertEqual(otro_antes, otro_despues)
        con = next(l for l in st["lists"] if l["Title"] == "Bonos_Conceptos")
        self.assertEqual(con["ItemCount"], 4)
        self.assertEqual(len([l for l in st["lists"] if l["Title"].startswith("Bonos_")]), 10)

    def test_incompatibilidad_se_reporta_y_no_se_cambia(self):
        st = copy.deepcopy(self.state)
        mov = next(l for l in st["lists"] if l["Title"] == "Bonos_Movimientos")
        mov["fields"].append({"Title": "ImporteSolicitado", "InternalName": "ImporteSolicitado", "TypeAsString": "Text",
                              "Required": False, "Indexed": False, "EnforceUniqueValues": False, "Hidden": False})
        mov["fields"].append({"Title": "PeriodoID", "InternalName": "Periodo_x0020_ID", "TypeAsString": "Text",
                              "Required": False, "Indexed": False, "EnforceUniqueValues": False, "Hidden": False})
        report, summary, after = simulate.run(self.cfg, st, aplicar=True)
        revisar = {r["nombre"] for r in report if r["resultado"] == "REVISAR" and r["pasada"] == 2}
        self.assertEqual(revisar, {"ImporteSolicitado", "PeriodoID"})
        self.assertEqual(summary["estadoFinal"], "REVISION_REQUERIDA")
        mov_after = next(l for l in after["lists"] if l["Title"] == "Bonos_Movimientos")
        tipo = next(f["TypeAsString"] for f in mov_after["fields"] if f["InternalName"] == "ImporteSolicitado")
        self.assertEqual(tipo, "Text")
        self.assertNotIn("PeriodoID", [f["InternalName"] for f in mov_after["fields"]], "No se crea duplicado del equivalente")

    def test_campo_oculto_con_mismo_titulo_no_bloquea(self):
        # Los sitios en español tienen campos ocultos con título "Nombre" (LinkFilename/FileLeafRef).
        report, _, _ = simulate.run(self.cfg, self.state, aplicar=False)
        r = next(r for r in report if r["lista"] == "Bonos_Usuarios" and r["nombre"] == "Nombre")
        self.assertEqual(r["estado"], "FALTANTE")


class TestArtefactosAlDia(unittest.TestCase):
    def test_generados_coinciden_con_schema(self):
        for path, content in build.outputs(build.load_schema()).items():
            self.assertTrue(path.exists(), path)
            self.assertEqual(path.read_text(encoding="utf-8"), content, f"{path.name} desactualizado: ejecuta tools/build.py")

    def test_sin_secretos_ni_datos_reales(self):
        pat = re.compile(r"(client_secret|password|bearer\s+[a-z0-9]|access_token|@interconsecurity\.com|\b\d{10,}\b)", re.I)
        for p in ROOT.rglob("*"):
            if p.is_file() and p.suffix in (".json", ".md", ".py") and p.name != "test_provisioning.py":
                self.assertIsNone(pat.search(p.read_text(encoding="utf-8")), p)


class TestInyeccionPaquete(unittest.TestCase):
    """Valida el script con un paquete SINTÉTICO. La aceptación real sólo se comprueba importando en Power Automate."""

    def test_inyecta_y_conserva_estructura(self):
        import tempfile
        import zipfile
        import inject_package
        with tempfile.TemporaryDirectory() as d:
            src, dst = Path(d) / "export.zip", Path(d) / "out.zip"
            flow_def = {"name": "x", "properties": {"displayName": "prueba", "connectionReferences": {
                "shared_sharepointonline_1": {"connectionName": "abc", "api": {"name": "shared_sharepointonline"}}},
                "definition": {"$schema": "s", "contentVersion": "1.0.0.0", "parameters": {"$connections": {}, "$authentication": {}},
                               "triggers": {"manual": {}}, "actions": {"Send": {}}}}}
            with zipfile.ZipFile(src, "w") as z:
                z.writestr("manifest.json", "{}")
                z.writestr("Microsoft.Flow/flows/manifest.json", "{}")
                z.writestr("Microsoft.Flow/flows/1111/definition.json", json.dumps(flow_def))
                z.writestr("Microsoft.Flow/flows/1111/apisMap.json", "{}")
            info = inject_package.inject(src, dst)
            self.assertEqual(info["connectionKey"], "shared_sharepointonline_1")
            with zipfile.ZipFile(dst) as z:
                self.assertEqual(sorted(z.namelist()), ["Microsoft.Flow/flows/1111/apisMap.json", "Microsoft.Flow/flows/1111/definition.json",
                                                        "Microsoft.Flow/flows/manifest.json", "manifest.json"])
                out = json.loads(z.read("Microsoft.Flow/flows/1111/definition.json"))
            self.assertEqual(out["properties"]["connectionReferences"], flow_def["properties"]["connectionReferences"])
            self.assertIn("TRY", out["properties"]["definition"]["actions"])
            txt = json.dumps(out)
            self.assertNotIn('"connectionName": "shared_sharepointonline"', txt)
            self.assertIn('"connectionName": "shared_sharepointonline_1"', txt)


if __name__ == "__main__":
    unittest.main()
