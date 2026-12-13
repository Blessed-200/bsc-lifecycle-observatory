# BSC en sombra: recuperación y experimento de demanda persistente

**Estado:** no hay estrategia ganadora validada ni ejecución financiera habilitada. Esta rama no cambia
los workflows programados ni los punteros de estado. No es necesario descargar un ZIP.

## Qué trae

- El lector de salud usa el archivo crudo por SHA cuando GitHub omite el contenido inline. No parte de
  un estado vacío ni sigue una referencia que puede cambiar entre las dos lecturas.
- Los checkpoints verifican el tamaño antes de subir. El límite controlado sube de 512 a 768 MB para
  recuperar el lote observado de 545,65 MB. Se usan hashes incrementales y restauración en disco, sin
  sobrescribir una base existente. No es una solución ilimitada: al acercarse a 768 MB, separar
  snapshots de SQLite de los diarios o hacer checkpoints más pequeños según el componente dominante.
- La opción **`--research-priority`** da hasta dos turnos adicionales a flujos de pools V2 con
  migración explícita `LaunchedToDEX`, solo si el recolector está cerca del bloque finalizado.
  No reemplaza los doce turnos históricos y no usa mera creación de par como prueba de financiación.
  Es un alcance inicial (evento Flap), no cobertura de todos los lanzamientos. Desactivada por defecto.
- El evaluador en sombra compara una regla congelada (flujo neto comprador positivo tras los primeros
  15 min) contra todas las mismas oportunidades, con salida prevista 30 min después. La alimentación
  continua del simulador de ejecución aún no está conectada; el evaluador consume intentos verificados
  como JSONL. No extrapola reservas observadas tarde ni atribuye dinero a salidas no verificadas.

## Resultado comprobado, no retorno esperado

El primer replay crudo recuperó 86 ventanas de 60/180 segundos. Fue un diagnóstico de reservas de
un solo día, no el protocolo de 15/45 min. En **0 de 86** la observación de entrada llegó a tiempo;
ocho pérdidas simuladas superaron el 90 %. Un proveedor devolvió vacío para un evento presente en el
archivo; esas respuestas no permiten concluir que los pools no tenían financiación.

Con el nuevo lector se puede restaurar fuera de producción el lote
`0ec041d257c0e6d42311e84c3a2fa3efcc029c721eb3b44555f2c016a793d9c3`, cuyo padre es el lote
`0a793ba8f2d0bc48d1d5865d19fe11821cd488d5202864da409d960253c8183b`.
El cursor de protocolo local restaurado es **138525625**; su siguiente bloque sería **138525626**.
No se promovió el respaldo ni se cambió el puntero público. Si el puntero avanzó, no volverlo atrás:
verificar parentesco, tramos, hash de cadena y restauración antes de cualquier promoción.

## Entrada del evaluador

`PYTHONPATH=src python -m bsc_lifecycle.paper oportunidades.jsonl`

Cada fila es una oportunidad única, con `token`, `quote`, `funding_at`, `funding_received_at`,
`flow_through`, `flow_received_at`, `net_buy`, `entry_at`, `exit_at`, `outlay`, `exit_cash`,
`total_gas` y `state`. Tiempos en segundos UTC; importes enteros en unidades mínimas de la misma
contraparte, gas convertido a esa contraparte. `exit_cash` ya descuenta comisiones, impacto y
tributos del token de la simulación de ejecución. Estados `settled`, `buy_reverted`, `sell_reverted`;
un estado no confirmado queda pendiente. Salida revertida se valora en cero efectivo recuperado, no
al último precio. El ROI es neto sobre exposición intentada más gas. Comparar por día y divisa,
sin confundir un mejor ROI sobre menos tickets con más ganancia total.

Para promover: pasar primero un control positivo de logs contra datos conocidos; probar compra y venta
en sombra con estado contemporáneo y costes; validar días cronológicos nuevos, sin ajuste posterior,
con ganancia neta, caída, capital ocupado, sensibilidad a retrasos y pérdidas de cola. Comparar contra
Vectiq solo con capital comparable. Ninguna curva histórica garantiza beneficio diario.
