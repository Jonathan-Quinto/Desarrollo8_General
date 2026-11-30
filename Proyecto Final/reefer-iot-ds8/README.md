# 🚢 Reefer Monitor: Sistema IoT Ciberfísico para Contenedores Refrigerados

**Proyecto Final · Desarrollo de Software VIII · Universidad Tecnológica de Panamá**
**Escenario 3: Monitoreo Portuario y Contenedores Refrigerados (Reefer Maritime Logistics)**

| Integrante | Aporte principal |
|---|---|
| Jonathan Quinto | Firmware MicroPython (arquitectura de eventos, control, almacenamiento) |
| Isaac Vega | Gateway MQTT y base de datos SQLite |
| Eliecer Gonzalez | Plataforma en la nube y dashboard |
| Brayan Rios | Circuito en Wokwi, pruebas y documentación |

> Panamá mueve miles de contenedores refrigerados ("reefers") en Balboa, Manzanillo y Colón: banano de exportación, medicamentos y congelados. Si un reefer pierde la cadena de frío o lo abren sin autorización, se pierde la carga. Este sistema **monitorea, controla de forma autónoma y reporta a la nube** el estado de un contenedor.

---

## 1. ¿Qué hace?

- **Mide en tiempo real:** temperatura y humedad (DHT22), CO₂ (potenciómetro ADC), luz interior (LDR ADC), movimiento (PIR) y puerta (interruptor).
- **Controla solo (lazo reactivo):** termostato con histéresis sobre el **compresor (relé)**, **compuerta de ventilación (servo)** proporcional al CO₂ y la humedad, y protección anti ciclo corto.
- **Detecta y alarma:** excursiones de temperatura, apertura no autorizada, intrusión, brecha de luz, CO₂ crítico y falla del sensor. Para eso usa **LED RGB**, **buzzer PWM** y **LCD 16x2 I2C**.
- **Está orientado a eventos:** usa interrupciones de GPIO y un timer de hardware. Un bus de eventos despacha todo, así que no hay *polling* ni `sleep()` largos.
- **Guarda los datos aunque falle la red:** bitácora en flash, *outbox* (store & forward) que reenvía en orden al reconectar, estado persistente con escritura atómica y número de secuencia que nunca se repite.
- **Pone hora atómica a cada mensaje:** hora NTP con precisión de milisegundos, número de secuencia y bandera `synced`.
- **Usa MQTT** (HiveMQ) con *Last Will* (online/offline) y reconexión con *backoff*.
- **Guarda todo en una base de datos:** SQLite con lecturas, eventos y comandos (con latencia del ACK), vistas y consultas históricas.
- **Tiene dashboard en la nube:** Adafruit IO, o ThingSpeak como alternativa, con **control remoto bidireccional**: botones y slider ➜ Pico W ➜ ACK.

## 2. Arquitectura

![Arquitectura](docs/diagramas/arquitectura.png)

Hay 4 capas: **física** (Wokwi) ➜ **borde** (Pico W) ➜ **gateway/fog** (PC con Python) ➜ **nube**. El detalle está en [`docs/ARQUITECTURA.md`](docs/ARQUITECTURA.md) y el flujo de datos en [`docs/diagramas/flujo_datos.png`](docs/diagramas/flujo_datos.png).

## 3. Estructura del repositorio

```
reefer-iot-ds8/
├── firmware/                 # MicroPython para Raspberry Pi Pico W (pegar en Wokwi)
│   ├── main.py               # punto de entrada
│   ├── app.py                # aplicación: cablea eventos, sensores, actuadores y red
│   ├── config.py             # pines, WiFi, MQTT, umbrales, perfiles de carga
│   ├── event_bus.py          # bus de eventos seguro para IRQ (micropython.schedule)
│   ├── scheduler.py          # temporizadores asíncronos con machine.Timer
│   ├── sensors.py            # DHT22, ADC (CO2, LDR), entradas con IRQ + antirrebote
│   ├── actuators.py          # relé, servo, buzzer, LED RGB, LCD
│   ├── controller.py         # reglas de control autónomo (lógica pura, testeable)
│   ├── protocol.py           # gramática de comandos remotos
│   ├── storage.py            # bitácora, outbox y estado atómico en flash
│   ├── net.py                # WiFi + MQTT (LWT, backoff)
│   ├── timeutil.py           # NTP + timestamps en ms + tiempo monótono
│   ├── lcd_i2c.py            # driver HD44780/PCF8574
│   ├── umqtt_simple.py       # cliente MQTT de respaldo
│   └── diagram.json          # circuito de Wokwi
├── gateway/                  # Python 3 en la PC
│   ├── bridge.py             # MQTT -> SQLite -> Nube y Nube -> comandos
│   ├── db.py                 # acceso a datos SQLite
│   ├── historico.py          # consultas históricas por terminal
│   ├── enviar_comando.py     # envía un comando y espera su ACK
│   ├── settings.py           # lee el .env
│   └── cloud/                # adaptadores: adafruit_io.py, thingspeak.py
├── sql/                      # 01_schema.sql, 02_vistas.sql, 03_consultas.sql
├── tools/simulador_dispositivo.py   # contenedor virtual (plan B / datos de prueba)
├── tests/                    # 49 pruebas con pytest (incluye el firmware con mocks)
├── docs/                     # arquitectura, nube, guía de sustentación, diagramas
├── requirements.txt
└── .env.example
```

