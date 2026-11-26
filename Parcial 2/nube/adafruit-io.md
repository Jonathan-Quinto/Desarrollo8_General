# Configuración de Adafruit IO (plataforma cloud)

Adafruit IO es la plataforma en la nube del proyecto. El ESP32 se conecta por MQTT a `io.adafruit.com`. Desde ahí:

- Envía las lecturas de los sensores (dispositivo → nube).
- Envía el estado de los actuadores cuando cambia.
- Recibe los comandos del dashboard de Adafruit IO (nube → dispositivo).

El dashboard web propio (`dashboard/index.html`, por HiveMQ) sigue funcionando igual. Es un extra que además permite cambiar los umbrales.

## 1. Crear la cuenta y copiar la key

1. Entrar a https://io.adafruit.com y crear una cuenta gratis.
2. Hacer clic en el ícono de la **llave amarilla** ("Your Adafruit IO Key").
3. Copiar el **Username** y la **Active Key**.

## 2. Poner las credenciales en el proyecto

1. Copiar `wokwi/secretos.ejemplo.py` como `wokwi/secretos.py`.
2. Poner ahí `AIO_USER` y `AIO_KEY`.
3. En Wokwi: en la flecha junto a las pestañas de archivos → **New file** → `secretos.py`, y pegar el contenido.

`secretos.py` está en `.gitignore`, así que no se sube a GitHub. Si el proyecto de Wokwi queda público con la key adentro, después de presentar hay que regenerarla en Adafruit IO (botón "Regenerate Key").

Si `secretos.py` no existe, el programa funciona igual pero sin Adafruit IO. La consola muestra `Adafruit IO: sin credenciales`.

## 3. Feeds (10, el máximo del plan gratis)

Se crean solos la primera vez que el ESP32 publica. Si se prefiere, se pueden crear a mano en **Feeds → New Feed** con estos nombres exactos:

| Feed | Dirección | Valores |
|---|---|---|
| `temperatura` | ESP32 → nube | °C (cada ~21 s) |
| `humedad` | ESP32 → nube | % (cada ~21 s) |
| `suelo` | ESP32 → nube | % (cada ~21 s) |
| `luz` | ESP32 → nube | % (cada ~21 s) |
| `modo` | ambos | `AUTO` / `MANUAL` |
| `bomba` | ambos | `ON` / `OFF` |
| `ventilador` | ambos | `ON` / `OFF` |
| `lampara` | ambos | `ON` / `OFF` |
| `alarma` | ambos | `ON` / `OFF` |
| `ventana` | ambos | 0 a 90 (grados) |

Límite del plan gratis: 30 datos por minuto. El código manda los sensores cada ~21 s (~12 datos/min) y el estado solo cuando cambia, para no pasarse.

## 4. Dashboard

**Dashboards → New Dashboard** ("Invernadero Inteligente") y agregar estos bloques con el botón **+** (Create New Block):

| Bloque | Feed | Configuración |
|---|---|---|
| Gauge | `temperatura` | mín 0, máx 50 |
| Gauge | `humedad` | mín 0, máx 100 |
| Gauge | `suelo` | mín 0, máx 100 |
| Gauge | `luz` | mín 0, máx 100 |
| Line Chart | `temperatura`, `humedad`, `suelo`, `luz` | histórico de la última hora o del último día |
| Toggle | `modo` | Button On Text `AUTO`, Button Off Text `MANUAL` |
| Toggle | `bomba` | On `ON`, Off `OFF` (valores por defecto) |
| Toggle | `ventilador` | On `ON`, Off `OFF` |
| Toggle | `lampara` | On `ON`, Off `OFF` |
| Toggle | `alarma` | On `ON`, Off `OFF` |
| Slider | `ventana` | mín 0, máx 90, paso 5 |

## 5. Cómo funciona en el código (`wokwi/main.py`)

- `conectar_adafruit()`: se conecta a `io.adafruit.com:1883`, con usuario = `AIO_USER` y contraseña = `AIO_KEY`. Se suscribe a los 6 feeds de control (`usuario/feeds/<feed>`).
- `publicar_sensores_adafruit()`: cada 7 vueltas (~21 s) publica los 4 sensores.
- `sincronizar_adafruit()`: publica el estado de los actuadores solo si cambió.
- `recibir_adafruit()`: cuando se mueve un toggle o el slider en el dashboard, convierte el valor en un comando y llama a `aplicar_comando()`. Es la misma función que usa el dashboard web, así que mover cualquier actuador pasa el sistema a modo manual. Con el toggle `modo` en `AUTO` vuelve al automático.
- Para no confundir su propio mensaje con un comando, el ESP32 recuerda el último valor que envió a cada feed (`aio_ultimo`) e ignora el "eco".

## 6. Cómo probarlo

1. Darle Play en Wokwi. En la consola debe salir `WiFi OK`, `MQTT OK` y `Adafruit IO OK`.
2. En el dashboard de Adafruit IO, los gauges y la gráfica se actualizan cada ~21 s.
3. Mover el toggle `bomba`: en la consola sale `Comando Adafruit IO: bomba = ON` y el LED azul cambia. El toggle `modo` pasa a `MANUAL`.
4. Poner `modo` en `AUTO`: el sistema vuelve a controlar solo.
5. Mover el slider `ventana`: el servo se mueve.

Nota: si la consola se queda en `Conectando a WiFi...` y Wokwi muestra "Connection to IoT Gateway failed", la red bloquea el WiFi de Wokwi. Hay que usar otra red (por ejemplo, los datos del celular).
