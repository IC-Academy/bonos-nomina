# Acciones del flujo BONOS - 02 - Aprovisionamiento SharePoint

> GENERADO por `tools/build.py` a partir de `flow/definition.json`. No editar a mano.
> Crea cada acción con el **mismo nombre** (las expresiones dependen de los nombres).
> "Dentro de" indica el contenedor; "Después de" es la configuración *Run after*.

Tipos: `HTTP SP` = SharePoint › *Enviar una solicitud HTTP a SharePoint*; `Query` = *Filtrar matriz*;
`If` = *Condición*; `Foreach` = *Aplicar a cada uno* (Configuración › Control de simultaneidad = 1);
`Until` = *Hacer hasta*; `Switch` = *Cambiar*; `Compose` = *Redactar*; `AppendToArrayVariable` = *Anexar a variable de matriz*.

## 1. `Inicializar_Sitio` — InitializeVariable

- Dentro de: raíz
- Después de: inicio del contenedor
- Entradas:
  ```json
  {
    "variables": [
      {
        "name": "Sitio",
        "type": "string",
        "value": "https://interconsecurity.sharepoint.com/sites/Desarrollo"
      }
    ]
  }
  ```

## 2. `Inicializar_Modo` — InitializeVariable

- Dentro de: raíz
- Después de: `Inicializar_Sitio` (Succeeded)
- Entradas:
  ```json
  {
    "variables": [
      {
        "name": "Modo",
        "type": "string",
        "value": "@{toUpper(trim(coalesce(triggerBody()?['text'], 'AUDITAR')))}"
      }
    ]
  }
  ```

## 3. `Inicializar_PuedeEscribir` — InitializeVariable

- Dentro de: raíz
- Después de: `Inicializar_Modo` (Succeeded)
- Entradas:
  ```json
  {
    "variables": [
      {
        "name": "PuedeEscribir",
        "type": "boolean",
        "value": "@and(equals(variables('Modo'), 'APLICAR'), equals(trim(coalesce(triggerBody()?['text_1'], '')), 'APLICAR BONOS'))"
      }
    ]
  }
  ```

## 4. `Inicializar_Pasada` — InitializeVariable

- Dentro de: raíz
- Después de: `Inicializar_PuedeEscribir` (Succeeded)
- Entradas:
  ```json
  {
    "variables": [
      {
        "name": "Pasada",
        "type": "integer",
        "value": 0
      }
    ]
  }
  ```

## 5. `Inicializar_TotalPasadas` — InitializeVariable

- Dentro de: raíz
- Después de: `Inicializar_Pasada` (Succeeded)
- Entradas:
  ```json
  {
    "variables": [
      {
        "name": "TotalPasadas",
        "type": "integer",
        "value": "@if(variables('PuedeEscribir'), 2, 1)"
      }
    ]
  }
  ```

## 6. `Inicializar_EscribirAhora` — InitializeVariable

- Dentro de: raíz
- Después de: `Inicializar_TotalPasadas` (Succeeded)
- Entradas:
  ```json
  {
    "variables": [
      {
        "name": "EscribirAhora",
        "type": "boolean",
        "value": false
      }
    ]
  }
  ```

## 7. `Inicializar_ListaDisponible` — InitializeVariable

- Dentro de: raíz
- Después de: `Inicializar_EscribirAhora` (Succeeded)
- Entradas:
  ```json
  {
    "variables": [
      {
        "name": "ListaDisponible",
        "type": "boolean",
        "value": false
      }
    ]
  }
  ```

## 8. `Inicializar_Reporte` — InitializeVariable

- Dentro de: raíz
- Después de: `Inicializar_ListaDisponible` (Succeeded)
- Entradas:
  ```json
  {
    "variables": [
      {
        "name": "Reporte",
        "type": "array",
        "value": []
      }
    ]
  }
  ```

## 9. `Esquema` — Compose

- Dentro de: raíz
- Después de: `Inicializar_Reporte` (Succeeded)
- Entradas: pegar el contenido completo de `flow/flow-config.json`.

## 10. `Validar_Modo` — If

- Dentro de: raíz
- Después de: `Esquema` (Succeeded)
- Condición (modo avanzado / expresión): `or(not(contains(createArray('AUDITAR', 'APLICAR'), variables('Modo'))), and(equals(variables('Modo'), 'APLICAR'), not(variables('PuedeEscribir'))))` es igual a `true`

## 11. `Terminar_Modo_Invalido` — Terminate

- Dentro de: Validar_Modo [actions]
- Después de: inicio del contenedor
- Entradas:
  ```json
  {
    "runStatus": "Failed",
    "runError": {
      "code": "MODO_INVALIDO",
      "message": "Modo debe ser AUDITAR o APLICAR. APLICAR exige Confirmacion = APLICAR BONOS. No se realizó ninguna operación."
    }
  }
  ```

## 12. `TRY` — Scope

- Dentro de: raíz
- Después de: `Validar_Modo` (Succeeded)

## 13. `Pasadas` — Until

- Dentro de: TRY [actions]
- Después de: inicio del contenedor
- Hasta: `@greaterOrEquals(variables('Pasada'), variables('TotalPasadas'))`; límite 2 iteraciones, tiempo PT2H

