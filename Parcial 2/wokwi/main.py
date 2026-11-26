# Parcial 2 - Desarrollo de Software VIII
# Invernadero Inteligente con ESP32 y MicroPython (Wokwi)
# Grupo 4
#
# Nube: Adafruit IO (dashboard en la nube y comandos nube -> dispositivo)
# Extra: broker HiveMQ para el dashboard web propio (dashboard/index.html)

import network
import time
import json
import dht
import urequests
from machine import Pin, ADC, PWM
from umqtt.simple import MQTTClient

# ----- Configuracion -----
WIFI_SSID = "Wokwi-GUEST"
WIFI_PASS = ""

# Broker publico para el dashboard web propio
BROKER = "broker.hivemq.com"
DEVICE_ID = "grupo4-ds8-invernadero"
TOPIC_DATOS = "utp/ds8/" + DEVICE_ID + "/datos"
TOPIC_ESTADO = "utp/ds8/" + DEVICE_ID + "/estado"
TOPIC_CMD = "utp/ds8/" + DEVICE_ID + "/cmd"

# Credenciales en secretos.py (ver secretos.ejemplo.py). Si falta alguna,
# el programa sigue funcionando sin esa parte (Adafruit IO o Supabase).
try:
    import secretos
except ImportError:
    secretos = None
AIO_USER = getattr(secretos, "AIO_USER", "")
AIO_KEY = getattr(secretos, "AIO_KEY", "")
SUPABASE_URL = getattr(secretos, "SUPABASE_URL", "")
SUPABASE_KEY = getattr(secretos, "SUPABASE_KEY", "")

AIO_BROKER = "io.adafruit.com"
AIO_PORT = 1883
# Plan gratis: maximo 10 feeds y 30 datos por minuto.
# Sensores cada ~21 s (4 feeds = ~12 datos/min) + estado solo cuando cambia,
# asi queda margen para los cambios de los actuadores.
AIO_FEEDS_SENSORES = ["temperatura", "humedad", "suelo", "luz"]
AIO_FEEDS_CONTROL = ["modo", "bomba", "ventilador", "lampara", "alarma", "ventana"]
AIO_CADA_VUELTAS = 7  # 7 vueltas x 3 s = 21 s

# Supabase: guarda una lectura en cada vuelta (cada linea "Datos").
# Cada guardado por HTTPS tarda unos segundos en el simulador, asi que el
# ciclo real queda en ~6 s. Subir este numero si se quiere un ciclo mas rapido.
SUPABASE_CADA_VUELTAS = 1

# ----- Pines -----
sensor = dht.DHT22(Pin(15))
suelo_adc = ADC(Pin(34))
suelo_adc.atten(ADC.ATTN_11DB)
luz_adc = ADC(Pin(35))
luz_adc.atten(ADC.ATTN_11DB)

bomba = Pin(26, Pin.OUT)
ventilador = Pin(27, Pin.OUT)
lampara = Pin(25, Pin.OUT)
servo = PWM(Pin(13), freq=50)
buzzer = PWM(Pin(14))
buzzer.duty_u16(0)

# ----- Variables -----
estado = {
    "modo": "auto",
    "bomba": False,
    "ventilador": False,
    "lampara": False,
    "ventana": 0,
    "alarma": False
}

umbrales = {
    "temp_max": 30,
    "temp_alarma": 38,
    "suelo_min": 35,
    "luz_min": 30
}

# Ultimo valor enviado a cada feed de Adafruit IO (para no repetir envios).
aio_ultimo = {}
# Adafruit IO le reenvia al ESP32 todo lo que publica en los feeds a los que
# esta suscrito (el "eco"). Aqui se anota cada valor enviado y se descarta
# un eco por cada envio, aunque lleguen tarde o en otro orden.
aio_ecos = {}


def mover_servo(grados):
    # 0 grados = 1638, 180 grados = 8192
    duty = int(1638 + grados * (8192 - 1638) / 180)
    servo.duty_u16(duty)


