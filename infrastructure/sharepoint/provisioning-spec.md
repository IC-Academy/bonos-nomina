# Especificación del aprovisionamiento SharePoint (Bonos de Nómina)

Sitio: `https://interconsecurity.sharepoint.com/sites/Desarrollo` · Alcance: sólo listas con prefijo `Bonos_`.

## 1. Decisiones

| Tema | Decisión | Motivo |
|---|---|---|
| Mecanismo | Un flujo de Power Automate, **BONOS - 02 - Aprovisionamiento SharePoint**, con modos `AUDITAR` y `APLICAR` | KISS. El modo AUDITAR cubre lo pedido para "BONOS - 01 - Auditoría". Un flujo hijo exige flujos en solución (Dataverse) y no aporta nada aquí. |
| Conexión | Conexión corporativa existente de SharePoint, acción *Enviar una solicitud HTTP a SharePoint* | Sin registro en Entra ID, sin secretos, sin PnP. El conector autentica por OAuth: no hace falta `X-RequestDigest`. |
| Configuración | `schema.json` (fuente de verdad) → `tools/build.py` genera `flow/flow-config.json`, que se pega en la acción `Esquema` | El flujo recorre la configuración. No hay una acción por columna. |
| Creación de columnas | `createfieldasxml` con `DisplayName = Name = nombre interno`, **sin** `Options` | El ejemplo documentado no incluye `Options`. Sin la pista de nombre interno, SharePoint deriva el nombre interno del DisplayName; al ser idénticos, el resultado es el nombre del esquema. La pasada de verificación lo confirma. El nombre visible se puede cambiar después sin afectar el nombre interno. |
| Actualizaciones | `POST` + `X-HTTP-Method: MERGE` + `IF-MATCH: *` | Patrón documentado. Sólo se usa para versionado, índice y unicidad. Para un control estricto de concurrencia se puede sustituir `*` por el ETag. |
| Verificación | En APLICAR el flujo hace **2 pasadas** (`Hacer hasta`): la 1 escribe y la 2 vuelve a auditar sin escribir | Reutiliza la misma lógica. Si en la pasada 2 queda algo `PENDIENTE`, la ejecución termina **Fallida**. |
| Concurrencia | Bucles con paralelismo 1 y reintentos exponenciales (6, de 10 s a 2 min) en cada HTTP | Evita conflictos y throttling. La directiva de reintentos cubre 429 y 5xx. |
| Seguridad | Ningún DELETE, ningún cambio de tipo, ningún cambio de permisos, ninguna escritura de elementos | Lo verifican las pruebas `test_escrituras_solo_en_modo_aplicar` y `rest-requests.json › notUsedOnPurpose`. |

