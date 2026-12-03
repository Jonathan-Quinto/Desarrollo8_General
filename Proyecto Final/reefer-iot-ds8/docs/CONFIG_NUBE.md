# Configuración de la plataforma en la nube

El sistema soporta **Adafruit IO** (recomendado por su control bidireccional con botones y sliders) y **ThingSpeak** (alternativa que el enunciado recomienda). Se elige con `CLOUD_PROVIDER` en el archivo `.env`. El firmware **no cambia**: solo cambia el adaptador del gateway (patrón Adapter).

---

## A. Adafruit IO (opción principal)

### 1. Cuenta y clave
1. Crea una cuenta gratis en <https://io.adafruit.com>.
2. Haz clic en el ícono de **llave (My Key)** y copia el *Username* y la *Active Key*.
3. En el `.env`:
   ```
   CLOUD_PROVIDER=adafruit
   AIO_USERNAME=tu_usuario
   AIO_KEY=aio_xxxxxxxx
   AIO_FEED_PREFIX=reefer
   ```

### 2. Feeds (9 de los 10 gratis)
Ve a **Feeds ➜ New Feed** y crea, como mínimo, los dos de control. Los de datos se crean solos cuando el bridge publica por primera vez, pero puedes crearlos tú para ordenarlos en un grupo:

| Feed (key) | Dirección | Contenido |
|---|---|---|
| `reefer-temperatura` | ➜ nube | °C |
| `reefer-humedad` | ➜ nube | % |
| `reefer-co2` | ➜ nube | ppm |
| `reefer-luz` | ➜ nube | lux |
| `reefer-compresor` | ➜ nube | 0/1 |
| `reefer-compuerta` | ➜ nube | grados |
| `reefer-alarma` | ➜ nube | texto: `OK`, `CRIT: INTRUSION`… |
| **`reefer-comando`** | nube ➜ | texto del comando (`comp on`, `ack`…) |
| **`reefer-compuerta-ctl`** | nube ➜ | número 0..90 del slider |

> El *key* del feed debe ser exactamente ese (Adafruit lo genera en minúsculas a partir del nombre).

### 3. Dashboard sugerido
**Dashboards ➜ New Dashboard ➜ "Reefer Monitor - Puerto de Balboa"**, y agrega estos bloques con el ⚙️ ➜ *Create New Block*:

| Bloque | Feed | Configuración |
|---|---|---|
| Gauge | reefer-temperatura | min −25, max 35, etiqueta °C |
| Line Chart | reefer-temperatura + reefer-humedad | ventana de 1 hora |
| Gauge | reefer-co2 | min 400, max 5000 |
| Indicator | reefer-compresor | condición `= 1` ➜ verde ("Compresor ON") |
| Gauge | reefer-compuerta | min 0, max 90 |
| Text | reefer-alarma | tamaño grande |
| **Toggle** | reefer-comando | ON value: `comp on` · OFF value: `comp off` |
| **Slider** | reefer-compuerta-ctl | min 0, max 90, step 15 |
| **Momentary Button** | reefer-comando | Press value: `ack` · título "Reconocer alarma" |
| **Momentary Button** ×3 | reefer-comando | `profile BANANO` · `profile FARMA` · `profile CONGELADO` |
| **Momentary Button** | reefer-comando | `mode auto` · título "Volver a AUTO" |
| Text (entrada) | reefer-comando | para escribir cualquier comando (`msg Inspeccion aduana`) |
| Stream | reefer-comando + reefer-alarma | historial visible en la demo |

### 4. Límites del plan gratis
30 datos por minuto. El bridge agrupa y envía cada `CLOUD_INTERVAL_S=20` s: 7 valores × 3 por minuto = 21 datos/min. Si Adafruit avisa de *throttle*, el aviso aparece en la consola del bridge (tópico `<usuario>/throttle`).

### 5. Verificación
```bash
python gateway/bridge.py
# Debe mostrar: "conectado a Adafruit IO como <usuario>"
# y cada 20 s: "-> Adafruit IO: T=13.5 H=85.0 CO2=... alarma=OK"
```
Pulsa el toggle del compresor en el dashboard. En la consola deben aparecer `COMANDO … desde adafruit: comp on` y luego `ACK comp ['on'] -> EJECUTADO`. En Wokwi se enciende el LED azul del relé.

### 6. Replicarlo en tu propia cuenta (paso a paso)
Probado el 02/12/2026 con la cuenta de Jonathan. Cada compañero puede repetirlo en la suya:

1. **Revisa el cupo del plan gratis** (10 feeds, 5 dashboards). Este proyecto usa **9 feeds** y **1 dashboard**. Si tienes feeds viejos (p. ej. del Parcial 2), bórralos o el feed 10/11 fallará:
   ```bash
   curl -H "X-AIO-Key: TU_KEY" https://io.adafruit.com/api/v2/TU_USUARIO/feeds      # lista feeds
   curl -H "X-AIO-Key: TU_KEY" https://io.adafruit.com/api/v2/TU_USUARIO/dashboards # lista dashboards
   ```