## 14. `Incrementar_Pasada` — IncrementVariable

- Dentro de: TRY [actions] › Pasadas [actions]
- Después de: inicio del contenedor
- Entradas:
  ```json
  {
    "name": "Pasada",
    "value": 1
  }
  ```

## 15. `Fijar_EscribirAhora` — SetVariable

- Dentro de: TRY [actions] › Pasadas [actions]
- Después de: `Incrementar_Pasada` (Succeeded)
- Entradas:
  ```json
  {
    "name": "EscribirAhora",
    "value": "@and(variables('PuedeEscribir'), equals(variables('Pasada'), 1))"
  }
  ```

## 16. `GET_Listas` — HTTP SP

- Dentro de: TRY [actions] › Pasadas [actions]
- Después de: `Fijar_EscribirAhora` (Succeeded)
- Dirección del sitio: `@variables('Sitio')`
- Método: **GET**
- URI: `_api/web/lists?$select=Id,Title,BaseTemplate,EnableVersioning,MajorVersionLimit,ItemCount,Hidden&$filter=startswith(Title,'Bonos_')`
- Encabezados:
  ```json
  {"Accept": "application/json;odata=nometadata"}
  ```
- Configuración › Directiva de reintentos: Exponencial, 6 reintentos, intervalo PT10S, mínimo PT5S, máximo PT2M

## 17. `Por_Cada_Lista` — Foreach

- Dentro de: TRY [actions] › Pasadas [actions]
- Después de: `GET_Listas` (Succeeded)
- Seleccionar una salida: `@outputs('Esquema')?['lists']`
- Simultaneidad: activada, grado de paralelismo **1**

## 18. `Lista_Existente` — Query

- Dentro de: TRY [actions] › Pasadas [actions] › Por_Cada_Lista [actions]
- Después de: inicio del contenedor
- Entradas:
  ```json
  {
    "from": "@body('GET_Listas')?['value']",
    "where": "@equals(toLower(item()?['Title']), toLower(items('Por_Cada_Lista')?['title']))"
  }
  ```

## 19. `Fijar_ListaDisponible` — SetVariable

- Dentro de: TRY [actions] › Pasadas [actions] › Por_Cada_Lista [actions]
- Después de: `Lista_Existente` (Succeeded)
- Entradas:
  ```json
  {
    "name": "ListaDisponible",
    "value": "@greater(length(body('Lista_Existente')), 0)"
  }
  ```

## 20. `Si_Falta_Lista` — If

- Dentro de: TRY [actions] › Pasadas [actions] › Por_Cada_Lista [actions]
- Después de: `Fijar_ListaDisponible` (Succeeded)
- Condición (modo avanzado / expresión): `not(variables('ListaDisponible'))` es igual a `true`

## 21. `Crear_Lista` — If

- Dentro de: TRY [actions] › Pasadas [actions] › Por_Cada_Lista [actions] › Si_Falta_Lista [actions]
- Después de: inicio del contenedor
- Condición (modo avanzado / expresión): `variables('EscribirAhora')` es igual a `true`

## 22. `Crear_Lista_HTTP` — HTTP SP

- Dentro de: TRY [actions] › Pasadas [actions] › Por_Cada_Lista [actions] › Si_Falta_Lista [actions] › Crear_Lista [actions]
- Después de: inicio del contenedor
- Dirección del sitio: `@variables('Sitio')`
- Método: **POST**
- URI: `_api/web/lists`
- Encabezados:
  ```json
  {"Accept": "application/json;odata=verbose", "Content-Type": "application/json;odata=verbose"}
  ```
- Cuerpo: `@{string(items('Por_Cada_Lista')?['createBody'])}`
- Configuración › Directiva de reintentos: Exponencial, 6 reintentos, intervalo PT10S, mínimo PT5S, máximo PT2M

## 23. `Crear_Lista_Reportar` — AppendToArrayVariable

- Dentro de: TRY [actions] › Pasadas [actions] › Por_Cada_Lista [actions] › Si_Falta_Lista [actions] › Crear_Lista [actions]
- Después de: `Crear_Lista_HTTP` (Succeeded/Failed/TimedOut)
- Entradas:
  ```json
  {
    "name": "Reporte",
    "value": {
      "pasada": "@variables('Pasada')",
      "lista": "@{items('Por_Cada_Lista')?['title']}",
      "objeto": "LISTA",
      "nombre": "@{items('Por_Cada_Lista')?['title']}",
      "estado": "FALTANTE",
      "accion": "CREAR",
      "resultado": "@{if(and(greaterOrEquals(int(coalesce(outputs('Crear_Lista_HTTP')?['statusCode'],0)),200),less(int(coalesce(outputs('Crear_Lista_HTTP')?['statusCode'],0)),300)),'APLICADO','ERROR')}",
      "detalle": "@{concat('HTTP ', string(outputs('Crear_Lista_HTTP')?['statusCode']), ' ', take(string(outputs('Crear_Lista_HTTP')?['body']), 800))}",
      "fechaUtc": "@{utcNow()}"
    }
  }
  ```

