# Parcial 2 - Desarrollo de Software VIII
## Invernadero Inteligente con IoT

Grupo 4

- Jonathan Quinto - 8-1007-1971
- Isaac Vega - 8-1005-768
- Eliecer Gonzalez - 8-1012-1772
- Brayan Rios - 4-763-472

Link de Wokwi: https://wokwi.com/projects/481692766749121537

### Descripción

Para este parcial escogimos el escenario 2, el del invernadero inteligente. La idea es monitorear las condiciones del cultivo y que el sistema reaccione solo cuando algo se sale de los valores normales, pero que también se pueda controlar a distancia desde una página web.

La simulación la hicimos en Wokwi con un ESP32 programado en MicroPython. Como plataforma en la nube usamos **Adafruit IO**: el ESP32 se conecta por MQTT, manda las lecturas y el estado de los actuadores, y recibe los comandos que se envían desde el dashboard de Adafruit IO (nube → dispositivo). Además, el ESP32 publica en el broker público de HiveMQ para nuestro dashboard web propio, y en cada vuelta guarda una lectura en una base de datos de Supabase (PostgreSQL) para tener el histórico. También registra ahí los comandos que recibe y las alertas.

### Componentes

Sensores:
- DHT22 para la temperatura y la humedad del aire.
- Un potenciómetro que usamos para simular el sensor de humedad del suelo.
- Un fotoresistor para medir la luz.

Actuadores:
- Relé con un LED azul que representa la bomba de riego.
- LED verde que representa el ventilador.
- LED amarillo que representa la lámpara de cultivo.
- Servo que abre y cierra la ventana.
- Buzzer como alarma.

### Conexiones

| Componente | Pin ESP32 |
|---|---|
| DHT22 (SDA) | GPIO15 |
| Potenciómetro (SIG) | GPIO34 |
| Fotoresistor (AO) | GPIO35 |
| Relé bomba (IN) | GPIO26 |
| LED ventilador | GPIO27 |
| LED lámpara | GPIO25 |
| Servo ventana | GPIO13 |
| Buzzer | GPIO14 |

### Funcionamiento

En modo automático el ESP32 revisa los sensores cada 3 segundos y hace lo siguiente:

- Si la humedad del suelo baja de 35 %, enciende la bomba.
- Si la temperatura pasa de 30 °C, prende el ventilador y abre la ventana a 90°.
- Si la temperatura pasa de 38 °C, suena la alarma.
- Si la luz baja de 30 %, prende la lámpara.

El dashboard también tiene una tarjeta de Alertas que avisa si la temperatura está alta o crítica, si el suelo está seco, si hay poca luz o si falla el DHT22.

Estos valores se pueden cambiar desde el dashboard. Cuando alguien prende o apaga un actuador a mano desde la página, el sistema se pasa a modo manual y se queda así hasta que se presione el botón Auto otra vez.

### Plataforma cloud: Adafruit IO

El ESP32 se conecta a `io.adafruit.com` (puerto 1883) con el usuario y la key de Adafruit IO, que van en `wokwi/secretos.py` (igual que las de Supabase). Usa 10 feeds:

- Sensores (ESP32 → nube, cada ~21 s): `temperatura`, `humedad`, `suelo`, `luz`.
- Control (en ambos sentidos): `modo` (AUTO/MANUAL), `bomba`, `ventilador`, `lampara`, `alarma` (ON/OFF) y `ventana` (0–90).

En el dashboard de Adafruit IO hay gauges y una gráfica con los sensores, toggles para cada actuador y un slider para la ventana. Al mover un toggle, el ESP32 recibe el comando y pasa a modo manual. La configuración paso a paso está en `nube/adafruit-io.md`.

### MQTT (dashboard web propio)

Usamos el broker `broker.hivemq.com` con estos tópicos:

- `utp/ds8/grupo4-ds8-invernadero/datos`: el ESP32 publica las lecturas y el estado de los actuadores.
- `utp/ds8/grupo4-ds8-invernadero/estado`: el ESP32 publica su estado y los umbrales actuales (mensaje retenido).
- `utp/ds8/grupo4-ds8-invernadero/cmd`: el dashboard manda los comandos, por ejemplo `{"bomba": true}`, `{"modo": "auto"}`, `{"ventana": 45}` o `{"umbrales": {"temp_max": 28}}`.

### Base de datos

Usamos Supabase, que por dentro es PostgreSQL. Todo se crea corriendo el script `nube/supabase.sql` en el SQL Editor. El ESP32 inserta por la API REST de Supabase con la key pública (`anon`), que solo puede insertar y leer, no borrar ni modificar.

Tablas:

- `lecturas`: una fila por cada lectura con la temperatura, humedad, suelo, luz, el estado de los actuadores (bomba, ventilador, lámpara, ventana, alarma), el modo y la fecha (`creado_en`). Se guarda en cada vuelta del programa (en el simulador queda más o menos cada 6 s, porque cada guardado por HTTPS tarda un poco).
- `eventos`: registro de lo que pasa en el sistema. La columna `tipo` puede ser:
  - `comando`: cuando llega un comando desde el dashboard web (`origen = dashboard`) o desde Adafruit IO (`origen = adafruit`).
  - `alerta`: cuando aparece o se resuelve una alerta (temperatura alta o crítica, suelo seco, poca luz, error del DHT22).
  - `sistema`: por ejemplo, cuando arranca el dispositivo.

  También guarda el `detalle` del evento y los `datos` en formato JSON.