## 4. Puesta en marcha

### 4.1 Simulación en Wokwi (Pico W)
1. Entra a <https://wokwi.com> ➜ **New Project** ➜ **Raspberry Pi Pico W** ➜ plantilla **MicroPython**.
2. Reemplaza el contenido de `diagram.json` con el de [`firmware/diagram.json`](firmware/diagram.json). Si la plantilla trae otro valor en `"env"` (versión de MicroPython), deja el de la plantilla.
3. Crea cada archivo `.py` de `firmware/` en Wokwi (botón ▾ junto a las pestañas ➜ *New file* o *Upload file*) y pega su contenido. Todos van en la raíz del proyecto.
4. (Opcional) En `firmware/config.py`, cambia `DEVICE_ID` o `MQTT_BASE` si otro grupo usa el mismo broker público.
5. Pulsa ▶. En la consola deberías ver `[wifi] OK`, `[clock] NTP OK` y `[mqtt] conectado`.
6. Guarda el proyecto y descárgalo con **⋮ ➜ Download project (zip)**. Ese zip va en `wokwi/` como entregable.

**Interactuar en la simulación:**
| Acción en Wokwi | Qué pasa |
|---|---|
| Clic en el DHT22 ➜ subir la temperatura a 20 °C | Compresor ON. A los 30 s, alarma CRIT de **excursión** |
| Mover el interruptor de la puerta | Compresor OFF y alarma **APERTURA_NO_AUTORIZADA** (si está sellado) |
| Clic en el PIR | Alarma **INTRUSION** (enclavada) |
| Subir los lux de la LDR (puerta cerrada) | Alarma **BRECHA_LUZ** |
| Girar el potenciómetro | Sube el CO₂ y el servo abre la compuerta |
| Botón verde **ACK** | Silencia el buzzer y libera las alarmas enclavadas ya resueltas |

> Si la puerta aparece "abierta" con el interruptor en la posición que consideras cerrada, cambia `DOOR_OPEN_LEVEL` a `0` en `config.py`.

### 4.2 Gateway + base de datos + nube (PC)
```bash
python -m venv .venv
.venv\Scripts\activate          # Windows  (Linux/Mac: source .venv/bin/activate)
pip install -r requirements.txt
copy .env.example .env          # y completa AIO_USERNAME / AIO_KEY
python gateway/bridge.py        # deja esta terminal abierta
```
La base `data/reefer.db` se crea sola con el esquema de `sql/`. La configuración de Adafruit IO (feeds y dashboard) está paso a paso en [`docs/CONFIG_NUBE.md`](docs/CONFIG_NUBE.md).

### 4.3 Comandos y consultas
```bash
python gateway/enviar_comando.py "comp on"          # compresor manual
python gateway/enviar_comando.py "profile FARMA"    # perfil farmacéutico 2-8 °C
python gateway/enviar_comando.py --ayuda-comandos

python gateway/historico.py stats
python gateway/historico.py ultimas -n 15
python gateway/historico.py resumen --horas 24
python gateway/historico.py eventos --sev CRIT
python gateway/historico.py alarmas
python gateway/historico.py comandos
python gateway/historico.py exportar lecturas --csv lecturas.csv
```

### 4.4 Sin Wokwi (plan B / generar histórico)
```bash
python tools/simulador_dispositivo.py --rapido --pasos 500   # 500 lecturas de histórico en segundos
python tools/simulador_dispositivo.py                        # contenedor virtual en tiempo real
```

### 4.5 Pruebas
```bash
pytest -q        # 49 pruebas: controlador, protocolo, firmware completo con mocks, BD y bridge
```

## 5. Tópicos MQTT

Prefijo: `utp/ds8/g4/reefer/<DEVICE_ID>`