## 24. `Fijar_Lista_Creada` — SetVariable

- Dentro de: TRY [actions] › Pasadas [actions] › Por_Cada_Lista [actions] › Si_Falta_Lista [actions] › Crear_Lista [actions]
- Después de: `Crear_Lista_Reportar` (Succeeded)
- Entradas:
  ```json
  {
    "name": "ListaDisponible",
    "value": "@and(greaterOrEquals(int(coalesce(outputs('Crear_Lista_HTTP')?['statusCode'],0)),200),less(int(coalesce(outputs('Crear_Lista_HTTP')?['statusCode'],0)),300))"
  }
  ```

## 25. `Crear_Lista_Reportar_Pendiente` — AppendToArrayVariable

- Dentro de: TRY [actions] › Pasadas [actions] › Por_Cada_Lista [actions] › Si_Falta_Lista [actions] › Crear_Lista [else]
- Después de: inicio del contenedor
- Entradas:
  ```json
  {
    "name": "Reporte",
    "value": {
      "pasada": "@variables('Pasada')",
      "lista": "@{items('Por_Cada_Lista')?['title']}",
      "objeto": "LISTA",
      "nombre": "@{items('Por_Cada_Lista')?['title']}",
      "estado": "FALTANTE",
      "accion": "CREAR",
      "resultado": "PENDIENTE",
      "detalle": "@{concat('Se creará (BaseTemplate ', string(items('Por_Cada_Lista')?['baseTemplate']), ') con columnas: ', join(items('Por_Cada_Lista')?['fieldNames'], ', '))}",
      "fechaUtc": "@{utcNow()}"
    }
  }
  ```

## 26. `Si_Lista_Disponible` — If

- Dentro de: TRY [actions] › Pasadas [actions] › Por_Cada_Lista [actions]
- Después de: `Si_Falta_Lista` (Succeeded)
- Condición (modo avanzado / expresión): `variables('ListaDisponible')` es igual a `true`

## 27. `GET_Lista` — HTTP SP

- Dentro de: TRY [actions] › Pasadas [actions] › Por_Cada_Lista [actions] › Si_Lista_Disponible [actions]
- Después de: inicio del contenedor
- Dirección del sitio: `@variables('Sitio')`
- Método: **GET**
- URI: `_api/web/lists/getbytitle('@{items('Por_Cada_Lista')?['title']}')?$select=Id,Title,BaseTemplate,EnableVersioning,MajorVersionLimit,ItemCount,HasUniqueRoleAssignments`
- Encabezados:
  ```json
  {"Accept": "application/json;odata=nometadata"}
  ```
- Configuración › Directiva de reintentos: Exponencial, 6 reintentos, intervalo PT10S, mínimo PT5S, máximo PT2M

## 28. `Reportar_Estado_Lista` — AppendToArrayVariable

- Dentro de: TRY [actions] › Pasadas [actions] › Por_Cada_Lista [actions] › Si_Lista_Disponible [actions]
- Después de: `GET_Lista` (Succeeded)
- Entradas:
  ```json
  {
    "name": "Reporte",
    "value": {
      "pasada": "@variables('Pasada')",
      "lista": "@{items('Por_Cada_Lista')?['title']}",
      "objeto": "LISTA",
      "nombre": "@{items('Por_Cada_Lista')?['title']}",
      "estado": "@{if(equals(body('GET_Lista')?['BaseTemplate'], items('Por_Cada_Lista')?['baseTemplate']), 'EXISTE', 'PLANTILLA_DIFERENTE')}",
      "accion": "NINGUNA",
      "resultado": "@{if(equals(body('GET_Lista')?['BaseTemplate'], items('Por_Cada_Lista')?['baseTemplate']), 'OK', 'REVISAR')}",
      "detalle": "@{concat('BaseTemplate=', string(body('GET_Lista')?['BaseTemplate']), '; Elementos=', string(body('GET_Lista')?['ItemCount']), '; Versionado=', string(body('GET_Lista')?['EnableVersioning']), '; MaxVersiones=', string(body('GET_Lista')?['MajorVersionLimit']), '; PermisosUnicos=', string(body('GET_Lista')?['HasUniqueRoleAssignments']))}",
      "fechaUtc": "@{utcNow()}"
    }
  }
  ```

## 29. `Si_Falta_Versionado` — If

- Dentro de: TRY [actions] › Pasadas [actions] › Por_Cada_Lista [actions] › Si_Lista_Disponible [actions]
- Después de: `Reportar_Estado_Lista` (Succeeded)
- Condición (modo avanzado / expresión): `and(equals(items('Por_Cada_Lista')?['versioning']?['enabled'], true), not(equals(body('GET_Lista')?['EnableVersioning'], true)))` es igual a `true`

## 30. `Versionado` — If

- Dentro de: TRY [actions] › Pasadas [actions] › Por_Cada_Lista [actions] › Si_Lista_Disponible [actions] › Si_Falta_Versionado [actions]
- Después de: inicio del contenedor
- Condición (modo avanzado / expresión): `variables('EscribirAhora')` es igual a `true`

## 31. `Versionado_HTTP` — HTTP SP