def actualizar_actuadores():
    bomba.value(estado["bomba"])
    ventilador.value(estado["ventilador"])
    lampara.value(estado["lampara"])
    mover_servo(estado["ventana"])
    if estado["alarma"]:
        buzzer.freq(1500)
        buzzer.duty_u16(20000)
    else:
        buzzer.duty_u16(0)


def leer_sensores():
    try:
        sensor.measure()
        temp = sensor.temperature()
        hum = sensor.humidity()
    except OSError:
        temp = None
        hum = None
    suelo = round(suelo_adc.read() * 100 / 4095)
    luz = round(100 - luz_adc.read() * 100 / 4095)  # mas luz = menos voltaje
    return {"temperatura": temp, "humedad": hum, "suelo": suelo, "luz": luz}


def control_automatico(datos):
    if estado["modo"] != "auto":
        return
    estado["bomba"] = datos["suelo"] < umbrales["suelo_min"]
    estado["lampara"] = datos["luz"] < umbrales["luz_min"]
    temp = datos["temperatura"]
    if temp is not None:
        if temp > umbrales["temp_max"]:
            estado["ventilador"] = True
            estado["ventana"] = 90
        else:
            estado["ventilador"] = False
            estado["ventana"] = 0
        estado["alarma"] = temp > umbrales["temp_alarma"]


def conectar_wifi():
    wifi = network.WLAN(network.STA_IF)
    wifi.active(True)
    wifi.connect(WIFI_SSID, WIFI_PASS)
    print("Conectando a WiFi", end="")
    while not wifi.isconnected():
        print(".", end="")
        time.sleep(0.3)
    print("\nWiFi OK")


def publicar_estado():
    mensaje = json.dumps({"estado": estado, "umbrales": umbrales})
    cliente.publish(TOPIC_ESTADO, mensaje, retain=True)


def aplicar_comando(cmd):
    # Aplica un comando venga de donde venga (HiveMQ o Adafruit IO).
    # Ejemplos: {"modo": "auto"}  {"bomba": true}  {"ventana": 45}
    #           {"umbrales": {"temp_max": 28}}
    if "modo" in cmd:
        estado["modo"] = cmd["modo"]

    if "umbrales" in cmd:
        for nombre in cmd["umbrales"]:
            if nombre in umbrales:
                umbrales[nombre] = float(cmd["umbrales"][nombre])

    # Si se manda a prender o apagar algo, pasa a modo manual
    for nombre in ["bomba", "ventilador", "lampara", "alarma"]:
        if nombre in cmd:
            estado["modo"] = "manual"
            estado[nombre] = bool(cmd[nombre])

    if "ventana" in cmd:
        estado["modo"] = "manual"
        estado["ventana"] = int(cmd["ventana"])

    actualizar_actuadores()
    publicar_estado()
    sincronizar_adafruit()


def recibir_comando(topic, msg):
    # Comandos del dashboard web propio (HiveMQ), en JSON
    print("Comando:", msg)
    try:
        cmd = json.loads(msg)
    except ValueError:
        print("Comando invalido")
        return
    aplicar_comando(cmd)
    registrar_evento("comando", "dashboard", json.dumps(cmd), cmd)


def conectar_mqtt():
    c = MQTTClient(DEVICE_ID + str(time.ticks_ms()), BROKER, keepalive=60)
    c.set_callback(recibir_comando)
    c.connect()
    c.subscribe(TOPIC_CMD)
    print("MQTT OK")
    return c


# ----- Adafruit IO -----

def aio_topic(feed):
    return AIO_USER + "/feeds/" + feed


