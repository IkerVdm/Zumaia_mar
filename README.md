# Zumaia Mar para OpenClaw

Script para consultar el parte de mar de Zumaia pensando en salir a navegar o pescar con una embarcación tipo Starfisher 760.

El script cruza:

- viento y rachas de Open-Meteo
- oleaje y periodo de Open-Meteo Marine
- mareas semanales de Zumaia
- amanecer y atardecer
- salida y puesta de luna
- fase lunar e interpretación orientativa para pesca
- avisos costeros de AEMET para Gipuzkoa

Devuelve ventanas sugeridas de salida, con semáforo `VERDE`, `AMARILLO` o `ROJO`.
Además resalta los cambios de marea para estimar cómo pueden afectar a la actividad del pescado.

## Archivos

- `zumaia_mar.py`: script principal
- `OPENCLAW_ZUMAIA.md`: chuleta rápida de uso

## Runtime

Python usado en este entorno:

```powershell
C:\Users\IkerVélezdeMendizaba\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe
```

## Uso diario

Consulta de un día y hora concreta:

```powershell
& 'C:\Users\IkerVélezdeMendizaba\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' 'C:\Users\IkerVélezdeMendizaba\OneDrive - ES72719603C\Documentos\Tiempo\zumaia_mar.py' --mode day --when 2026-06-11T12:00 --openclaw
```

Formato normal:

```powershell
& 'C:\Users\IkerVélezdeMendizaba\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' 'C:\Users\IkerVélezdeMendizaba\OneDrive - ES72719603C\Documentos\Tiempo\zumaia_mar.py' --mode day --when 2026-06-11T12:00
```

## Uso semanal

Resumen de los próximos 7 días:

```powershell
& 'C:\Users\IkerVélezdeMendizaba\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' 'C:\Users\IkerVélezdeMendizaba\OneDrive - ES72719603C\Documentos\Tiempo\zumaia_mar.py' --mode week --days 7 --openclaw
```

Resumen semanal con JSON:

```powershell
& 'C:\Users\IkerVélezdeMendizaba\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' 'C:\Users\IkerVélezdeMendizaba\OneDrive - ES72719603C\Documentos\Tiempo\zumaia_mar.py' --mode week --days 7 --openclaw --json
```

## Instrucciones para OpenClaw

Puedes pasarle este bloque como instrucción:

```text
Usa el script zumaia_mar.py para preparar partes de mar de Zumaia.

Si te pido un día concreto:
- ejecuta zumaia_mar.py con --mode day --when YYYY-MM-DDTHH:MM --openclaw
- responde con el estado, la mejor ventana sugerida, el viento, las rachas, la ola, el periodo y la marea
- añade el amanecer, atardecer, fase lunar, salida y puesta de luna
- marca el cambio de marea anterior y el siguiente
- piensa en una salida prudente para una Starfisher 760 desde Zumaia

Si te pido la semana:
- ejecuta zumaia_mar.py con --mode week --days 7 --openclaw
- resume las mejores opciones para salir a pescar en los próximos 7 días
- prioriza ventanas con marea suficiente para salir del puerto, poco oleaje y viento contenido
- ten en cuenta amanecer, atardecer, fase lunar y proximidad a cambios de marea

Si te pido datos estructurados:
- añade --json
```

## Cron semanal para OpenClaw

Si OpenClaw acepta cron estándar, esta expresión sirve para lanzar el resumen semanal todos los domingos a las 18:00:

```text
0 18 * * 0
```

Comando:

```powershell
& 'C:\Users\IkerVélezdeMendizaba\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' 'C:\Users\IkerVélezdeMendizaba\OneDrive - ES72719603C\Documentos\Tiempo\zumaia_mar.py' --mode week --days 7 --openclaw
```

## Ajustes

Umbrales configurables:

- `--max-wave-m`
- `--max-wind-kn`
- `--max-gust-kn`
- `--min-exit-tide-m`

Ejemplo:

```powershell
& 'C:\Users\IkerVélezdeMendizaba\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' 'C:\Users\IkerVélezdeMendizaba\OneDrive - ES72719603C\Documentos\Tiempo\zumaia_mar.py' --mode week --days 7 --max-wave-m 1.5 --min-exit-tide-m 2.2 --openclaw
```

## Nota importante

Esto es una ayuda a la decisión. Para salir de Zumaia de verdad, manda el parte oficial de corto plazo, el estado real de la barra y tu criterio náutico.
