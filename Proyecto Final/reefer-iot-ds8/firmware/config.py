# =============================================================================
#  config.py - Configuración central del dispositivo (Raspberry Pi Pico W)
#  Proyecto Final DS8 - Sistema IoT Ciberfísico "Reefer Monitor"
#  Escenario 3: Monitoreo Portuario y Contenedores Refrigerados
# -----------------------------------------------------------------------------
#  TODO lo que se puede "tunear" está aquí: pines, red, MQTT, umbrales y
#  perfiles de carga. Los demás módulos NO tienen números mágicos.
# =============================================================================

# ---------------------------------------------------------------- Identidad --
DEVICE_ID = "REEFER-PA-001"          # ID único del contenedor (aparece en BD y nube)
CONTAINER_LOCATION = "Puerto de Balboa - Patio B3"
FW_VERSION = "1.0.0"

# ------------------------------------------------------------------- WiFi ----
# En Wokwi la red simulada es "Wokwi-GUEST" sin contraseña (tiene internet).
WIFI_SSID = "Wokwi-GUEST"
WIFI_PASSWORD = ""
WIFI_TIMEOUT_S = 15

# ------------------------------------------------------------------- MQTT ----
# Broker público de HiveMQ (gratis, sin usuario). Puedes cambiar a EMQX:
#   "broker.emqx.io"  |  Mosquitto: "test.mosquitto.org"
MQTT_BROKER = "broker.hivemq.com"
MQTT_PORT = 1883
MQTT_USER = None
MQTT_PASSWORD = None
MQTT_KEEPALIVE = 60
# Prefijo de tópicos. Cámbialo si otro grupo usa el mismo broker público.
MQTT_BASE = "utp/ds8/g4/reefer/" + DEVICE_ID

TOPIC_TELEMETRY = MQTT_BASE + "/telemetry"   # dispositivo -> nube (periódico)
TOPIC_EVENT = MQTT_BASE + "/event"           # dispositivo -> nube (alarmas/eventos)
TOPIC_STATUS = MQTT_BASE + "/status"         # online/offline (retained + LWT)
TOPIC_CMD = MQTT_BASE + "/cmd"               # nube -> dispositivo
TOPIC_ACK = MQTT_BASE + "/cmd/ack"           # dispositivo -> nube (resultado)

# -------------------------------------------------------- Zona horaria/NTP ---
NTP_HOST = "pool.ntp.org"
UTC_OFFSET_H = -5                    # Panamá (UTC-5, sin horario de verano)

# ------------------------------------------------------------------- Pines ---
PIN_DHT = 15            # DHT22 (temperatura / humedad interior)
PIN_PIR = 16            # Sensor PIR (movimiento dentro del contenedor)  [IRQ]
PIN_DOOR = 14           # Interruptor de puerta (slide switch)            [IRQ]
PIN_BTN_ACK = 13        # Botón local "Reconocer alarma"                   [IRQ]
PIN_CO2_ADC = 26        # Potenciómetro -> simula sensor de CO2 (ADC0)
PIN_LDR_ADC = 27        # Fotoresistencia (LDR) -> luz interior (ADC1)
PIN_I2C_SDA = 4         # LCD 16x2 I2C (I2C0)
PIN_I2C_SCL = 5
PIN_SERVO = 18          # Servo: compuerta de ventilación (PWM 50 Hz)
PIN_RELAY = 19          # Relé: compresor de refrigeración
PIN_BUZZER = 20         # Buzzer piezoeléctrico (PWM)
PIN_LED_R = 10          # LED RGB (cátodo común, PWM)
PIN_LED_G = 11
PIN_LED_B = 12

# Nivel lógico que significa "puerta ABIERTA" en GP14 (entrada con pull-up).
# Si en tu simulación queda al revés, cambia a 0.
DOOR_OPEN_LEVEL = 1

LCD_I2C_ADDR = 0x27
LCD_COLS = 16
LCD_ROWS = 2

# -------------------------------------------------------------- Tiempos (ms) -
SAMPLE_MS = 2000        # lectura de sensores + lazo de control (DHT22 >= 2 s)
PUBLISH_MS = 5000       # telemetría MQTT
UI_MS = 500             # refresco LCD/LED
LCD_PAGE_MS = 3000      # rotación de páginas del LCD
NET_CHECK_MS = 10000    # supervisión WiFi/MQTT + vaciado de outbox
TICK_MS = 100           # resolución del planificador (Timer de hardware)
DEBOUNCE_MS = 60        # antirrebote para interrupciones

# --------------------------------------------------- Escalado de sensores ADC -
CO2_MIN_PPM = 400       # potenciómetro en 0%   -> 400 ppm (aire exterior)
CO2_MAX_PPM = 5000      # potenciómetro en 100% -> 5000 ppm
LDR_VCC = 3.3
LDR_GAMMA = 0.7         # parámetros del modelo de la LDR de Wokwi
LDR_RL10 = 50

# ------------------------------------------------------- Perfiles de carga ---
# setpoint (°C), tolerancia de excursión (±°C), CO2 máx (ppm), humedad máx (%)
PROFILES = {
    "BANANO":    {"sp": 13.5,  "tol": 1.5, "co2_max": 1500, "hum_max": 95},
    "FARMA":     {"sp": 5.0,   "tol": 3.0, "co2_max": 2000, "hum_max": 70},
    "CONGELADO": {"sp": -18.0, "tol": 3.0, "co2_max": 3000, "hum_max": 95},
}
DEFAULT_PROFILE = "BANANO"

# ------------------------------------------------- Parámetros del controlador -
HYSTERESIS_C = 0.5          # histéresis del termostato
COMP_MIN_OFF_S = 10         # protección anti ciclo corto del compresor
EXCURSION_GRACE_S = 30      # tiempo fuera de rango antes de alarma crítica
DOOR_MAX_OPEN_S = 60        # puerta abierta más de esto -> advertencia
LUX_BREACH = 50             # luz con puerta cerrada -> posible brecha
LUX_CONFIRM_SAMPLES = 2     # muestras consecutivas para confirmar brecha
CO2_CRITICAL_PPM = 3500     # CO2 peligroso (advertencia)
VENT_MAX_ANGLE = 90         # apertura máxima de la compuerta

# ------------------------------------------------------ Almacenamiento local -
LOG_FILE = "datalog.jsonl"      # bitácora local (rotativa)
OUTBOX_FILE = "outbox.jsonl"    # mensajes pendientes por enviar (store & forward)
STATE_FILE = "state.json"       # estado persistente (escritura atómica)
LOG_MAX_BYTES = 48 * 1024
OUTBOX_MAX_LINES = 300
OUTBOX_FLUSH_BATCH = 20
