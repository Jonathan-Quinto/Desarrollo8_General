# Laboratorio #3 Raspberry – Sistema de alarma de proximidad

**Estudiante:** Jonathan Quinto
**Plataforma:** Raspberry Pi Pico (MicroPython) simulada en Wokwi

## Descripción
Sistema que mide la distancia con un sensor ultrasónico HC-SR04 y alerta según la cercanía:

| Zona        | Distancia   | LED RGB  | Buzzer                     |
|-------------|-------------|----------|----------------------------|
| Seguro      | > 50 cm     | Verde    | Apagado                    |
| Advertencia | 20 – 50 cm  | Amarillo | 1 pitido, 1000 Hz          |
| Crítica     | < 20 cm     | Rojo     | 3 pitidos rápidos, 2000 Hz |

## Conexiones
| Componente           | Pin componente | Pin Pico      |
|----------------------|----------------|---------------|
| HC-SR04              | VCC            | VBUS (5V)     |
| HC-SR04              | TRIG           | GP16          |
| HC-SR04              | ECHO           | GP17          |
| HC-SR04              | GND            | GND           |
| Buzzer               | + (2)          | GP13 (PWM)    |
| Buzzer               | − (1)          | GND           |
| LED RGB (cátodo común) | R / G / B    | GP5 / GP4 / GP3 |
| LED RGB              | COM            | GND           |

## Cómo ejecutarlo en Wokwi
1. Crear un proyecto nuevo en wokwi.com → Raspberry Pi Pico → MicroPython.
2. Reemplazar `main.py` y `diagram.json` con los de esta carpeta.
3. Darle Play, hacer clic sobre el HC-SR04 y mover el deslizador de distancia
   para probar las tres zonas (verde, amarillo, rojo).
