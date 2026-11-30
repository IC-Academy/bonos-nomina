# infrastructure/sharepoint

Aprovisionamiento idempotente de las listas `Bonos_*` del sitio Desarrollo con Power Automate (modos AUDITAR/APLICAR).

| Archivo | Qué es |
|---|---|
| `schema.json` | Esquema objetivo: **única fuente de verdad** (10 estructuras, 121 columnas). |
| `field-definitions.json` | XML CAML generado de cada columna (createfieldasxml). |
| `rest-requests.json` | Solicitudes REST completas: método, URI, encabezados, cuerpo y documentación oficial. |
| `flow/flow-config.json` | Configuración que se pega en la acción `Esquema` del flujo. |
| `flow/definition.json` | Definición de referencia del flujo (Logic Apps). |
| `flow/flow-actions.md` | Diseño ejecutable: cada acción con nombre, contenedor, Run after, entradas y expresiones. |
| `provisioning-spec.md` | Decisiones, lógica, reporte y manejo de errores. |
| `installation-guide.md` | Instalación (paquete exportado o manual), ejecución AUDITAR/APLICAR y pruebas. |
| `audit-checklist.md` | Revisión de la auditoría y criterios de aceptación. |
| `tools/` | `build.py` (genera), `simulate.py` (simula el plan), `inject_package.py` (paquete), pruebas. |
| `fixtures/` | Estado ficticio del sitio para pruebas. Sin datos reales. |

```bash
python3 infrastructure/sharepoint/tools/build.py          # regenerar tras editar schema.json
python3 -m unittest discover -s infrastructure/sharepoint/tools -v
```