def aio_publicar(feed, valor):
    # Publica en un feed de Adafruit IO y recuerda el valor enviado
    if cliente_aio is None:
        return
    texto = str(valor)
    try:
        cliente_aio.publish(aio_topic(feed), texto)
        aio_ultimo[feed] = texto
        if feed in AIO_FEEDS_CONTROL:
            ecos = aio_ecos.setdefault(feed, [])
            ecos.append(texto)
            if len(ecos) > 10:
                ecos.pop(0)  # por si algun eco nunca llega
    except OSError as e:
        print("Error Adafruit IO:", e)


def valor_control(feed):
    # Convierte el estado actual al texto que usan los bloques del dashboard
    if feed == "modo":
        return "AUTO" if estado["modo"] == "auto" else "MANUAL"
    if feed == "ventana":
        return str(estado["ventana"])
    return "ON" if estado[feed] else "OFF"


def sincronizar_adafruit():
    # Envia el estado de los actuadores solo cuando cambia (ahorra datos)
    for feed in AIO_FEEDS_CONTROL:
        valor = valor_control(feed)
        if aio_ultimo.get(feed) != valor:
            aio_publicar(feed, valor)


def publicar_sensores_adafruit(datos):
    for feed in AIO_FEEDS_SENSORES:
        if datos[feed] is not None:
            aio_publicar(feed, datos[feed])


def recibir_adafruit(topic, msg):
    # Comandos desde el dashboard de Adafruit IO (toggles y slider)
    feed = topic.decode().split("/")[-1]
    valor = msg.decode().strip()
    pendientes = aio_ecos.get(feed, [])
    if valor in pendientes:
        pendientes.remove(valor)
        return  # es el eco de algo que publico el propio ESP32
    print("Comando Adafruit IO:", feed, "=", valor)

    cmd = {}
    if feed == "modo":
        cmd["modo"] = "auto" if valor.upper() == "AUTO" else "manual"
    elif feed in ["bomba", "ventilador", "lampara", "alarma"]:
        cmd[feed] = valor.upper() in ["ON", "1", "TRUE"]
    elif feed == "ventana":
        try:
            cmd["ventana"] = max(0, min(90, int(float(valor))))
        except ValueError:
            print("Valor de ventana invalido")
            return
    else:
        return
    aio_ultimo[feed] = valor
    aplicar_comando(cmd)
    registrar_evento("comando", "adafruit", feed + " = " + valor, cmd)


def conectar_adafruit():
    if AIO_USER == "" or AIO_KEY == "":
        print("Adafruit IO: sin credenciales (secretos.py), se omite")
        return None
    try:
        c = MQTTClient(DEVICE_ID + "-aio", AIO_BROKER, port=AIO_PORT,
                       user=AIO_USER, password=AIO_KEY, keepalive=60)
        c.set_callback(recibir_adafruit)
        c.connect()
        for feed in AIO_FEEDS_CONTROL:
            c.subscribe(aio_topic(feed))
        print("Adafruit IO OK")
        return c
    except Exception as e:
        # OSError = problema de red; MQTTException 5 = usuario o key incorrectos
        print("Adafruit IO: no se pudo conectar", e)
        if "5" == str(e):
            print("Adafruit IO: revisa AIO_USER y AIO_KEY en secretos.py")
        return None


# ----- Supabase (base de datos) -----

def supabase_insertar(tabla, fila):
    # Inserta una fila en una tabla de Supabase por su API REST
    if SUPABASE_URL == "" or SUPABASE_KEY == "":
        return False
    headers = {
        "apikey": SUPABASE_KEY,
        "Authorization": "Bearer " + SUPABASE_KEY,
        "Content-Type": "application/json"
    }
    try:
        r = urequests.post(SUPABASE_URL + "/rest/v1/" + tabla,
                           data=json.dumps(fila), headers=headers)
        ok = r.status_code == 201
        if not ok:
            print("Supabase", tabla, "error:", r.status_code)
        r.close()
        return ok
    except Exception as e:
        print("Error Supabase:", e)
        return False


