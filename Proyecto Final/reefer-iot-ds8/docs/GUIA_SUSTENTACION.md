# Guía de sustentación (vale el 50 % de la nota)

Duración sugerida: **12 a 15 minutos** de demo + preguntas. Cada integrante presenta una parte y **todos** deben poder explicar cualquier módulo.

---

## 0. Checklist 30 minutos antes
- [ ] Laptop cargada y con internet estable (lleva el hotspot del celular como respaldo).
- [ ] `.venv` activado y `pip install -r requirements.txt` hecho.
- [ ] `.env` con las claves de Adafruit IO probadas **ese mismo día**.
- [ ] Wokwi abierto con el proyecto guardado y la simulación probada.
- [ ] Dashboard de Adafruit IO abierto en otra pestaña.
- [ ] HiveMQ WebSocket Client abierto y suscrito a `utp/ds8/g4/reefer/#`.
- [ ] Histórico generado: `python tools/simulador_dispositivo.py --rapido --pasos 500`. Así las consultas tienen datos aunque la demo en vivo sea corta.
- [ ] `pytest -q` en verde (49 pruebas) para mostrarlo.
- [ ] **Plan B:** si Wokwi falla, `python tools/simulador_dispositivo.py` usa la misma lógica del controlador.

## 1. Guion de la demo

### Parte 1: Contexto y arquitectura (≈ 2 min) · *Integrante 1*
- "Panamá es un hub logístico: en Balboa y Manzanillo se manejan miles de contenedores refrigerados. Un banano de exportación debe viajar a 13.5 °C y una vacuna entre 2 y 8 °C. Si se rompe la cadena de frío o abren el contenedor sin autorización, se pierde la carga."
- Muestra `docs/diagramas/arquitectura.png`: **4 capas** (física ➜ borde ➜ gateway ➜ nube).
- Idea clave: **"El contenedor decide solo; la nube observa y ordena."** El control funciona sin internet (edge computing).

### Parte 2: Circuito y firmware orientado a eventos (≈ 4 min) · *Integrante 2*
- En Wokwi, recorre los componentes: **6 entradas** (DHT22, PIR, puerta, botón, potenciómetro de CO₂ y LDR) y **5 actuadores** (relé, servo, buzzer, LED RGB y LCD).
- Abre `event_bus.py` y `scheduler.py`: "Las ISR no hacen trabajo pesado; solo encolan con `micropython.schedule()`. Un único `machine.Timer` genera los tics y el lazo principal solo despacha eventos."
- **Demo en vivo:**
  1. Arranca ▶. Señala en la consola `[wifi] OK`, `[clock] NTP OK` y `[mqtt] conectado`. LED verde.
  2. Sube la temperatura del DHT22 a 18 °C ➜ el compresor se enciende (LED azul del relé) y aparece WARN amarillo. A los 30 s pasa a **CRIT excursión** con LED rojo y buzzer.
  3. Bájala a 13.5 °C ➜ el compresor se apaga por histéresis y la alarma se cierra **con su duración**.
  4. Mueve el interruptor de la puerta ➜ en ese mismo instante el compresor se apaga y aparece **APERTURA_NO_AUTORIZADA**. "Fue por interrupción; no esperó al muestreo."
  5. Cierra la puerta ➜ la alarma **sigue** (está enclavada). Presiona el botón **ACK** ➜ se libera. "Una alarma de seguridad no puede desaparecer sola: alguien tiene que verla."
  6. Gira el potenciómetro (CO₂) ➜ el servo abre la compuerta en pasos de 15°.

### Parte 3: MQTT, base de datos y resiliencia (≈ 3 min) · *Integrante 3*
- Muestra el HiveMQ WebSocket Client recibiendo `telemetry`, `event` y `status`. Explica el JSON: `seq`, `ts` en milisegundos NTP y `synced`.
- Consola del `bridge.py`: inserta cada lectura y cada evento.
- **Resiliencia en vivo:** desde el dashboard o la terminal envía `offline 30`. El Pico confirma y **corta su conexión MQTT por 30 s**: el LED se pone azul, el LCD (página MQTT) muestra `MQTT:-- OB:n` con la outbox creciendo y, mientras tanto, mueve la puerta o el potenciómetro para generar eventos. Al reconectar, la consola muestra `[outbox] reenviados N` y en la BD los datos aparecen **en orden y sin duplicados** gracias a `UNIQUE(device_id, seq)`. Verifícalo con la consulta 11 de `sql/03_consultas.sql` (mensajes que llegaron con retraso).
- Consultas:
  ```bash
  python gateway/historico.py stats
  python gateway/historico.py resumen --horas 24
  python gateway/historico.py eventos --sev CRIT
  python gateway/historico.py excursiones
  python gateway/historico.py comandos
  ```
- Abre `sql/01_schema.sql` y explica las 4 tablas y las vistas.

### Parte 4: Nube y control remoto (≈ 3 min) · *Integrante 4*
- Dashboard de Adafruit IO: gauges, gráfica y texto de alarma.
- **Control bidireccional en vivo:**
  1. Toggle "Compresor" ➜ en Wokwi se enciende el relé ➜ suena el pitido de confirmación ➜ el comando queda en la BD como `EJECUTADO` con su latencia.
  2. Slider de la compuerta a 60 ➜ el servo se mueve.
  3. Botón "profile FARMA" ➜ el LCD muestra `FARMA MANUAL/AUTO` y el setpoint pasa a 5 °C.
  4. Escribe `msg Inspeccion aduana` ➜ el mensaje aparece en el LCD.
  5. Escribe `vent abc` ➜ el dispositivo lo **rechaza** (pitido grave) y queda como `RECHAZADO`.
