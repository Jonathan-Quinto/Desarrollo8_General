# Arquitectura del sistema IoT

El ESP32 (simulado en Wokwi) lee los sensores, controla los actuadores y se comunica con tres servicios en la nube:

- **Adafruit IO** (plataforma cloud): por MQTT (`io.adafruit.com:1883`) manda los sensores y el estado de los actuadores, y recibe los comandos de su dashboard.
- **HiveMQ** (broker público `broker.hivemq.com`): por MQTT manda los datos a nuestro dashboard web y recibe sus comandos.
- **Supabase** (PostgreSQL): por HTTPS (API REST) guarda las lecturas y los eventos.

![Diagrama de arquitectura](arquitectura.png)

```mermaid
flowchart LR
    subgraph Sensores
        DHT["DHT22<br/>temperatura y humedad<br/>GPIO15"]
        POT["Potenciómetro<br/>humedad del suelo<br/>GPIO34"]
        LDR["Fotoresistor<br/>luz<br/>GPIO35"]
    end

    ESP["ESP32 + MicroPython<br/>wokwi/main.py<br/>control automático por umbrales"]

    subgraph Actuadores
        BOM["Relé + LED azul<br/>bomba · GPIO26"]
        VEN["LED verde<br/>ventilador · GPIO27"]
        LAM["LED amarillo<br/>lámpara · GPIO25"]
        SER["Servo<br/>ventana · GPIO13"]
        BUZ["Buzzer<br/>alarma · GPIO14"]
    end

    subgraph Nube
        AIO["Adafruit IO<br/>io.adafruit.com:1883<br/>10 feeds"]
        HMQ["HiveMQ<br/>broker.hivemq.com<br/>utp/ds8/grupo4-ds8-invernadero/*"]
        SB[("Supabase / PostgreSQL<br/>tablas lecturas y eventos<br/>vistas de históricos")]
    end

    DASHAIO["Dashboard de Adafruit IO<br/>gauges, gráfica, toggles, slider"]
    DASHWEB["Dashboard web propio<br/>dashboard/index.html"]

    DHT --> ESP
    POT --> ESP
    LDR --> ESP
    ESP --> BOM
    ESP --> VEN
    ESP --> LAM
    ESP --> SER
    ESP --> BUZ

    ESP -- "MQTT: sensores cada ~21 s<br/>y estado cuando cambia" --> AIO
    ESP -- "MQTT: datos y estado" --> HMQ
    ESP -- "HTTPS REST: insert" --> SB

    AIO --> DASHAIO
    HMQ -- "WebSocket MQTT" --> DASHWEB
    SB -- "REST: últimas 200 lecturas" --> DASHWEB

    DASHAIO -. "comandos: modo, bomba, ventilador,<br/>lampara, alarma, ventana" .-> AIO
    AIO -. "MQTT: feeds de control" .-> ESP
    DASHWEB -. "comandos JSON y umbrales" .-> HMQ
    HMQ -. "MQTT: tópico cmd" .-> ESP
```

Las flechas punteadas son el camino de los comandos (nube → dispositivo). Cualquier comando de un actuador pasa el sistema a modo manual; con `modo = auto` vuelve al control automático.

## Tópicos y feeds

| Canal | Dirección | Contenido |
|---|---|---|
| HiveMQ `.../datos` | ESP32 → dashboard web | Lecturas y estado de los actuadores (cada vuelta) |
| HiveMQ `.../estado` | ESP32 → dashboard web | Estado y umbrales (mensaje retenido) |
| HiveMQ `.../cmd` | dashboard web → ESP32 | `{"bomba": true}`, `{"modo": "auto"}`, `{"ventana": 45}`, `{"umbrales": {...}}` |
| Adafruit IO `temperatura`, `humedad`, `suelo`, `luz` | ESP32 → nube | Sensores cada ~21 s |
| Adafruit IO `modo`, `bomba`, `ventilador`, `lampara`, `alarma`, `ventana` | ambos | Estado de los actuadores y comandos |
| Supabase `lecturas` | ESP32 → BD | Una fila por lectura |
| Supabase `eventos` | ESP32 → BD | Comandos, alertas y eventos del sistema |