- Dentro de: TRY [actions] › Pasadas [actions] › Por_Cada_Lista [actions] › Si_Lista_Disponible [actions] › Si_Falta_Versionado [actions] › Versionado [actions]
- Después de: inicio del contenedor
- Dirección del sitio: `@variables('Sitio')`
- Método: **POST**
- URI: `_api/web/lists(guid'@{body('GET_Lista')?['Id']}')`
- Encabezados:
  ```json
  {"Accept": "application/json;odata=verbose", "Content-Type": "application/json;odata=verbose", "X-HTTP-Method": "MERGE", "IF-MATCH": "*"}
  ```
- Cuerpo: `@{string(items('Por_Cada_Lista')?['versioningBody'])}`
- Configuración › Directiva de reintentos: Exponencial, 6 reintentos, intervalo PT10S, mínimo PT5S, máximo PT2M

## 32. `Versionado_Reportar` — AppendToArrayVariable

- Dentro de: TRY [actions] › Pasadas [actions] › Por_Cada_Lista [actions] › Si_Lista_Disponible [actions] › Si_Falta_Versionado [actions] › Versionado [actions]
- Después de: `Versionado_HTTP` (Succeeded/Failed/TimedOut)
- Entradas:
  ```json
  {
    "name": "Reporte",
    "value": {
      "pasada": "@variables('Pasada')",
      "lista": "@{items('Por_Cada_Lista')?['title']}",
      "objeto": "VERSIONADO",
      "nombre": "@{items('Por_Cada_Lista')?['title']}",
      "estado": "VERSIONADO_DESACTIVADO",
      "accion": "ACTUALIZAR",
      "resultado": "@{if(and(greaterOrEquals(int(coalesce(outputs('Versionado_HTTP')?['statusCode'],0)),200),less(int(coalesce(outputs('Versionado_HTTP')?['statusCode'],0)),300)),'APLICADO','ERROR')}",
      "detalle": "@{concat('HTTP ', string(outputs('Versionado_HTTP')?['statusCode']), ' ', take(string(outputs('Versionado_HTTP')?['body']), 800))}",
      "fechaUtc": "@{utcNow()}"
    }
  }
  ```

## 33. `Versionado_Reportar_Pendiente` — AppendToArrayVariable

- Dentro de: TRY [actions] › Pasadas [actions] › Por_Cada_Lista [actions] › Si_Lista_Disponible [actions] › Si_Falta_Versionado [actions] › Versionado [else]
- Después de: inicio del contenedor
- Entradas:
  ```json
  {
    "name": "Reporte",
    "value": {
      "pasada": "@variables('Pasada')",
      "lista": "@{items('Por_Cada_Lista')?['title']}",
      "objeto": "VERSIONADO",
      "nombre": "@{items('Por_Cada_Lista')?['title']}",
      "estado": "VERSIONADO_DESACTIVADO",
      "accion": "ACTUALIZAR",
      "resultado": "PENDIENTE",
      "detalle": "@{concat('Se habilitará versionado con ', string(items('Por_Cada_Lista')?['versioning']?['majorVersionLimit']), ' versiones principales')}",
      "fechaUtc": "@{utcNow()}"
    }
  }
  ```

## 34. `Si_Muestra_Registros` — If

- Dentro de: TRY [actions] › Pasadas [actions] › Por_Cada_Lista [actions] › Si_Lista_Disponible [actions]
- Después de: `Si_Falta_Versionado` (Succeeded)
- Condición (modo avanzado / expresión): `not(empty(coalesce(items('Por_Cada_Lista')?['auditItemsSelect'], '')))` es igual a `true`

## 35. `GET_Muestra` — HTTP SP

- Dentro de: TRY [actions] › Pasadas [actions] › Por_Cada_Lista [actions] › Si_Lista_Disponible [actions] › Si_Muestra_Registros [actions]
- Después de: inicio del contenedor
- Dirección del sitio: `@variables('Sitio')`
- Método: **GET**
- URI: `_api/web/lists(guid'@{body('GET_Lista')?['Id']}')/items?$select=@{items('Por_Cada_Lista')?['auditItemsSelect']}&$top=50`
- Encabezados:
  ```json
  {"Accept": "application/json;odata=nometadata"}
  ```
- Configuración › Directiva de reintentos: Exponencial, 6 reintentos, intervalo PT10S, mínimo PT5S, máximo PT2M

## 36. `Reportar_Muestra` — AppendToArrayVariable

- Dentro de: TRY [actions] › Pasadas [actions] › Por_Cada_Lista [actions] › Si_Lista_Disponible [actions] › Si_Muestra_Registros [actions]
- Después de: `GET_Muestra` (Succeeded/Failed/TimedOut)
- Entradas:
  ```json
  {
    "name": "Reporte",
    "value": {
      "pasada": "@variables('Pasada')",
      "lista": "@{items('Por_Cada_Lista')?['title']}",
      "objeto": "MUESTRA_REGISTROS",
      "nombre": "@{items('Por_Cada_Lista')?['title']}",
      "estado": "LECTURA",
      "accion": "NINGUNA",
      "resultado": "INFO",
      "detalle": "@{take(concat('HTTP ', string(outputs('GET_Muestra')?['statusCode']), ' ', string(outputs('GET_Muestra')?['body'])), 3000)}",
      "fechaUtc": "@{utcNow()}"
    }
  }
  ```

