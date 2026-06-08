# OpenClaw - Zumaia Mar

Script principal: `C:\Users\IkerVélezdeMendizaba\OneDrive - ES72719603C\Documentos\Tiempo\zumaia_mar.py`

Runtime Python:

```powershell
C:\Users\IkerVélezdeMendizaba\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe
```

## Consulta de un dia concreto

```powershell
& 'C:\Users\IkerVélezdeMendizaba\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' 'C:\Users\IkerVélezdeMendizaba\OneDrive - ES72719603C\Documentos\Tiempo\zumaia_mar.py' --mode day --when 2026-06-11T12:00 --openclaw
```

## Resumen semanal para OpenClaw

```powershell
& 'C:\Users\IkerVélezdeMendizaba\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' 'C:\Users\IkerVélezdeMendizaba\OneDrive - ES72719603C\Documentos\Tiempo\zumaia_mar.py' --mode week --days 7 --openclaw
```

## Salida JSON

```powershell
& 'C:\Users\IkerVélezdeMendizaba\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' 'C:\Users\IkerVélezdeMendizaba\OneDrive - ES72719603C\Documentos\Tiempo\zumaia_mar.py' --mode week --days 7 --openclaw --json
```

## Prompt recomendado para OpenClaw

```text
Usa el script zumaia_mar.py en modo day o week. Si te pregunto por un dia concreto, ejecuta el modo day con --openclaw y resume si merece la pena salir con una Starfisher 760 desde Zumaia. Añade sol, luna y cambios de marea. Si te pido la semana, ejecuta el modo week --days 7 --openclaw y propon las mejores ventanas para salir a pescar priorizando seguridad de salida, cambios de marea y momentos de amanecer o atardecer.
```

## Cron semanal orientativo

Si OpenClaw acepta cron estilo estandar:

```text
0 18 * * 0
```

Eso ejecutaria el resumen semanal todos los domingos a las 18:00.

Comando a lanzar:

```powershell
& 'C:\Users\IkerVélezdeMendizaba\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' 'C:\Users\IkerVélezdeMendizaba\OneDrive - ES72719603C\Documentos\Tiempo\zumaia_mar.py' --mode week --days 7 --openclaw
```

## Nota

Los avisos oficiales de AEMET tienen mucho mas valor en corto plazo que a 5-7 dias. Para decidir salida real, conviene reconsultar la vispera o la misma manana.