Vistas para consultar los históricos:

- `historico_por_hora`: promedios de temperatura, humedad, suelo y luz por hora, la temperatura máxima y cuántas lecturas tuvieron el riego o la alarma encendidos.
- `resumen_diario`: temperatura mínima, promedio y máxima por día (hora de Panamá).
- `conteo_eventos`: cuántos eventos hay de cada tipo y origen, y cuándo fue el último.

Ejemplos de consultas:

```sql
-- Promedios por hora del ESP32
select * from historico_por_hora
where dispositivo = 'grupo4-ds8-invernadero'
order by hora desc;

-- Resumen de cada día
select * from resumen_diario order by dia desc;

-- Últimas 20 alertas
select creado_en, detalle from eventos
where tipo = 'alerta'
order by creado_en desc limit 20;

-- Comandos recibidos y de dónde vinieron
select creado_en, origen, detalle from eventos
where tipo = 'comando'
order by creado_en desc;

-- Cuántos eventos hay de cada tipo
select * from conteo_eventos;
```

El dashboard web lee las últimas 200 lecturas para la gráfica del histórico, el promedio de temperatura y cuántas lecturas tuvieron el riego encendido. En `prueba-local-bd/` dejamos un simulador en Python que guarda datos en las mismas tablas y un script (`consultas.py`) que muestra estas consultas desde la consola.

### Diagramas

En la carpeta `docs/` están los diagramas, hechos en Mermaid y también exportados como imagen:

- `docs/arquitectura.md` (`docs/arquitectura.png`): arquitectura del sistema, desde los sensores hasta el ESP32, HiveMQ, Adafruit IO, Supabase y los dos dashboards, con el camino de los comandos de la nube al dispositivo.
- `docs/flujo-datos.md` (`docs/flujo-datos.png`): flujo de datos del programa, desde la lectura de los sensores hasta el guardado en Supabase, y qué pasa cuando llega un comando.

### Configuración de la plataforma cloud

La configuración de Adafruit IO paso a paso (cuenta, key, los 10 feeds y los bloques del dashboard) está en `nube/adafruit-io.md`.

### Archivos

- `wokwi/main.py`: programa del ESP32.
- `wokwi/diagram.json`: circuito de Wokwi.
- `wokwi/proyecto-wokwi.zip`: proyecto exportado desde Wokwi.
- `wokwi/secretos.ejemplo.py`: plantilla para las credenciales de Adafruit IO y Supabase (se copia como `secretos.py`).
- `nube/supabase.sql`: script de la base de datos (tablas, permisos y vistas).
- `nube/adafruit-io.md`: cómo configurar Adafruit IO (cuenta, feeds y dashboard).
- `dashboard/index.html`: página para ver los datos y controlar el invernadero.
- `docs/`: diagramas de arquitectura y de flujo de datos.
- `prueba-local-bd/`: simulador en Python para probar la base de datos sin Wokwi (ver su README).
- `evidencias/`: capturas del circuito en Wokwi, la consola, el dashboard web, el dashboard de Adafruit IO y las tablas y consultas en Supabase.
- `requirements.txt`: librerías usadas e integrantes del grupo.

### Cómo probarlo

1. En wokwi.com crear un proyecto nuevo de ESP32 con MicroPython, copiar el `main.py` y el `diagram.json`, agregar el archivo `secretos.py` (copiado de `secretos.ejemplo.py`) con las credenciales de Adafruit IO y Supabase, y darle Play. En la consola debe salir `WiFi OK`, `MQTT OK` y `Adafruit IO OK`. Si se queda en "Conectando a WiFi", la red bloquea el WiFi de Wokwi: usar otra red (por ejemplo, los datos del celular).
2. Abrir el dashboard de Adafruit IO (ver `nube/adafruit-io.md`): deben llegar los datos y los toggles deben prender y apagar los LEDs.
3. Abrir `dashboard/index.html` en el navegador. Arriba debe decir "MQTT conectado" y empezar a mostrar los datos. Al mover los sensores en Wokwi cambian los valores, y con los botones se prenden los LEDs y se mueve el servo.
4. Para el histórico, crear un proyecto en Supabase, correr el script `nube/supabase.sql` en el SQL Editor y copiar la URL y la anon key (Settings > API). Esas dos se ponen en `wokwi/secretos.py` (`SUPABASE_URL` y `SUPABASE_KEY`) y en la sección Configuración del dashboard. Si todo está bien, en la consola de Wokwi sale `Supabase: lectura guardada` en cada vuelta y `Evento guardado: ...` cuando llega un comando o hay una alerta.

Si otro grupo usa el mismo ID del dispositivo, hay que cambiar `DEVICE_ID` en `main.py` y en la configuración del dashboard para que no se mezclen los datos.