2. **`.env`**: copia `.env.example` a `.env` y pon `CLOUD_PROVIDER=adafruit`, `AIO_USERNAME`, `AIO_KEY` y `AIO_FEED_PREFIX=reefer`. No subas el `.env` (ya está en `.gitignore`).
3. **Feeds**: crea los 9 de la tabla del punto 2. Por la API, uno por uno:
   ```bash
   curl -X POST -H "X-AIO-Key: TU_KEY" -H "Content-Type: application/json" \
        -d '{"feed":{"name":"reefer-comando"}}' https://io.adafruit.com/api/v2/TU_USUARIO/feeds
   ```
   (repite con `reefer-compuerta-ctl`, `reefer-temperatura`, `reefer-humedad`, `reefer-co2`, `reefer-luz`, `reefer-compresor`, `reefer-compuerta`, `reefer-alarma`). Si te saltas los de datos, el bridge los crea solo al publicar.
4. **Dashboard**: créalo desde la web con los bloques de la tabla del punto 3. Lo importante es el **valor** que manda cada control, porque es lo que entiende `firmware/protocol.py`:
   | Control | Feed | Valor exacto |
   |---|---|---|
   | Toggle compresor | `reefer-comando` | ON = `comp on`, OFF = `comp off` |
   | Slider compuerta | `reefer-compuerta-ctl` | número 0..90 (el gateway lo convierte en `vent <n>`) |
   | Botón ACK | `reefer-comando` | `ack` |
   | Botón volver a AUTO | `reefer-comando` | `mode auto` |
   | Stream "Eventos" | `reefer-alarma` + `reefer-comando` | solo lectura |
5. **Levanta el sistema**: `python gateway/bridge.py` y, si no tienes Wokwi abierto, `python tools/simulador_dispositivo.py --dev REEFER-PA-001` (los comandos de la nube van al `DEVICE_ID` del `.env`; con el `-SIM` por defecto no los recibiría). El log debe decir `conectado a Adafruit IO como <usuario>` y cada 20 s `-> Adafruit IO: ...`.
6. **Prueba los controles** (desde el dashboard o por la API):
   ```bash
   curl -X POST -H "X-AIO-Key: TU_KEY" -H "Content-Type: application/json" \
        -d '{"value":"comp off"}' https://io.adafruit.com/api/v2/TU_USUARIO/feeds/reefer-comando/data
   ```
   Cada comando debe salir en el log como `ACK ... -> EJECUTADO` y en SQLite:
   ```bash
   python -c "import sqlite3;[print(r) for r in sqlite3.connect('data/reefer.db').execute('select texto_original,estado,respuesta from comandos order by id desc limit 5')]"
   ```
7. **Al terminar manda `mode auto`**: cualquier `comp`/`vent` desde la nube deja el equipo en MANUAL.

---

## B. ThingSpeak (alternativa)

### 1. Canal
1. Crea una cuenta en <https://thingspeak.com> ➜ **Channels ➜ New Channel**.
2. Activa los 8 campos con estos nombres:

| Campo | Nombre |
|---|---|
| Field 1 | Temperatura (°C) |
| Field 2 | Humedad (%) |
| Field 3 | CO2 (ppm) |
| Field 4 | Luz (lux) |
| Field 5 | Compresor (0/1) |
| Field 6 | Compuerta (°) |
| Field 7 | Nivel de alarma (0 OK, 1 WARN, 2 CRIT) |
| Field 8 | Puerta (0/1) |

3. Copia la **Write API Key** (pestaña *API Keys*).
4. En **Private View** agrega widgets: *Gauge* (field1), *Lamp Indicator* (field5) y *Numeric Display* (field7). El campo `status` muestra el texto de las alarmas.

### 2. TalkBack (comandos nube ➜ dispositivo)
1. **Apps ➜ TalkBack ➜ New TalkBack**, nombre "Reefer comandos". Guarda el **TalkBack ID** y la **API Key**.
2. Agrega comandos con *Add a new command* (Command String: `comp on`, `ack`, `profile FARMA`…) o desde la terminal:
   ```bash
   curl -X POST https://api.thingspeak.com/talkbacks/<ID>/commands.json \
        -d "api_key=<TALKBACK_KEY>" -d "command_string=comp on"
   ```
3. El bridge consulta la cola cada `TS_TALKBACK_POLL_S` segundos, ejecuta el siguiente comando y lo registra en SQLite con origen `thingspeak`.

### 3. `.env`
```
CLOUD_PROVIDER=thingspeak
TS_WRITE_KEY=XXXXXXXXXXXXXXXX
TS_TALKBACK_ID=12345
TS_TALKBACK_KEY=YYYYYYYYYYYYYYYY
CLOUD_INTERVAL_S=20        # el plan gratis exige >= 15 s entre updates
```

---

## C. Broker MQTT (HiveMQ)
* El dispositivo y el gateway usan `broker.hivemq.com:1883` (público, sin registro).
* Para **ver los mensajes en vivo** durante la sustentación, abre <https://www.hivemq.com/demos/websocket-client/>, conéctate y suscríbete a `utp/ds8/g4/reefer/#`. Desde ahí también se puede publicar un comando en `utp/ds8/g4/reefer/REEFER-PA-001/cmd` con el texto `msg Hola profe`.
* Si el broker público falla el día de la presentación, puedes cambiar a `broker.emqx.io` en `firmware/config.py` y en el `.env` (mismo puerto 1883).