Fuentes oficiales verificadas:
- [Working with lists and list items with REST](https://learn.microsoft.com/en-us/sharepoint/dev/sp-add-ins/working-with-lists-and-list-items-with-rest) (crear lista, MERGE de lista)
- [Fields REST API reference](https://learn.microsoft.com/en-us/previous-versions/office/developer/sharepoint-rest-reference/dn600182(v=office.15)) (createfieldasxml, MERGE de campo, propiedades Indexed/EnforceUniqueValues/Required/TypeAsString/InternalName/Hidden)
- [Complete basic operations using SharePoint REST endpoints](https://learn.microsoft.com/en-us/sharepoint/dev/sp-add-ins/complete-basic-operations-using-sharepoint-rest-endpoints) (X-HTTP-Method, IF-MATCH, ETag)
- [Use OData query operations in SharePoint REST requests](https://learn.microsoft.com/en-us/sharepoint/dev/sp-add-ins/use-odata-query-operations-in-sharepoint-rest-requests) (`startswith` en `$filter`)
- [Working with the SharePoint Send HTTP Request flow action](https://learn.microsoft.com/sharepoint/dev/business-apps/power-automate/guidance/working-with-send-sp-http-request) (`odata=nometadata`, `body(...)['value']`)
- [Field element (Field)](https://learn.microsoft.com/en-us/sharepoint/dev/schema/field-element-field) (atributos CAML)

## 2. Lógica por lista (cada pasada)

```
GET_Listas (prefijo Bonos_)
Por cada lista del esquema (secuencial):
  ¿existe? (título, sin distinguir mayúsculas)
    no → APLICAR pasada 1: POST crear lista · si no: PENDIENTE (lista y sus columnas)
  si existe o se acaba de crear:
    GET_Lista → reporta plantilla, nº de elementos, versionado y permisos únicos (sólo lectura)
    versionado esperado y apagado → MERGE EnableVersioning/MajorVersionLimit (o PENDIENTE)
    sólo Bonos_Conceptos: GET muestra de 50 registros (¿Title = código HUMAN?) → INFO
    GET_Campos (incluye ocultos)
    Por cada columna del esquema (secuencial) → Estado_Campo:
      existe por nombre interno, tipo compatible, índice/unicidad OK → OK (o ADVERTENCIA si Required difiere)
      existe por nombre interno, tipo compatible, falta índice/unicidad → AJUSTAR (MERGE)
      existe por nombre interno con tipo incompatible                → REVISAR (no se toca)
      no existe, pero hay una visible con el mismo título o nombre en otras mayúsculas → REVISAR (no se duplica)
      no existe y es columna preexistente (sólo auditoría)          → REVISAR
      no existe                                                      → FALTANTE (createfieldasxml)
```

## 3. Reporte

Cada entrada de `Reporte`: `pasada, lista, objeto (LISTA|VERSIONADO|CAMPO|INDICE_UNICIDAD|MUESTRA_REGISTROS|FLUJO), nombre, estado, accion, resultado (OK|PENDIENTE|APLICADO|ERROR|REVISAR|ADVERTENCIA|INFO), detalle, fechaUtc`.

`Resumen.estadoFinal`:

| Valor | Significado | Estado de la ejecución |
|---|---|---|
| `SIN_CAMBIOS` | Todo coincide con el esquema | Correcta |
| `CAMBIOS_PENDIENTES` | AUDITAR encontró cambios por aplicar | Correcta |
| `APLICADO` | APLICAR escribió y la verificación quedó limpia | Correcta |
| `REVISION_REQUERIDA` | Hay incompatibilidades o equivalentes que requieren decisión humana | Correcta |
| `FALLIDO` | Algún `ERROR`, o quedó algo `PENDIENTE` después de aplicar | **Fallida** (Terminate) |

## 4. Manejo de errores

- **TRY**: contiene las pasadas. Cada HTTP de escritura va seguido de una acción de reporte con *Run after* = Correcto/Error/Tiempo agotado, que registra `APLICADO` o `ERROR` con el código y el cuerpo de la respuesta. Un fallo de escritura no detiene las demás columnas.
- **CATCH**: se ejecuta si TRY falla (por ejemplo, un GET que no responde tras los reintentos). Registra `result('TRY')` como `ERROR`.
- **FINALLY**: se ejecuta siempre. Cuenta los resultados, arma `Resumen` y `Reporte_Final`, y termina en **Fallido** si `estadoFinal = FALLIDO`. Nunca se reporta éxito con operaciones fallidas.
- **429/5xx**: directiva de reintentos exponencial en cada HTTP, más ejecución secuencial.
- **Reanudación**: el flujo es idempotente. Si una ejecución se interrumpe, se vuelve a ejecutar APLICAR y sólo se hace lo que falta, porque todo se decide comparando contra el estado real.
- **Límites**: unas 600 a 900 ejecuciones de acciones por corrida de APLICAR (2 pasadas y 121 columnas). Está dentro de los límites diarios de solicitudes de Power Platform de una licencia de Microsoft 365, pero conviene no ejecutarlo en bucle.

## 5. Decisiones de modelo que conviene confirmar

1. **`LlaveOrigen`** (nueva, única y obligatoria en `Bonos_Movimientos`) da idempotencia a la ingestión: hash de archivo + fila, o un GUID en la captura manual. Lo genera el backend.
2. Las columnas **únicas son también obligatorias**, para evitar varios valores vacíos en una columna con unicidad.
3. **`CodigoHuman`** en Conceptos: indexada, sin unicidad ni obligatoriedad hasta confirmar los códigos oficiales. La auditoría trae la muestra de los 4 registros para decidir si `Title` ya es el código. No se escriben valores.
4. Las opciones de `Estatus`/`Origen`/`TipoAutorizacion`/`Resultado`/`Periodicidad`/`TipoDocumento` marcadas como "Propuesta" en `schema.json` están alineadas con el frontend, pero son ajustables **antes** de APLICAR. Después, cambiar opciones de una columna existente queda fuera de este flujo, que no modifica columnas existentes salvo índice y unicidad.
5. `Title` de las listas nuevas sigue siendo obligatorio (nativo). El backend debe escribir en `Title` el ID de negocio (`MovimientoID`, `ReglaID`, etc.).
6. **Bitácora inmutable**: el flujo no cambia permisos. Recomendación, a aplicar manualmente después de revisar los permisos actuales que muestra la auditoría: romper herencia sólo en `Bonos_Bitacora`, dar a usuarios de negocio sólo Lectura y escribir únicamente con la cuenta del backend. Esto va junto con la autenticación real del backend.
7. **Carpetas de soportes**: las crea el backend al abrir un periodo real (ver `REF_CREAR_CARPETA_PERIODO` en `rest-requests.json`). Este flujo no crea carpetas.
8. SharePoint no tiene transacciones entre listas. Consistencia, concurrencia (ETag) e idempotencia de negocio quedan a cargo del backend.
