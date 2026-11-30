# Arquitectura del sistema: Reefer Monitor

## 1. Vista general (4 capas)

![Arquitectura](diagramas/arquitectura.png)

| Capa | Tecnología | Responsabilidad |
|---|---|---|
| 1. Física | Wokwi: sensores y actuadores | Simula el contenedor reefer |
| 2. Borde (edge) | Raspberry Pi Pico W + MicroPython | Lee sensores, **decide localmente** (no depende de internet), guarda en flash y publica por MQTT |
| 3. Gateway (fog) | PC con Python 3 (`bridge.py`) | Persiste en **SQLite**, reenvía a la nube, traduce comandos de la nube a MQTT y registra ACKs |
| 4. Nube | Adafruit IO (o ThingSpeak) | Dashboard en tiempo real y origen de comandos remotos |

**¿Por qué el control vive en el Pico y no en la nube?** Porque un contenedor en un barco o en el patio del puerto puede perder la conexión. El lazo de control (compresor, compuerta, alarmas) funciona aunque no haya WiFi; la nube solo **observa y da órdenes**. A esto se le llama *edge computing* y es lo que el enunciado pide como "procesamiento distribuido".

## 2. Firmware: diseño orientado a eventos

```mermaid
flowchart LR
    T[machine.Timer 100 ms<br/>scheduler.py] -- schedule --> Q[(EventBus<br/>cola)]
    D[IRQ puerta GP14] -- schedule --> Q
    P[IRQ PIR GP16] -- schedule --> Q
    B[IRQ botón GP13] -- schedule --> Q
    M[MQTT check_msg] -- post --> Q
    Q -- dispatch --> S[_on_sample]
    Q --> G[_on_gpio]
    Q --> K[_on_button]
    Q --> U[_on_publish]
    Q --> I[_on_ui]
    Q --> N[_on_net]
    Q --> C[_on_command]
```

* **Las rutinas de interrupción (ISR) no hacen trabajo.** Solo aplican el antirrebote y llaman a `micropython.schedule()`, que encola el evento. Las tuplas de los eventos se crean **antes** de la ISR para no reservar memoria dentro de la interrupción.
* **Un solo timer de hardware** de 100 ms genera los "tics". El `Scheduler` cuenta tics y publica `tick.sample` (2 s), `tick.publish` (5 s, configurable en caliente), `tick.ui` (0.5 s) y `tick.net` (10 s).
* **El lazo principal** solo hace `bus.dispatch()` + `net.poll()` (sin bloquear) + `sleep_ms(10)`.
* La puerta y el PIR **re-evalúan las reglas de inmediato**: la alarma no espera al siguiente muestreo.
* El buzzer usa un timer `ONE_SHOT` para los pitidos cortos (confirmación de comando) sin bloquear.

### Módulos y responsabilidad única
| Módulo | Responsabilidad |
|---|---|
| `config.py` | Todos los parámetros (sin números mágicos en el resto del código) |
| `event_bus.py` | Patrón publicar/suscribir seguro para interrupciones |
| `scheduler.py` | Temporizadores periódicos asíncronos |
| `sensors.py` | Abstracción de sensores; DHT22 con tolerancia a fallas |
| `actuators.py` | Abstracción de actuadores; LCD sin parpadeo |
| `controller.py` | **Lógica pura** de control y alarmas (probada con pytest) |
| `protocol.py` | Gramática de comandos (la comparten el firmware, el gateway y el simulador) |
| `storage.py` | Persistencia resiliente en flash |
| `net.py` | WiFi + MQTT con LWT y backoff exponencial |
| `timeutil.py` | NTP, timestamp en ms y tiempo monótono |
| `app.py` | Composición: une todo y define los manejadores de eventos |

## 3. Reglas de control autónomo (`controller.py`)

| # | Regla | Actuador / salida |
|---|---|---|
| R1 | Termostato: ON si T > SP + 0.5 °C, OFF si T < SP − 0.5 °C (histéresis) | Relé (compresor) |
| R2 | Anti ciclo corto: mínimo 10 s apagado antes de volver a encender | Relé |
| R3 | Puerta abierta ➜ compresor OFF y compuerta cerrada | Relé, servo |
| R4 | Compuerta proporcional al CO₂ (30° a 90° entre CO₂máx y 2×CO₂máx); humedad alta ➜ ≥ 45° | Servo |
| R5 | T fuera de SP ± tolerancia ➜ WARN; si dura > 30 s ➜ **CRIT excursión** | LED, buzzer, LCD |
| R6 | Puerta abierta con contenedor **sellado** ➜ CRIT (enclavada) | LED, buzzer, LCD |
| R7 | Movimiento con contenedor sellado ➜ CRIT intrusión (enclavada) | LED, buzzer, LCD |
| R8 | Luz > 50 lux con puerta cerrada (2 muestras seguidas) ➜ CRIT brecha (enclavada) | LED, buzzer, LCD |
| R9 | CO₂ > 3500 ppm ➜ WARN · puerta abierta > 60 s ➜ WARN | LED |
| R10 | DHT22 sin lectura 3 veces ➜ WARN y se mantiene el último estado seguro | LED |

**Perfiles de carga:** BANANO 13.5 ± 1.5 °C (exportación panameña), FARMA 5 ± 3 °C (cadena de frío de 2 a 8 °C) y CONGELADO −18 ± 3 °C.