## 37. `GET_Campos` — HTTP SP

- Dentro de: TRY [actions] › Pasadas [actions] › Por_Cada_Lista [actions] › Si_Lista_Disponible [actions]
- Después de: `Si_Muestra_Registros` (Succeeded)
- Dirección del sitio: `@variables('Sitio')`
- Método: **GET**
- URI: `_api/web/lists(guid'@{body('GET_Lista')?['Id']}')/fields?$select=Id,Title,InternalName,TypeAsString,Required,Indexed,EnforceUniqueValues,Hidden,ReadOnlyField`
- Encabezados:
  ```json
  {"Accept": "application/json;odata=nometadata"}
  ```
- Configuración › Directiva de reintentos: Exponencial, 6 reintentos, intervalo PT10S, mínimo PT5S, máximo PT2M

## 38. `Por_Cada_Campo` — Foreach

- Dentro de: TRY [actions] › Pasadas [actions] › Por_Cada_Lista [actions] › Si_Lista_Disponible [actions]
- Después de: `GET_Campos` (Succeeded)
- Seleccionar una salida: `@items('Por_Cada_Lista')?['fields']`
- Simultaneidad: activada, grado de paralelismo **1**

## 39. `Campo_Por_Nombre` — Query

- Dentro de: TRY [actions] › Pasadas [actions] › Por_Cada_Lista [actions] › Si_Lista_Disponible [actions] › Por_Cada_Campo [actions]
- Después de: inicio del contenedor
- Entradas:
  ```json
  {
    "from": "@body('GET_Campos')?['value']",
    "where": "@equals(item()?['InternalName'], items('Por_Cada_Campo')?['internalName'])"
  }
  ```

## 40. `Campo_Equivalente` — Query

- Dentro de: TRY [actions] › Pasadas [actions] › Por_Cada_Lista [actions] › Si_Lista_Disponible [actions] › Por_Cada_Campo [actions]
- Después de: `Campo_Por_Nombre` (Succeeded)
- Entradas:
  ```json
  {
    "from": "@body('GET_Campos')?['value']",
    "where": "@and(not(equals(item()?['InternalName'], items('Por_Cada_Campo')?['internalName'])), equals(item()?['Hidden'], false), or(equals(toLower(item()?['InternalName']), toLower(items('Por_Cada_Campo')?['internalName'])), equals(toLower(item()?['Title']), toLower(items('Por_Cada_Campo')?['displayName']))))"
  }
  ```

## 41. `Estado_Campo` — Compose

- Dentro de: TRY [actions] › Pasadas [actions] › Por_Cada_Lista [actions] › Si_Lista_Disponible [actions] › Por_Cada_Campo [actions]
- Después de: `Campo_Equivalente` (Succeeded)
- Entradas:
  ```json
  "@if(greater(length(body('Campo_Por_Nombre')),0), if(not(or(contains(items('Por_Cada_Campo')?['compatibleTypes'],'*'), contains(items('Por_Cada_Campo')?['compatibleTypes'], first(body('Campo_Por_Nombre'))?['TypeAsString']))), 'REVISAR',  if(or(and(items('Por_Cada_Campo')?['indexed'], not(equals(first(body('Campo_Por_Nombre'))?['Indexed'], true))), and(items('Por_Cada_Campo')?['unique'], not(equals(first(body('Campo_Por_Nombre'))?['EnforceUniqueValues'], true)))), 'AJUSTAR', 'OK')), if(or(greater(length(body('Campo_Equivalente')),0), not(items('Por_Cada_Campo')?['create'])), 'REVISAR', 'FALTANTE'))"
  ```

## 42. `Segun_Estado` — Switch

- Dentro de: TRY [actions] › Pasadas [actions] › Por_Cada_Lista [actions] › Si_Lista_Disponible [actions] › Por_Cada_Campo [actions]
- Después de: `Estado_Campo` (Succeeded)
- Activar: `@outputs('Estado_Campo')`; casos: `FALTANTE`, `AJUSTAR`, `OK` y predeterminado

## 43. `Crear_Campo` — If

- Dentro de: TRY [actions] › Pasadas [actions] › Por_Cada_Lista [actions] › Si_Lista_Disponible [actions] › Por_Cada_Campo [actions] › Segun_Estado [Caso_FALTANTE]
- Después de: inicio del contenedor
- Condición (modo avanzado / expresión): `variables('EscribirAhora')` es igual a `true`

## 44. `Crear_Campo_HTTP` — HTTP SP

- Dentro de: TRY [actions] › Pasadas [actions] › Por_Cada_Lista [actions] › Si_Lista_Disponible [actions] › Por_Cada_Campo [actions] › Segun_Estado [Caso_FALTANTE] › Crear_Campo [actions]
- Después de: inicio del contenedor
- Dirección del sitio: `@variables('Sitio')`
- Método: **POST**
- URI: `_api/web/lists(guid'@{body('GET_Lista')?['Id']}')/fields/createfieldasxml`
- Encabezados:
  ```json
  {"Accept": "application/json;odata=verbose", "Content-Type": "application/json;odata=verbose"}
  ```