- Muestra `python gateway/historico.py comandos` con origen, estado y latencia.

### Cierre (≈ 30 s)
"Cumplimos los requisitos y fuimos más allá: control autónomo con histéresis y protección del compresor, alarmas enclavadas, store & forward, escritura atómica, timestamps NTP en milisegundos, idempotencia en la BD, dos nubes intercambiables y 49 pruebas automatizadas que incluyen el firmware completo simulado."

---

## 2. Preguntas probables y respuestas

**¿Por qué orientado a eventos y no un `while True` con `sleep`?**
Con `sleep` el sistema está "ciego" mientras duerme: una apertura de puerta podría tardar hasta 2 s en detectarse y el LCD se congelaría. Con IRQ + timer la reacción es inmediata, el CPU no está ocupado esperando y cada responsabilidad es un manejador independiente.

**¿Por qué no hacen todo dentro de la interrupción?**
En una ISR no se debe reservar memoria ni hacer E/S lenta (MQTT, I2C, flash): puede fallar o bloquear otras interrupciones. `micropython.schedule()` difiere el trabajo a un contexto seguro. Por eso las tuplas de los eventos se crean antes de la ISR.

**¿Qué es la histéresis y por qué la usan?**
Es una banda muerta de ±0.5 °C alrededor del setpoint. Sin ella, el compresor se encendería y apagaría cada vez que la temperatura cruza el setpoint por ruido, lo que lo daña. Además se exige un mínimo de 10 s apagado (anti ciclo corto), como en un compresor real.

**¿Qué pasa si se cae el internet?**
El control sigue funcionando localmente. Los mensajes se guardan en `outbox.jsonl` en la flash y, al reconectar, se reenvían en orden (máximo 300; si se llena se conservan los más recientes). El LED se pone azul.

**¿Qué significa "marca de tiempo atómica"?**
La hora viene de NTP (`pool.ntp.org`, servidores sincronizados con relojes atómicos). Como el RTC solo da segundos, guardamos una base `(epoch_ms, ticks_ms)` y calculamos los milisegundos con el contador del microcontrolador. Cada mensaje lleva además un `seq` que nunca se repite (incluso tras reiniciar), así el orden es inequívoco. Las duraciones se miden con tiempo monótono para que un ajuste de NTP no las altere.

**¿Cómo evitan datos duplicados?**
`UNIQUE(device_id, seq)` + `INSERT OR IGNORE`. Si la outbox reenvía algo que ya había llegado, o el broker entrega dos veces, la BD lo ignora (idempotencia).

**¿Qué es el LWT?**
*Last Will and Testament*: al conectarse, el Pico le deja al broker un mensaje de "testamento" (`online:0`). Si el Pico muere sin desconectarse, el broker lo publica y el gateway marca el dispositivo como OFFLINE.

**¿Por qué hay un gateway en la PC y no se conecta el Pico directo a la nube?**
1) El Pico guarda los datos en SQLite a través del gateway (un microcontrolador no corre SQLite). 2) El gateway hace *throttling* para respetar los límites de la nube gratis. 3) Permite cambiar de nube sin tocar el firmware (patrón Adapter). 4) Es la capa "fog" de una arquitectura IoT real.

**¿Cómo saben que un comando se ejecutó?**
Cada comando lleva un `id` de correlación. El Pico responde en `…/cmd/ack` con `ok` y un mensaje, y el gateway actualiza la fila a `EJECUTADO` o `RECHAZADO` y calcula la latencia. Si en 30 s no llega el ACK, queda `SIN_RESPUESTA`.

**¿Es seguro el broker público?**
No: cualquiera que conozca el tópico podría publicar. Lo mitigamos validando cada comando y sus rangos. En producción usaríamos HiveMQ Cloud o EMQX con usuario/clave, TLS y ACL. La conexión a Adafruit IO sí va por TLS (8883) y las claves están en `.env`, fuera de GitHub.

**¿Cómo probaron el sistema?**
49 pruebas con pytest. La más interesante corre **el firmware completo en la PC** reemplazando `machine`, `network`, `dht` y `umqtt` por simulaciones: dispara IRQs, desconecta MQTT para probar la outbox, simula fallas del DHT y reinicia para verificar que el estado se restaura.

**¿Por qué el potenciómetro es "CO₂"?**
En un reefer de banano se controla la atmósfera: la fruta respira y genera CO₂, y el exceso acelera la maduración. El potenciómetro simula un sensor analógico de CO₂ (escala lineal de 400 a 5000 ppm) y la compuerta (servo) renueva el aire en proporción.

**¿Cómo funciona la LDR para detectar brechas?**
Un contenedor cerrado está a oscuridad total. Si con la puerta cerrada se mide luz (más de 50 lux en 2 muestras seguidas, para evitar falsos positivos), hay un agujero o manipulación. El voltaje se convierte a lux con el modelo de la fotoresistencia (divisor de 10 kΩ, gamma 0.7).

**¿Qué cambiarían para producción?**
Watchdog de hardware, TLS en el dispositivo, broker privado con ACL, OTA de firmware, PostgreSQL/TimescaleDB en lugar de SQLite y un GPS para ubicar el contenedor.
