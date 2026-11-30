# Checklist de revisión de la auditoría (antes de APLICAR)

Fuente: salida `Reporte_Final` de una ejecución en modo **AUDITAR**. No pegar el reporte en GitHub.

## Alcance
- [ ] `Resumen.modo` = `AUDITAR` y `escrituraAutorizada` = `false`.
- [ ] Sólo aparecen listas `Bonos_*`.
- [ ] No hay entradas `ERROR`. Si las hay, revisar el detalle (permisos, sitio, conexión).

## Listas
- [ ] Las 3 listas nuevas (`Bonos_Matriz`, `Bonos_Validaciones`, `Bonos_Exportaciones`) aparecen como `FALTANTE` o ya existen.
- [ ] Ninguna lista existente aparece como `PLANTILLA_DIFERENTE`. `Bonos_Soportes` debe ser BaseTemplate 101.
- [ ] Anotar `Elementos=` de cada lista (Conceptos = 4) para compararlo después de aplicar.
- [ ] `PermisosUnicos=`: anotarlo. Insumo para el endurecimiento manual de `Bonos_Bitacora`.
- [ ] Versionado: revisar las entradas `VERSIONADO / PENDIENTE`.

## Columnas
- [ ] `FALTANTE`: revisar el SchemaXml del detalle (tipo, opciones, obligatoria, índice, única).
- [ ] `PENDIENTE_INDICE_O_UNICIDAD`: confirmar que no haya duplicados en columnas que serán únicas. Si los hay, la escritura fallará y se reportará.
- [ ] `REVISAR / INCOMPATIBLE_O_EQUIVALENTE`, para cada caso:
  - Tipo distinto con el mismo nombre interno: decidir si se migra manualmente (columna nueva + copia de datos) o si se ajusta el esquema. **El flujo nunca cambia tipos.**
  - Equivalente por título (por ejemplo `Periodo_x0020_ID` con título `PeriodoID`): decidir si se adopta ese nombre interno en `schema.json` o se renombra. El flujo no creará un duplicado.
  - Columna preexistente de Conceptos no encontrada: confirmar el nombre interno real.
- [ ] `REQUERIDO_DIFIERE` (advertencia): sólo informativo. El flujo no cambia la obligatoriedad de columnas existentes.

## Conceptos y código HUMAN
- [ ] En `MUESTRA_REGISTROS` de `Bonos_Conceptos`, confirmar que `Title` contiene el código candidato HUMAN de cada uno de los 4 registros. `Title` es el identificador; no se crea `CodigoHuman`.
- [ ] `HomologadoHuman` aparece como `FALTANTE` (se creará vacía). Después de APLICAR, un responsable la marca en `Sí` sólo para los conceptos homologados oficialmente. El concepto pendiente de homologación queda sin marcar, y por lo tanto bloqueado para exportación. **No inventar códigos.**

## Decisión
- [ ] Opciones de las columnas Choice marcadas como "Propuesta" confirmadas o ajustadas en `schema.json`.
- [ ] `build.py` y pruebas ejecutados tras cualquier ajuste, y `flow-config.json` vuelto a pegar.
- [ ] Autorizado ejecutar APLICAR (Confirmacion = `APLICAR BONOS`).

## Después de APLICAR (aceptación)
- [ ] `estadoFinal` = `APLICADO`, `errores` = 0, `pendientesTrasAplicar` = 0.
- [ ] Existen las 9 listas y la biblioteca `Bonos_Soportes`.
- [ ] Conceptos sigue con 4 elementos.
- [ ] La segunda ejecución de APLICAR da `aplicados` = 0.
- [ ] Ninguna lista ajena al prefijo aparece en el reporte.