- Cuerpo: `@{string(items('Por_Cada_Campo')?['createBody'])}`
- Configuración › Directiva de reintentos: Exponencial, 6 reintentos, intervalo PT10S, mínimo PT5S, máximo PT2M

## 45. `Crear_Campo_Reportar` — AppendToArrayVariable

- Dentro de: TRY [actions] › Pasadas [actions] › Por_Cada_Lista [actions] › Si_Lista_Disponible [actions] › Por_Cada_Campo [actions] › Segun_Estado [Caso_FALTANTE] › Crear_Campo [actions]
- Después de: `Crear_Campo_HTTP` (Succeeded/Failed/TimedOut)
- Entradas:
  ```json
  {
    "name": "Reporte",
    "value": {
      "pasada": "@variables('Pasada')",
      "lista": "@{items('Por_Cada_Lista')?['title']}",
      "objeto": "CAMPO",
      "nombre": "@{items('Por_Cada_Campo')?['internalName']}",
      "estado": "FALTANTE",
      "accion": "CREAR",
      "resultado": "@{if(and(greaterOrEquals(int(coalesce(outputs('Crear_Campo_HTTP')?['statusCode'],0)),200),less(int(coalesce(outputs('Crear_Campo_HTTP')?['statusCode'],0)),300)),'APLICADO','ERROR')}",
      "detalle": "@{concat('HTTP ', string(outputs('Crear_Campo_HTTP')?['statusCode']), ' ', take(string(outputs('Crear_Campo_HTTP')?['body']), 800))}",
      "fechaUtc": "@{utcNow()}"
    }
  }
  ```

## 46. `Crear_Campo_Reportar_Pendiente` — AppendToArrayVariable

- Dentro de: TRY [actions] › Pasadas [actions] › Por_Cada_Lista [actions] › Si_Lista_Disponible [actions] › Por_Cada_Campo [actions] › Segun_Estado [Caso_FALTANTE] › Crear_Campo [else]
- Después de: inicio del contenedor
- Entradas:
  ```json
  {
    "name": "Reporte",
    "value": {
      "pasada": "@variables('Pasada')",
      "lista": "@{items('Por_Cada_Lista')?['title']}",
      "objeto": "CAMPO",
      "nombre": "@{items('Por_Cada_Campo')?['internalName']}",
      "estado": "FALTANTE",
      "accion": "CREAR",
      "resultado": "PENDIENTE",
      "detalle": "@{concat('Se creará con SchemaXml: ', items('Por_Cada_Campo')?['createBody']?['parameters']?['SchemaXml'])}",
      "fechaUtc": "@{utcNow()}"
    }
  }
  ```

## 47. `Ajustar_Campo` — If

- Dentro de: TRY [actions] › Pasadas [actions] › Por_Cada_Lista [actions] › Si_Lista_Disponible [actions] › Por_Cada_Campo [actions] › Segun_Estado [Caso_AJUSTAR]
- Después de: inicio del contenedor
- Condición (modo avanzado / expresión): `variables('EscribirAhora')` es igual a `true`

## 48. `Ajustar_Campo_HTTP` — HTTP SP

- Dentro de: TRY [actions] › Pasadas [actions] › Por_Cada_Lista [actions] › Si_Lista_Disponible [actions] › Por_Cada_Campo [actions] › Segun_Estado [Caso_AJUSTAR] › Ajustar_Campo [actions]
- Después de: inicio del contenedor
- Dirección del sitio: `@variables('Sitio')`
- Método: **POST**
- URI: `_api/web/lists(guid'@{body('GET_Lista')?['Id']}')/fields/getbyinternalnameortitle('@{items('Por_Cada_Campo')?['internalName']}')`
- Encabezados:
  ```json
  {"Accept": "application/json;odata=verbose", "Content-Type": "application/json;odata=verbose", "X-HTTP-Method": "MERGE", "IF-MATCH": "*"}
  ```
- Cuerpo: `@{string(items('Por_Cada_Campo')?['adjustBody'])}`
- Configuración › Directiva de reintentos: Exponencial, 6 reintentos, intervalo PT10S, mínimo PT5S, máximo PT2M

## 49. `Ajustar_Campo_Reportar` — AppendToArrayVariable

- Dentro de: TRY [actions] › Pasadas [actions] › Por_Cada_Lista [actions] › Si_Lista_Disponible [actions] › Por_Cada_Campo [actions] › Segun_Estado [Caso_AJUSTAR] › Ajustar_Campo [actions]
- Después de: `Ajustar_Campo_HTTP` (Succeeded/Failed/TimedOut)
- Entradas:
  ```json
  {
    "name": "Reporte",
    "value": {
      "pasada": "@variables('Pasada')",
      "lista": "@{items('Por_Cada_Lista')?['title']}",
      "objeto": "INDICE_UNICIDAD",
      "nombre": "@{items('Por_Cada_Campo')?['internalName']}",
      "estado": "PENDIENTE_INDICE_O_UNICIDAD",
      "accion": "ACTUALIZAR",
      "resultado": "@{if(and(greaterOrEquals(int(coalesce(outputs('Ajustar_Campo_HTTP')?['statusCode'],0)),200),less(int(coalesce(outputs('Ajustar_Campo_HTTP')?['statusCode'],0)),300)),'APLICADO','ERROR')}",
      "detalle": "@{concat('HTTP ', string(outputs('Ajustar_Campo_HTTP')?['statusCode']), ' ', take(string(outputs('Ajustar_Campo_HTTP')?['body']), 800))}",
      "fechaUtc": "@{utcNow()}"
    }
  }
  ```

