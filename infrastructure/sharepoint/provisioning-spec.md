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
- **Límites**: unas 600 a 900 ejecuciones de acciones por corrida de APLICAR (2 pasadas y 122 columnas). Está dentro de los límites diarios de solicitudes de Power Platform de una licencia de Microsoft 365, pero conviene no ejecutarlo en bucle.

## 5. Decisiones de modelo (confirmadas por Jorge el 30 nov 2026)

1. **`LlaveOrigen`** en `Bonos_Movimientos`: obligatoria, indexada y única. Garantiza la idempotencia técnica de la ingestión (ver §6.1).
2. **`LlaveNegocio`** en `Bonos_Movimientos`: indexada y **no única**. Sirve para detectar la duplicidad de negocio entre archivos distintos (ver §6.2).
3. Las columnas **únicas son también obligatorias**, para evitar varios valores vacíos en una columna con unicidad.
4. **Conceptos**: `Title` es el identificador del concepto y contiene el código candidato HUMAN. **No se crea `CodigoHuman`.** Los 4 registros existentes no se modifican. Los códigos candidatos **no se consideran homologados** hasta su confirmación oficial; por eso no se copian a este repositorio.
5. **`HomologadoHuman`** (Sí/No, nueva en Conceptos) es el bloqueo de exportación. El flujo la crea vacía y no escribe registros. Mientras un concepto no tenga `Sí`, el backend no lo exporta. Un responsable la marca manualmente al confirmar la homologación. El concepto pendiente de homologación queda bloqueado por defecto.
6. Las opciones de las columnas de elección definidas en `schema.json` se aceptan como configuración inicial. En `Bonos_Exportaciones.Estatus` se agregaron `EN_PROCESO` y `ERROR` (ver §6.3).
7. **Identidad**: `Bonos_Usuarios.EntraObjectID` es obligatoria y única, y es la identidad inequívoca. `Correo` queda sólo indexada (informativa), porque el correo o UPN puede cambiar (ver §6.4).
8. `Title` de las listas nuevas sigue siendo obligatorio (nativo). El backend debe escribir en `Title` el ID de negocio (`MovimientoID`, `ReglaID`, `EntraObjectID`, etc.).
9. **Bitácora inmutable**: el flujo no cambia permisos. Recomendación, a aplicar manualmente después de revisar los permisos actuales que muestra la auditoría: romper herencia sólo en `Bonos_Bitacora`, dar a usuarios de negocio sólo Lectura y escribir únicamente con la cuenta del backend. Esto va junto con la autenticación real del backend.
10. **Carpetas de soportes**: las crea el backend al abrir un periodo real (ver `REF_CREAR_CARPETA_PERIODO` en `rest-requests.json`). Este flujo no crea carpetas.
11. SharePoint no tiene transacciones entre listas. Consistencia, concurrencia (ETag) e idempotencia de negocio quedan a cargo del backend.

## 6. Reglas obligatorias para el backend

SharePoint sólo aporta la unicidad de una columna. Lo siguiente lo debe implementar el backend; queda aquí porque depende de este esquema.

### 6.1 Ingestión idempotente (`LlaveOrigen`)
- Valor determinista: `SHA-256( PeriodoID | SHA-256(contenido del archivo) | número de fila )`, en hexadecimal y minúsculas.
- Al recargar el mismo archivo en el mismo periodo se generan las mismas llaves. La unicidad hace que SharePoint rechace el alta; el backend lo trata como "ya registrado", no como error.
- Captura manual: `SHA-256( PeriodoID | EntraObjectID del capturista | id de solicitud generado por el cliente )`. Así, un reintento de la misma solicitud no duplica.

### 6.2 Duplicidad de negocio (`LlaveNegocio`)
- Dos archivos distintos pueden traer la misma solicitud. Su `LlaveOrigen` difiere, pero su `LlaveNegocio` coincide.
- Valor: `PeriodoID | NumeroEmpleado | ConceptoID | ClienteID | InstalacionID`, normalizados (sin espacios sobrantes y en mayúsculas).
- Antes de registrar un movimiento, el backend consulta los movimientos del periodo con la misma `LlaveNegocio` y estatus distinto de `CANCELADO` o `RECHAZADO`. Si encuentra coincidencia, registra el movimiento y crea una entrada en `Bonos_Validaciones` con `CodigoRegla = DUPLICIDAD_NEGOCIO` y `EsBloqueante = Sí`. El movimiento no se descarta en silencio: queda para que Nóminas decida.

### 6.3 Exportación HUMAN idempotente (`Bonos_Exportaciones`)
- `LlaveIdempotencia = PeriodoID | LoteHuman | VersionPeriodo` (determinista). La unicidad impide que dos solicitudes distintas generen el mismo periodo, lote y versión.
- Secuencia:
  1. **Reservar**: crear el registro con `Estatus = EN_PROCESO` y la llave. Si SharePoint rechaza el alta por valor duplicado, otra solicitud ya la reservó: responder `409 conflict` sin generar nada.
  2. **Generar** el TXT y subirlo a `Exportaciones_HUMAN`.
  3. **Cerrar**: actualizar el mismo registro con `IF-MATCH` = ETag leído (no `*`) a `GENERADO`, con `HashSHA256`, `TotalMovimientos`, `ImporteTotal` y `ArchivoURL`.
  4. Si falla: actualizar a `ERROR` con el mismo control de ETag. Un reintento reutiliza ese registro (`ERROR` → `EN_PROCESO`) en vez de crear otro.
- Un registro que lleve en `EN_PROCESO` más tiempo que el límite definido se considera abandonado. Sólo un Admin puede pasarlo a `ERROR` (y queda en la bitácora).
- Sólo se exportan movimientos cuyo concepto tenga `HomologadoHuman = Sí`. Si alguno no lo tiene, la exportación se bloquea con una validación bloqueante.
- Concurrencia: además de la llave única, toda actualización usa ETag. Un `412 Precondition Failed` se trata como conflicto y se vuelve a leer el registro.

### 6.4 Identidad
- El backend identifica al usuario por el `oid` (Object ID) del token de Entra ID, comparado con `Bonos_Usuarios.EntraObjectID`. Nunca se autoriza por nombre ni por correo.
- El alta de un usuario resuelve el `oid` en el backend. Sin `oid` no hay alta, porque la columna es obligatoria.
- Las columnas Persona (`CapturadoPor`, `AutorizadoPor`, etc.) son informativas para SharePoint. La autorización y la bitácora usan el `EntraObjectID`.