**Alarmas enclavadas:** las de seguridad no se borran solas cuando la condición desaparece; un operador debe **reconocerlas** con el botón físico o el comando `ack`. El reconocimiento también silencia el buzzer de alarmas críticas que aún siguen activas.

**Semáforo LED:** verde = OK · azul = sin MQTT · amarillo = WARN · rojo intermitente + buzzer = CRIT.

## 4. Resiliencia y tiempo

| Problema | Solución |
|---|---|
| Se cae el WiFi o el broker | Los mensajes van a `outbox.jsonl` en flash y se reenvían **en orden** al reconectar (store & forward) |
| La outbox se llena | Compactación: se conservan los más recientes (80 %) |
| Se va la luz mientras se guarda | `state.json` se escribe en `.tmp` y luego se renombra (escritura **atómica**) |
| Reinicio del Pico | Se restaura perfil, setpoint, sello, modo e intervalo; `seq` salta 20 para no repetirse nunca |
| Mensajes duplicados | La BD tiene `UNIQUE(device_id, seq)` con `INSERT OR IGNORE` (idempotencia) |
| El dispositivo muere sin avisar | El **LWT** del broker publica `{"online":0}` en `…/status` |
| El broker rechaza la reconexión | **Backoff exponencial** de 2 s a 60 s |
| Hora | NTP (relojes atómicos) ➜ base `(epoch_ms, ticks_ms)` ➜ timestamps con **milisegundos**. Si no hay NTP, `synced=0` y el gateway usa su propia hora |
| Duraciones | Se miden con tiempo **monótono** (no salta si NTP corrige la hora) |

## 5. Secuencias

### Telemetría
```mermaid
sequenceDiagram
    participant Pico as Pico W
    participant Broker as HiveMQ
    participant GW as bridge.py
    participant DB as SQLite
    participant AIO as Adafruit IO
    Pico->>Pico: tick.publish -> telemetría (seq, ts NTP)
    alt MQTT conectado
        Pico->>Broker: PUBLISH .../telemetry
    else sin conexión
        Pico->>Pico: outbox.jsonl (flash)
    end
    Broker->>GW: mensaje
    GW->>DB: INSERT OR IGNORE lecturas
    GW->>AIO: feeds (cada 20 s)
```

### Comando desde la nube
```mermaid
sequenceDiagram
    participant User as Operador
    participant AIO as Adafruit IO
    participant GW as bridge.py
    participant DB as SQLite
    participant Pico as Pico W
    User->>AIO: botón "comp on"
    AIO->>GW: feed reefer-comando
    GW->>DB: INSERT comandos (ENVIADO, id c-…)
    GW->>Pico: .../cmd {"id","raw":"comp on"}
    Pico->>Pico: protocol.parse -> controller -> relé
    Pico->>GW: .../cmd/ack {"id","ok":true}
    GW->>DB: UPDATE EJECUTADO + latencia_ms
```

## 6. Modelo de datos

```mermaid
erDiagram
    dispositivos ||--o{ lecturas : genera
    dispositivos ||--o{ eventos : genera
    dispositivos ||--o{ comandos : recibe
    dispositivos { TEXT device_id PK
                   TEXT ubicacion
                   TEXT firmware
                   INT online }
    lecturas { INT id PK
               TEXT device_id FK
               INT seq "UNIQUE con device_id"
               INT ts_dispositivo "epoch ms"
               REAL temperatura
               REAL humedad
               INT co2_ppm
               REAL luz_lux
               INT compresor
               INT compuerta_grados
               TEXT nivel_alarma }
    eventos { INT id PK
              TEXT device_id FK
              INT seq
              INT ts_dispositivo
              TEXT tipo
              TEXT codigo
              TEXT severidad
              TEXT datos "JSON" }
    comandos { INT id PK
               TEXT cmd_id "correlacion"
               TEXT origen
               TEXT texto_original
               TEXT estado
               INT latencia_ms }
```

Vistas (`sql/02_vistas.sql`): `v_ultima_lectura`, `v_resumen_horario`, `v_alarmas_abiertas`, `v_excursiones`, `v_comandos` y `v_estadistica_eventos`. Las consultas de ejemplo están en `sql/03_consultas.sql`.

## 7. Seguridad (y sus límites)
* La conexión **gateway ➜ Adafruit IO va cifrada con TLS (8883)**, y la clave AIO vive solo en `.env` (está en `.gitignore`).
* El broker público HiveMQ **no tiene autenticación**, así que cualquiera que conozca el tópico podría enviar comandos. En producción se usaría HiveMQ Cloud o EMQX con usuario/clave + TLS y ACL por tópico. El firmware ya soporta `MQTT_USER` y `MQTT_PASSWORD`.
* Todos los comandos se validan (`protocol.py`) y tienen rangos (setpoint de −30 a 30 °C, compuerta de 0 a 90°, intervalo de 2 a 60 s). Un comando inválido se responde con `ok:false` y queda registrado como `RECHAZADO`.

## 8. Pruebas
`pytest -q` ejecuta 49 pruebas:
* `test_controller.py`: cada regla R1 a R10.
* `test_protocol.py`: parser de comandos (válidos e inválidos).
* `test_firmware_sim.py`: **el firmware completo** corriendo en la PC con *mocks* de `machine`, `network`, `dht` y `umqtt`. Prueba IRQs, alarmas, botón ACK, comandos, outbox, falla del DHT y restauración tras un reinicio.
* `test_gateway.py`: idempotencia, vistas, ciclo de comandos con latencia y enrutamiento del bridge.