| Tópico | Dirección | Contenido |
|---|---|---|
| `…/telemetry` | Pico ➜ nube | JSON con sensores, actuadores, modo, alarmas, `seq`, `ts`, `iso` |
| `…/event` | Pico ➜ nube | `ALARM_ON/OFF`, `ACTUADOR`, `PUERTA`, `SELLO`, `ACK`, `SISTEMA` |
| `…/status` | Pico ➜ nube | `{"online":1}` retenido; el LWT publica `{"online":0}` |
| `…/cmd` | nube ➜ Pico | texto (`comp on`) o JSON (`{"id":"…","raw":"vent 45"}`) |
| `…/cmd/ack` | Pico ➜ nube | `{"id","cmd","ok","msg"}` |

## 6. Comandos remotos

| Comando | Efecto |
|---|---|
| `comp on` / `comp off` | Compresor manual (pasa a modo MANUAL) |
| `vent 0..90` | Compuerta manual en grados |
| `mode auto` / `mode manual` | Modo de control |
| `profile BANANO` / `FARMA` / `CONGELADO` | Perfil de carga (13.5 °C / 5 °C / −18 °C) |
| `sp <°C>` | Setpoint personalizado |
| `seal on` / `seal off` | Sellar o abrir el contenedor (activa o desactiva las alarmas de seguridad) |
| `ack` | Reconocer alarmas |
| `interval <s>` | Periodo de telemetría (2 a 60 s) |
| `status` | Publicar el estado inmediatamente |
| `msg <texto>` | Mostrar un mensaje en el LCD por 10 s |
| `offline <s>` | Simular un corte de red de 5 a 120 s (demo de la outbox) |
| `reboot` | Reiniciar el Pico W |

También se aceptan alias en español: `compresor`, `compuerta`, `perfil`, `sellar`, `reconocer`…

## 7. Conexiones (Pico W)

| Componente | Pin(es) | Tipo |
|---|---|---|
| DHT22 (temp/humedad) | GP15 | Digital 1-wire |
| PIR (movimiento) | GP16 | Entrada + IRQ |
| Interruptor (puerta) | GP14 (pull-up) | Entrada + IRQ |
| Pulsador ACK | GP13 (pull-up) | Entrada + IRQ |
| Potenciómetro (CO₂) | GP26 / ADC0 | Analógica |
| Módulo LDR (luz) | GP27 / ADC1 | Analógica |
| LCD 16x2 I2C (0x27) | GP4 SDA, GP5 SCL | I2C0 |
| Servo (compuerta) | GP18 | PWM 50 Hz |
| Relé (compresor) + LED azul | GP19 | Digital |
| Buzzer | GP20 | PWM |
| LED RGB (cátodo común) | GP10 R, GP11 G, GP12 B (220 Ω) | PWM |

## 8. Cumplimiento de requisitos

| Requisito del enunciado | Dónde se cumple |
|---|---|
| ≥ 3 sensores diferentes | DHT22, PIR, LDR, potenciómetro, interruptor y pulsador (`sensors.py`) |
| ≥ 3 actuadores diferentes | Relé, servo, buzzer PWM, LED RGB y LCD I2C (`actuators.py`) |
| Python modular y orientado a eventos | 14 módulos, `EventBus` + IRQ + `machine.Timer` (`event_bus.py`, `scheduler.py`) |
| Manejo de GPIO con librerías apropiadas | `machine.Pin/ADC/PWM/I2C/Timer`, `dht`, `network` |
| Lectura en tiempo real / control de actuadores | `app.py` y `controller.py` (reglas R1 a R10) |
| Cliente MQTT en el dispositivo (HiveMQ) | `net.py` (LWT, reconexión, suscripción a comandos) |
| BD con timestamp, eventos, comandos e históricos | `sql/`, `gateway/db.py`, `gateway/historico.py` |
| Plataforma en la nube + dashboard + comandos | Adafruit IO o ThingSpeak (`gateway/cloud/`, `docs/CONFIG_NUBE.md`) |
| Almacenamiento local resiliente + timestamps atómicos | `storage.py` (outbox, escritura atómica) y `timeutil.py` (NTP en ms) |
| README, requirements, SQL, diagramas, capturas, zip | Este archivo, `requirements.txt`, `sql/`, `docs/diagramas/`, `docs/capturas/`, `wokwi/` |

## 9. Documentación
- [`docs/ARQUITECTURA.md`](docs/ARQUITECTURA.md): capas, diseño orientado a eventos, reglas de control, resiliencia, modelo de datos.
- [`docs/CONFIG_NUBE.md`](docs/CONFIG_NUBE.md): configuración de Adafruit IO (y ThingSpeak como alternativa).
- [`docs/GUIA_SUSTENTACION.md`](docs/GUIA_SUSTENTACION.md): guion de la demo y preguntas probables.
- [`CONTRIBUTING.md`](CONTRIBUTING.md): flujo de trabajo del grupo con Git (ramas y Pull Requests).
