# Prueba local de la base de datos (sin Wokwi)

Simula el invernadero desde la consola y guarda los datos en Supabase (proyecto `invernadero-ds8`). Sirve para probar la base de datos sin depender del WiFi de Wokwi.

## Requisitos

- Python 3
- `pip install -r requirements.txt`
- El archivo `.env` con `SUPABASE_URL` y `SUPABASE_KEY`. Se crea copiando `env.ejemplo` y poniendo la URL y la anon key del proyecto:

  ```
  copy env.ejemplo .env
  ```

## Uso

```
python simulador.py                    # 20 lecturas, una cada 3 s
python simulador.py --ciclos 50 --intervalo 1
python consultas.py                    # ver los históricos
```

- `simulador.py`: genera lecturas parecidas a las del ESP32, aplica el mismo control automático que `wokwi/main.py` y guarda:
  - una fila en `lecturas` por ciclo;
  - una fila en `eventos` cuando un actuador cambia (tipo `comando`), cuando aparece o se resuelve una alerta (tipo `alerta`), y al iniciar y terminar (tipo `sistema`).
- `consultas.py`: muestra las últimas lecturas, los promedios por hora, el resumen diario, el conteo de eventos y los últimos eventos.

Por defecto usa el dispositivo `simulador-local`, para no mezclarse con los datos del ESP32 (`grupo4-ds8-invernadero`). Para cambiarlo, usa `--dispositivo`.

## Tablas y vistas en Supabase

| Objeto | Qué guarda |
|---|---|
| `lecturas` | Sensores, actuadores y modo, con fecha y hora (`creado_en`) |
| `eventos` | Comandos, alertas y eventos del sistema, con fecha y hora |
| `historico_por_hora` | Promedios y máximos por hora |
| `resumen_diario` | Mínimo, promedio y máximo por día |
| `conteo_eventos` | Cuántos eventos hay de cada tipo y origen |

El script completo está en `../nube/supabase.sql`. La key pública (`anon`) solo puede insertar y leer: no puede borrar ni modificar.