## 50. `Ajustar_Campo_Reportar_Pendiente` — AppendToArrayVariable

- Dentro de: TRY [actions] › Pasadas [actions] › Por_Cada_Lista [actions] › Si_Lista_Disponible [actions] › Por_Cada_Campo [actions] › Segun_Estado [Caso_AJUSTAR] › Ajustar_Campo [else]
- Después de: inicio del contenedor
- Entradas:
  ```json
  {
    "name": "Reporte",
    "value": {
      "pasada": "@variables('Pasada')",
      "lista": "@{items('Por_Cada_Lista')?['title']}",
      "objeto": "INDICE_UNICIDAD",
      "nombre": "@{items('Por_Cada_Campo')?['internalName']}",
      "estado": "PENDIENTE_INDICE_O_UNICIDAD",
      "accion": "ACTUALIZAR",
      "resultado": "PENDIENTE",
      "detalle": "@{concat('Actual Indexed=', string(first(body('Campo_Por_Nombre'))?['Indexed']), ', EnforceUniqueValues=', string(first(body('Campo_Por_Nombre'))?['EnforceUniqueValues']), '. Objetivo indexed=', string(items('Por_Cada_Campo')?['indexed']), ', unique=', string(items('Por_Cada_Campo')?['unique']))}",
      "fechaUtc": "@{utcNow()}"
    }
  }
  ```

## 51. `Reportar_Campo_OK` — AppendToArrayVariable

- Dentro de: TRY [actions] › Pasadas [actions] › Por_Cada_Lista [actions] › Si_Lista_Disponible [actions] › Por_Cada_Campo [actions] › Segun_Estado [Caso_OK]
- Después de: inicio del contenedor
- Entradas:
  ```json
  {
    "name": "Reporte",
    "value": {
      "pasada": "@variables('Pasada')",
      "lista": "@{items('Por_Cada_Lista')?['title']}",
      "objeto": "CAMPO",
      "nombre": "@{items('Por_Cada_Campo')?['internalName']}",
      "estado": "@{if(and(not(equals(items('Por_Cada_Campo')?['required'], null)), not(equals(items('Por_Cada_Campo')?['required'], first(body('Campo_Por_Nombre'))?['Required']))), 'REQUERIDO_DIFIERE', 'EXISTE')}",
      "accion": "NINGUNA",
      "resultado": "@{if(and(not(equals(items('Por_Cada_Campo')?['required'], null)), not(equals(items('Por_Cada_Campo')?['required'], first(body('Campo_Por_Nombre'))?['Required']))), 'ADVERTENCIA', 'OK')}",
      "detalle": "@{concat('Tipo=', first(body('Campo_Por_Nombre'))?['TypeAsString'], '; Required=', string(first(body('Campo_Por_Nombre'))?['Required']), '; Indexed=', string(first(body('Campo_Por_Nombre'))?['Indexed']), '; Unique=', string(first(body('Campo_Por_Nombre'))?['EnforceUniqueValues']))}",
      "fechaUtc": "@{utcNow()}"
    }
  }
  ```

## 52. `Reportar_Campo_Revisar` — AppendToArrayVariable

- Dentro de: TRY [actions] › Pasadas [actions] › Por_Cada_Lista [actions] › Si_Lista_Disponible [actions] › Por_Cada_Campo [actions] › Segun_Estado [default]
- Después de: inicio del contenedor
- Entradas:
  ```json
  {
    "name": "Reporte",
    "value": {
      "pasada": "@variables('Pasada')",
      "lista": "@{items('Por_Cada_Lista')?['title']}",
      "objeto": "CAMPO",
      "nombre": "@{items('Por_Cada_Campo')?['internalName']}",
      "estado": "INCOMPATIBLE_O_EQUIVALENTE",
      "accion": "REVISAR",
      "resultado": "REVISAR",
      "detalle": "@{take(concat('Tipos aceptados: ', join(items('Por_Cada_Campo')?['compatibleTypes'], '/'), if(items('Por_Cada_Campo')?['create'], '', ' (columna existente, no se crea)'), '. Por nombre: ', string(body('Campo_Por_Nombre')), '. Equivalentes por título: ', string(body('Campo_Equivalente'))), 1500)}",
      "fechaUtc": "@{utcNow()}"
    }
  }
  ```

## 53. `CATCH` — Scope

- Dentro de: raíz
- Después de: `TRY` (Failed/TimedOut/Skipped)

## 54. `Errores_TRY` — Query

