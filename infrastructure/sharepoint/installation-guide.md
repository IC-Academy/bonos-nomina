# Guía de instalación y ejecución

Requisitos: permisos de propietario en el sitio Desarrollo y una conexión de SharePoint en Power Automate con esa cuenta. No hace falta Entra ID, PnP ni secretos.

## A. Instalación (elige una vía)

### Vía 1, recomendada: inyectar en un paquete exportado (unos 10 minutos)

No se entrega un .zip escrito desde cero porque no se puede garantizar su estructura. En su lugar se usa un paquete que exporta el propio tenant y sólo se sustituye la definición.

1. En [Power Automate](https://make.powerautomate.com) › **Crear › Flujo de nube instantáneo** › nombre `BONOS - 02 - Aprovisionamiento SharePoint` › disparador *Desencadenar un flujo manualmente*.
2. Agrega una acción **SharePoint › Enviar una solicitud HTTP a SharePoint**: sitio Desarrollo, método `GET`, URI `_api/web/title`. Guarda.
3. **Mis flujos** › `…` del flujo › **Exportar › Paquete (.zip)** › Descargar.
4. En una terminal con Python 3 y el repositorio (rama `feat/sharepoint-provisioning`):
   ```bash
   python3 infrastructure/sharepoint/tools/inject_package.py ~/Downloads/<exportado>.zip -o ~/Downloads/BONOS-02-aprovisionamiento.zip
   ```
5. **Mis flujos › Importar › Importar paquete (heredado)** › sube `BONOS-02-aprovisionamiento.zip`. En *Configuración de importación* elige **Actualizar** el flujo del paso 1 y selecciona la conexión SharePoint existente › **Importar**.
6. Abre el flujo y revisa que el diseñador no marque errores.

> Si el portal ya no ofrece "Paquete (.zip)" o la importación rechaza el paquete, usa la Vía 2. El script se probó con un paquete sintético que imita la estructura exportada; la aceptación real sólo se confirma importando.

> No subas el .zip al repositorio.

### Vía 2: construcción manual (garantizada, de 1.5 a 2 horas)

Sigue [`flow/flow-actions.md`](flow/flow-actions.md) en orden. Lista cada acción con su nombre exacto, contenedor, *Run after*, URI, encabezados, cuerpo y expresión.

- Usa **exactamente** los nombres de acción indicados, porque las expresiones dependen de ellos.
- En la acción `Esquema` (Redactar) pega el contenido de [`flow/flow-config.json`](flow/flow-config.json).
- Disparador: entradas de texto **Modo** (lista desplegable AUDITAR/APLICAR) y **Confirmacion** (opcional). Si el diseñador las nombra distinto de `text` y `text_1`, ajusta las dos expresiones de `Inicializar_Modo` e `Inicializar_PuedeEscribir`.
- En cada *Aplicar a cada uno*: Configuración › Control de simultaneidad › Activado › **1**.
- En cada HTTP: Configuración › Directiva de reintentos › Exponencial, 6, PT10S, PT5S, PT2M.
- `CATCH`: *Configurar ejecución después de* › TRY = Error, Tiempo agotado, Omitido. `FINALLY`: CATCH = todos los estados.

Referencia completa: [`flow/definition.json`](flow/definition.json), con la misma información en formato de definición de Logic Apps.

## B. Ejecución en modo AUDITAR (obligatoria antes de aplicar)

1. Abre el flujo › **Ejecutar** › Modo = `AUDITAR` y Confirmacion vacía.
2. Al terminar, abre la ejecución › acción `Reporte_Final` › *Mostrar salidas sin procesar*. Copia el JSON.
3. Revisa con [`audit-checklist.md`](audit-checklist.md). Lo esperado según el estado verificado:
   - `Bonos_Matriz`, `Bonos_Validaciones` y `Bonos_Exportaciones` → `LISTA / FALTANTE / PENDIENTE`.
   - Columnas faltantes en las listas existentes → `CAMPO / FALTANTE / PENDIENTE` (el detalle trae el SchemaXml).
   - `REVISAR` → incompatibilidad o equivalente. **Decide antes de aplicar** (ver checklist).
   - `MUESTRA_REGISTROS` de `Bonos_Conceptos` → define si `Title` es el código HUMAN.
4. AUDITAR no escribe nada. Ninguna acción de escritura se ejecuta: todas están dentro de la condición `EscribirAhora`, que es falsa en este modo. Lo comprueba la prueba automática.

> El reporte puede contener nombres de conceptos reales. Compártelo internamente; no lo pegues en GitHub.

## C. Ejecución en modo APLICAR

Sólo después de revisar la auditoría y resolver los `REVISAR` relevantes.

1. **Ejecutar** › Modo = `APLICAR`, Confirmacion = `APLICAR BONOS` (exacto). Si falta la confirmación, el flujo termina en *Fallido* sin tocar nada.
2. Pasada 1: crea listas faltantes, habilita versionado, crea columnas faltantes y ajusta índices y unicidad.
3. Pasada 2: vuelve a auditar sin escribir. Si algo quedó `PENDIENTE`, la ejecución termina **Fallida**.
4. Revisa `Resumen`: `estadoFinal` = `APLICADO` (o `REVISION_REQUERIDA` si quedan incompatibilidades conocidas), `errores` = 0 y `pendientesTrasAplicar` = 0.
5. **Prueba de idempotencia**: ejecuta otra vez APLICAR. Se espera `aplicados` = 0 y `estadoFinal` = `SIN_CAMBIOS` (o `REVISION_REQUERIDA` con las mismas incompatibilidades conocidas).
6. Compara `ItemCount` de `Bonos_Conceptos` en el reporte (`LISTA / detalle`): debe seguir en 4.

Si una ejecución se interrumpe, vuelve a ejecutar APLICAR. Sólo hará lo que falte.

## D. Pruebas locales (sin SharePoint)

```bash
python3 infrastructure/sharepoint/tools/build.py --check                      # artefactos al día con schema.json
python3 -m unittest discover -s infrastructure/sharepoint/tools -v            # 23 pruebas
python3 infrastructure/sharepoint/tools/simulate.py infrastructure/sharepoint/fixtures/estado-inicial.ejemplo.json            # plan AUDITAR
python3 infrastructure/sharepoint/tools/simulate.py infrastructure/sharepoint/fixtures/estado-inicial.ejemplo.json --aplicar  # APLICAR simulado
```

Para simular contra el estado real, guarda (sin publicarla) una foto con el formato del fixture usando las salidas de `GET_Listas` y `GET_Campos`.

## E. Cambiar el esquema

Edita `schema.json` › `python3 infrastructure/sharepoint/tools/build.py` › pruebas › vuelve a pegar `flow/flow-config.json` en `Esquema` (o repite la Vía 1) › AUDITAR › APLICAR.
