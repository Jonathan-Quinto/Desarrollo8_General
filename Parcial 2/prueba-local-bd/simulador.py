"""Simulador local del invernadero (sin Wokwi) para probar la base de datos.

Genera lecturas de sensores parecidas a las del ESP32, aplica la misma lógica
de control automático que wokwi/main.py y guarda en Supabase:
  - una fila en `lecturas` por ciclo
  - una fila en `eventos` cuando aparece o desaparece una alerta,
    cuando cambia un actuador y al iniciar/terminar (tipo "sistema")

Uso:
    python simulador.py                       # 20 ciclos, cada 3 s
    python simulador.py --ciclos 50 --intervalo 1
    python simulador.py --dispositivo grupo4-ds8-invernadero
"""

import argparse
import random
import time

import requests

from config import SUPABASE_URL, HEADERS

UMBRALES = {"temp_max": 30, "temp_alarma": 38, "suelo_min": 35, "luz_min": 30}


def insertar(tabla, fila):
    """Inserta una fila en una tabla de Supabase. Devuelve True si salió bien."""
    r = requests.post(f"{SUPABASE_URL}/rest/v1/{tabla}", json=fila, headers=HEADERS, timeout=10)
    if r.status_code != 201:
        print(f"  ERROR {tabla}: HTTP {r.status_code} {r.text[:200]}")
        return False
    return True


def registrar_evento(dispositivo, tipo, origen, detalle, datos=None):
    """Guarda un evento (comando, alerta o sistema) y lo muestra en pantalla."""
    print(f"  [{tipo}] {detalle}")
    insertar("eventos", {"dispositivo": dispositivo, "tipo": tipo, "origen": origen,
                         "detalle": detalle, "datos": datos})


def siguiente_lectura(previa):
    """Simula sensores con cambios graduales (con picos ocasionales de calor)."""
    temp = previa["temperatura"] + random.uniform(-1.5, 1.8)
    if random.random() < 0.08:
        temp += random.uniform(5, 9)  # golpe de calor
    return {
        "temperatura": round(max(15, min(45, temp)), 1),
        "humedad": round(max(30, min(95, previa["humedad"] + random.uniform(-3, 3))), 1),
        "suelo": int(max(0, min(100, previa["suelo"] + random.uniform(-6, 4)))),
        "luz": int(max(0, min(100, previa["luz"] + random.uniform(-12, 10)))),
    }


def control_automatico(d):
    """Misma lógica que control_automatico() de wokwi/main.py."""
    caliente = d["temperatura"] > UMBRALES["temp_max"]
    return {
        "bomba": d["suelo"] < UMBRALES["suelo_min"],
        "lampara": d["luz"] < UMBRALES["luz_min"],
        "ventilador": caliente,
        "ventana": 90 if caliente else 0,
        "alarma": d["temperatura"] > UMBRALES["temp_alarma"],
    }


def alertas_de(d):
    """Devuelve el conjunto de alertas activas para una lectura."""
    a = set()
    if d["temperatura"] > UMBRALES["temp_alarma"]:
        a.add("Temperatura crítica")
    elif d["temperatura"] > UMBRALES["temp_max"]:
        a.add("Temperatura alta")
    if d["suelo"] < UMBRALES["suelo_min"]:
        a.add("Suelo seco")
    if d["luz"] < UMBRALES["luz_min"]:
        a.add("Poca luz")
    return a


def main():
    p = argparse.ArgumentParser(description="Simulador local del invernadero -> Supabase")
    p.add_argument("--ciclos", type=int, default=20)
    p.add_argument("--intervalo", type=float, default=3.0, help="segundos entre lecturas")
    p.add_argument("--dispositivo", default="simulador-local")
    args = p.parse_args()

    disp = args.dispositivo
    lectura = {"temperatura": 27.0, "humedad": 60.0, "suelo": 45, "luz": 60}
    estado_prev, alertas_prev = None, set()

    registrar_evento(disp, "sistema", "simulador", f"Inicio de simulación ({args.ciclos} ciclos)")
    try:
        for i in range(1, args.ciclos + 1):
            lectura = siguiente_lectura(lectura)
            estado = control_automatico(lectura)
            fila = {"dispositivo": disp, **lectura, **estado, "modo": "auto"}
            ok = insertar("lecturas", fila)
            print(f"{i:3}/{args.ciclos} {'OK ' if ok else 'ERR'} T={lectura['temperatura']}°C "
                  f"suelo={lectura['suelo']}% luz={lectura['luz']}% "
                  f"bomba={estado['bomba']} vent={estado['ventilador']} alarma={estado['alarma']}")

            # Eventos: cambios de actuadores hechos por el control automático
            if estado_prev is not None:
                for k in ["bomba", "ventilador", "lampara", "alarma"]:
                    if estado[k] != estado_prev[k]:
                        registrar_evento(disp, "comando", "auto",
                                         f"{k} {'ENCENDIDO' if estado[k] else 'APAGADO'}",
                                         {k: estado[k], "lectura": lectura})
            # Eventos: alertas que aparecen o se resuelven
            nuevas = alertas_de(lectura)
            for a in sorted(nuevas - alertas_prev):
                registrar_evento(disp, "alerta", "auto", a, lectura)
            for a in sorted(alertas_prev - nuevas):
                registrar_evento(disp, "alerta", "auto", f"{a} (resuelta)", lectura)

            estado_prev, alertas_prev = estado, nuevas
            if i < args.ciclos:
                time.sleep(args.intervalo)
    except KeyboardInterrupt:
        print("\nDetenido por el usuario.")
    registrar_evento(disp, "sistema", "simulador", "Fin de simulación")


if __name__ == "__main__":
    main()
