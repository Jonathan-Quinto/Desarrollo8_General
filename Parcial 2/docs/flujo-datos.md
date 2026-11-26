# Diagrama de flujo de datos

Así funciona el ciclo principal de `wokwi/main.py`. Cada vuelta espera 3 s (en el simulador queda en ~6 s porque cada guardado en Supabase por HTTPS tarda unos segundos).

![Diagrama de flujo de datos](flujo-datos.png)

```mermaid
flowchart TD
    INICIO(["Inicio del ESP32"]) --> CONF["Conectar WiFi, HiveMQ y Adafruit IO<br/>publicar estado"]
    CONF --> EVINI[("eventos: sistema<br/>'Inicio del dispositivo'")]
    EVINI --> LOOP

    LOOP["Nueva vuelta"] --> CHK["check_msg() en HiveMQ y Adafruit IO"]
    CHK --> HAY{"¿Llegó un comando?"}

    %% Camino de los comandos
    HAY -- "Sí" --> CMD["recibir_comando() / recibir_adafruit()<br/>(se descarta el eco de Adafruit IO)"]
    CMD --> APL["aplicar_comando()"]
    APL --> TIPO{"¿Qué trae?"}
    TIPO -- "bomba, ventilador, lampara,<br/>alarma o ventana" --> MAN["Pasa a modo manual"]
    TIPO -- "modo" --> MODO["Cambia a auto / manual"]
    TIPO -- "umbrales" --> UMB["Actualiza umbrales"]
    MAN --> ACT1["actualizar_actuadores()"]
    MODO --> ACT1
    UMB --> ACT1
    ACT1 --> PUB1["Publica estado en HiveMQ (retenido)<br/>y sincroniza feeds de Adafruit IO"]
    PUB1 --> EVCMD[("eventos: comando<br/>origen dashboard o adafruit")]
    EVCMD --> LEER

    HAY -- "No" --> LEER["leer_sensores()<br/>DHT22, suelo, luz"]

    %% Camino de las lecturas
    LEER --> AUTO{"¿Modo auto?"}
    AUTO -- "Sí" --> REG["control_automatico()<br/>suelo &lt; 35 % → bomba<br/>luz &lt; 30 % → lámpara<br/>temp &gt; 30 °C → ventilador + ventana 90°<br/>temp &gt; 38 °C → alarma"]
    AUTO -- "No" --> ACT2
    REG --> ACT2["actualizar_actuadores()"]
    ACT2 --> ALR{"¿Apareció o se resolvió<br/>una alerta?"}
    ALR -- "Sí" --> EVALR[("eventos: alerta")]
    ALR -- "No" --> PUB2
    EVALR --> PUB2["Publica datos en HiveMQ (.../datos)<br/>sincroniza estado en Adafruit IO"]
    PUB2 --> AIO{"¿Pasaron 7 vueltas (~21 s)?"}
    AIO -- "Sí" --> AIOS["Publica sensores en Adafruit IO"]
    AIO -- "No" --> GUAR
    AIOS --> GUAR[("lecturas: sensores, actuadores y modo<br/>con fecha (creado_en)")]
    GUAR --> ESP["Espera 3 s"]
    ESP --> LOOP
```

Si se cae la conexión con HiveMQ o con Adafruit IO, el ESP32 espera 2 s y se vuelve a conectar. Si faltan las credenciales en `secretos.py`, esa parte (Adafruit IO o Supabase) simplemente se omite.
