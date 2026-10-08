
from machine import Pin, time_pulse_us, PWM
from time import sleep, sleep_us

# Pines
TRIG_PIN = 16
ECHO_PIN = 17
BUZZER_PIN = 13

LED_ROJO_PIN = 5
LED_VERDE_PIN = 4
LED_AZUL_PIN = 3

# Sensor
trig = Pin(TRIG_PIN, Pin.OUT)
echo = Pin(ECHO_PIN, Pin.IN)

# Buzzer
buzzer = PWM(Pin(BUZZER_PIN))
buzzer.duty_u16(0)

# LED RGB
rojo = Pin(LED_ROJO_PIN, Pin.OUT)
verde = Pin(LED_VERDE_PIN, Pin.OUT)
azul = Pin(LED_AZUL_PIN, Pin.OUT)


def medir_distancia():
    trig.value(0)
    sleep_us(2)

    trig.value(1)
    sleep_us(10)
    trig.value(0)

    try:
        tiempo = time_pulse_us(echo, 1, 30000)
    except OSError:
        return -1

    if tiempo < 0:
        return -1

    distancia = (tiempo * 0.0343) / 2
    return distancia


def color(r, g, b):
    rojo.value(r)
    verde.value(g)
    azul.value(b)


def alarma_roja():
    color(1, 0, 0)

    for i in range(3):
        buzzer.freq(2000)
        buzzer.duty_u16(32768)
        sleep(0.1)

        buzzer.duty_u16(0)
        sleep(0.1)


def alarma_amarilla():
    color(1, 1, 0)

    buzzer.freq(1000)
    buzzer.duty_u16(32768)
    sleep(0.2)

    buzzer.duty_u16(0)


def estado_normal():
    color(0, 1, 0)
    buzzer.duty_u16(0)


print("Sistema de alarma de proximidad")
print("Verde: distancia mayor a 50 cm")
print("Amarillo: entre 20 y 50 cm")
print("Rojo: menos de 20 cm")

sleep(1)

try:
    while True:
        distancia = medir_distancia()

        if distancia == -1:
            print("No se pudo medir la distancia")
            sleep(0.5)
            continue

        print("Distancia:", round(distancia, 1), "cm", end=" - ")

        if distancia < 20:
            print("ALERTA")
            alarma_roja()

        elif distancia < 50:
            print("Advertencia")
            alarma_amarilla()

        else:
            print("Seguro")
            estado_normal()

        sleep(0.5)

except KeyboardInterrupt:
    print("\nPrograma detenido")

    color(0, 0, 0)
    buzzer.duty_u16(0)