- Dentro de: CATCH [actions]
- Después de: inicio del contenedor
- Entradas:
  ```json
  {
    "from": "@result('TRY')",
    "where": "@not(equals(item()?['status'], 'Succeeded'))"
  }
  ```

## 55. `Reportar_Error_General` — AppendToArrayVariable

- Dentro de: CATCH [actions]
- Después de: `Errores_TRY` (Succeeded)
- Entradas:
  ```json
  {
    "name": "Reporte",
    "value": {
      "pasada": "@variables('Pasada')",
      "lista": "",
      "objeto": "FLUJO",
      "nombre": "TRY",
      "estado": "FALLA_NO_CONTROLADA",
      "accion": "NINGUNA",
      "resultado": "ERROR",
      "detalle": "@{take(string(body('Errores_TRY')), 3000)}",
      "fechaUtc": "@{utcNow()}"
    }
  }
  ```

## 56. `FINALLY` — Scope

- Dentro de: raíz
- Después de: `CATCH` (Succeeded/Failed/TimedOut/Skipped)

## 57. `Filtrar_Errores` — Query

- Dentro de: FINALLY [actions]
- Después de: inicio del contenedor
- Entradas:
  ```json
  {
    "from": "@variables('Reporte')",
    "where": "@equals(item()?['resultado'], 'ERROR')"
  }
  ```

## 58. `Filtrar_Pendientes_Tras_Aplicar` — Query

- Dentro de: FINALLY [actions]
- Después de: `Filtrar_Errores` (Succeeded)
- Entradas:
  ```json
  {
    "from": "@variables('Reporte')",
    "where": "@and(equals(item()?['resultado'], 'PENDIENTE'), equals(item()?['pasada'], 2))"
  }
  ```

## 59. `Filtrar_Pendientes_Plan` — Query

- Dentro de: FINALLY [actions]
- Después de: `Filtrar_Pendientes_Tras_Aplicar` (Succeeded)
- Entradas:
  ```json
  {
    "from": "@variables('Reporte')",
    "where": "@and(equals(item()?['resultado'], 'PENDIENTE'), equals(item()?['pasada'], 1))"
  }
  ```

## 60. `Filtrar_Aplicados` — Query

- Dentro de: FINALLY [actions]
- Después de: `Filtrar_Pendientes_Plan` (Succeeded)
- Entradas:
  ```json
  {
    "from": "@variables('Reporte')",
    "where": "@equals(item()?['resultado'], 'APLICADO')"
  }
  ```

## 61. `Filtrar_Revisar` — Query

- Dentro de: FINALLY [actions]
- Después de: `Filtrar_Aplicados` (Succeeded)
- Entradas:
  ```json
  {
    "from": "@variables('Reporte')",
    "where": "@and(equals(item()?['resultado'], 'REVISAR'), equals(item()?['pasada'], variables('Pasada')))"
  }
  ```

## 62. `Filtrar_Advertencias` — Query

- Dentro de: FINALLY [actions]
- Después de: `Filtrar_Revisar` (Succeeded)
- Entradas:
  ```json
  {
    "from": "@variables('Reporte')",
    "where": "@and(equals(item()?['resultado'], 'ADVERTENCIA'), equals(item()?['pasada'], variables('Pasada')))"
  }
  ```

## 63. `Resumen` — Compose

- Dentro de: FINALLY [actions]
- Después de: `Filtrar_Advertencias` (Succeeded)
- Entradas:
  ```json
  {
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
    "estadoFinal": "@if(or(greater(length(body('Filtrar_Errores')),0), greater(length(body('Filtrar_Pendientes_Tras_Aplicar')),0)), 'FALLIDO', if(greater(length(body('Filtrar_Revisar')),0), 'REVISION_REQUERIDA', if(greater(length(body('Filtrar_Aplicados')),0), 'APLICADO', if(greater(length(body('Filtrar_Pendientes_Plan')),0), 'CAMBIOS_PENDIENTES', 'SIN_CAMBIOS'))))"
  }
  ```

## 64. `Reporte_Final` — Compose

- Dentro de: FINALLY [actions]
- Después de: `Resumen` (Succeeded)
- Entradas:
  ```json
  {
    "resumen": "@outputs('Resumen')",
    "detalle": "@variables('Reporte')"
  }
  ```

## 65. `Si_Fallo` — If

- Dentro de: FINALLY [actions]
- Después de: `Reporte_Final` (Succeeded)
- Condición (modo avanzado / expresión): `equals(outputs('Resumen')?['estadoFinal'], 'FALLIDO')` es igual a `true`

## 66. `Terminar_Fallido` — Terminate

- Dentro de: FINALLY [actions] › Si_Fallo [actions]
- Después de: inicio del contenedor
- Entradas:
  ```json
  {
    "runStatus": "Failed",
    "runError": {
      "code": "APROVISIONAMIENTO_FALLIDO",
      "message": "@{concat('Errores: ', string(outputs('Resumen')?['errores']), '; pendientes tras aplicar: ', string(outputs('Resumen')?['pendientesTrasAplicar']), '. Ver Reporte_Final.')}"
    }
  }
  ```