def registrar_evento(tipo, origen, detalle, datos=None):
    # Guarda un evento en la tabla "eventos": comando, alerta o sistema
    if supabase_insertar("eventos", {"dispositivo": DEVICE_ID, "tipo": tipo,
                                     "origen": origen, "detalle": detalle,
                                     "datos": datos}):
        print("Evento guardado:", tipo, "-", detalle)


def alertas_de(datos):
    # Devuelve las alertas activas segun los umbrales
    a = []
    temp = datos["temperatura"]
    if temp is None:
        a.append("Error leyendo el DHT22")
    elif temp > umbrales["temp_alarma"]:
        a.append("Temperatura critica")
    elif temp > umbrales["temp_max"]:
        a.append("Temperatura alta")
    if datos["suelo"] < umbrales["suelo_min"]:
        a.append("Suelo seco")
    if datos["luz"] < umbrales["luz_min"]:
        a.append("Poca luz")
    return a


def revisar_alertas(datos):
    # Registra cuando una alerta aparece o se resuelve (no en cada lectura)
    global alertas_previas
    actuales = alertas_de(datos)
    for a in actuales:
        if a not in alertas_previas:
            registrar_evento("alerta", "auto", a, datos)
    for a in alertas_previas:
        if a not in actuales:
            registrar_evento("alerta", "auto", a + " (resuelta)", datos)
    alertas_previas = actuales


def guardar_supabase(datos):
    fila = {
        "dispositivo": DEVICE_ID,
        "temperatura": datos["temperatura"],
        "humedad": datos["humedad"],
        "suelo": datos["suelo"],
        "luz": datos["luz"],
        "bomba": estado["bomba"],
        "ventilador": estado["ventilador"],
        "lampara": estado["lampara"],
        "ventana": estado["ventana"],
        "alarma": estado["alarma"],
        "modo": estado["modo"]
    }
    if supabase_insertar("lecturas", fila):
        print("Supabase: lectura guardada")


# ----- Programa principal -----
cliente_aio = None
actualizar_actuadores()
conectar_wifi()
cliente = conectar_mqtt()
publicar_estado()
cliente_aio = conectar_adafruit()
sincronizar_adafruit()
alertas_previas = []
if SUPABASE_URL == "" or SUPABASE_KEY == "":
    print("Supabase: sin credenciales (secretos.py), se omite")
else:
    registrar_evento("sistema", "esp32", "Inicio del dispositivo")

contador = 0
vueltas_aio = 0

while True:
    # revisa si llego algun comando del dashboard web
    try:
        cliente.check_msg()
    except OSError:
        print("Se perdio MQTT, reconectando...")
        time.sleep(2)
        cliente = conectar_mqtt()

    # revisa si llego algun comando de Adafruit IO
    if cliente_aio is not None:
        try:
            cliente_aio.check_msg()
        except Exception:
            print("Se perdio Adafruit IO, reconectando...")
            time.sleep(2)
            cliente_aio = conectar_adafruit()

    datos = leer_sensores()
    control_automatico(datos)
    actualizar_actuadores()
    revisar_alertas(datos)

    datos["modo"] = estado["modo"]
    datos["bomba"] = estado["bomba"]
    datos["ventilador"] = estado["ventilador"]
    datos["lampara"] = estado["lampara"]
    datos["ventana"] = estado["ventana"]
    datos["alarma"] = estado["alarma"]

    mensaje = json.dumps(datos)
    print("Datos:", mensaje)
    cliente.publish(TOPIC_DATOS, mensaje)

    # Adafruit IO: estado si cambio, sensores cada ~21 s
    sincronizar_adafruit()
    vueltas_aio = vueltas_aio + 1
    if vueltas_aio >= AIO_CADA_VUELTAS:
        publicar_sensores_adafruit(datos)
        vueltas_aio = 0

    # cada SUPABASE_CADA_VUELTAS vueltas guarda una lectura en Supabase
    contador = contador + 1
    if contador >= SUPABASE_CADA_VUELTAS:
        guardar_supabase(datos)
        contador = 0

    time.sleep(3)
