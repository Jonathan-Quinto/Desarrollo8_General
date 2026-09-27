"""
Sistema de Parqueo Inteligente - Centro Comercial
Desarrollo de Software 8

Ejecutar:
    python main.py          -> menú interactivo
    python main.py --demo   -> simulación automática de ejemplo (sin preguntas)
"""

import sys
from datetime import datetime

from parqueo.config import (
    CAPACIDAD_MAXIMA,
    HORA_APERTURA,
    MAX_CICLOS,
    TARIFA_MINIMA,
    TARIFA_POR_HORA,
)
from parqueo.estacionamiento import Estacionamiento
from parqueo.simulador import ciclo_aleatorio, ejecutar_ciclo
from parqueo.validaciones import (
    EntradaInvalidaError,
    validar_entero_no_negativo,
    validar_placa,
)

LINEA = "=" * 60
ICONO_ESTADO = {"disponible": "🟢", "medio ocupado": "🟡", "lleno": "🔴"}


# ---------------------------------------------------------------------- #
# Utilidades de presentación
# ---------------------------------------------------------------------- #
def fmt_hora(momento: datetime) -> str:
    return momento.strftime("%H:%M")


def fmt_evento(evento: tuple) -> str:
    placa, tipo, hora, tarifa = evento
    cobro = f"B/. {tarifa:.2f}" if tipo == "SALIDA" else "-"
    return f"{placa:<8} {tipo:<8} {fmt_hora(hora):>6}   {cobro}"


def barra_ocupacion(porcentaje: float, ancho: int = 30) -> str:
    llenos = round(porcentaje / 100 * ancho)
    return "[" + "#" * llenos + "." * (ancho - llenos) + "]"


def mostrar_estado(parqueo: Estacionamiento) -> None:
    r = parqueo.resumen()
    print(LINEA)
    print(f" Hora simulada : {fmt_hora(r['hora'])}")
    print(f" Ocupados      : {r['ocupados']} / {r['capacidad']}")
    print(f" Espacios libres: {r['libres']}")
    print(f" Ocupación     : {barra_ocupacion(r['porcentaje'])} {r['porcentaje']:.2f} %")
    print(f" Estado        : {ICONO_ESTADO[r['estado']]} {r['estado'].upper()}")
    print(f" Recaudado     : B/. {r['recaudado']:.2f}")
    print(LINEA)


def mostrar_resultado_ciclo(resultado: dict) -> None:
    for ev in resultado["salidas"]:
        print("  ← " + fmt_evento(ev))
    for ev in resultado["entradas"]:
        print("  → " + fmt_evento(ev))
    if resultado["salidas_rechazadas"]:
        print(f"  ⚠ {resultado['salidas_rechazadas']} salida(s) ignoradas: no había tantos autos dentro.")
    if resultado["entradas_rechazadas"]:
        print(f"  ⚠ {resultado['entradas_rechazadas']} auto(s) no pudieron entrar: parqueo lleno.")
    if not resultado["entradas"] and not resultado["salidas"]:
        print("  (sin movimientos en este ciclo)")


def pedir_entero(mensaje: str, nombre: str) -> int:
    """Repite la pregunta hasta que el usuario ingrese un entero >= 0 (req. 7)."""
    while True:
        try:
            return validar_entero_no_negativo(input(mensaje), nombre)
        except EntradaInvalidaError as e:
            print(f"  ✖ Error: {e} Intenta de nuevo.")


# ---------------------------------------------------------------------- #
# Opciones del menú
# ---------------------------------------------------------------------- #
def opcion_ciclo_manual(parqueo: Estacionamiento) -> None:
    entran = pedir_entero("¿Cuántos autos ENTRAN en este ciclo? ", "número de autos que entran")
    salen = pedir_entero("¿Cuántos autos SALEN en este ciclo? ", "número de autos que salen")
    mostrar_resultado_ciclo(ejecutar_ciclo(parqueo, entran, salen))
    mostrar_estado(parqueo)


def opcion_ciclo_aleatorio(parqueo: Estacionamiento) -> None:
    mostrar_resultado_ciclo(ciclo_aleatorio(parqueo))
    mostrar_estado(parqueo)


def opcion_varios_ciclos(parqueo: Estacionamiento) -> None:
    while True:
        n = pedir_entero(f"¿Cuántos ciclos aleatorios deseas simular? (1-{MAX_CICLOS}) ", "número de ciclos")
        if 1 <= n <= MAX_CICLOS:
            break
        print(f"  ✖ Error: el número de ciclos debe estar entre 1 y {MAX_CICLOS}.")
    for i in range(1, n + 1):
        print(f"\n--- Ciclo {i} ---")
        mostrar_resultado_ciclo(ciclo_aleatorio(parqueo))
    mostrar_estado(parqueo)


def opcion_entrada_manual(parqueo: Estacionamiento) -> None:
    try:
        ev = parqueo.registrar_entrada(input("Placa del auto que entra (ej. AB1234): "))
        print("  ✔ Entrada registrada: " + fmt_evento(ev))
    except EntradaInvalidaError as e:
        print(f"  ✖ Error: {e}")


def opcion_salida_manual(parqueo: Estacionamiento) -> None:
    try:
        ev = parqueo.registrar_salida(input("Placa del auto que sale: "))
        print("  ✔ Salida registrada: " + fmt_evento(ev))
    except EntradaInvalidaError as e:
        print(f"  ✖ Error: {e}")


def opcion_autos_dentro(parqueo: Estacionamiento) -> None:
    if not parqueo.autos_dentro:
        print("  No hay autos dentro del parqueo.")
        return
    print(f"  Autos dentro ({parqueo.espacios_ocupados}):")
    for i, placa in enumerate(parqueo.autos_dentro, 1):
        print(f"   {i:>3}. {placa}  (entró {fmt_hora(parqueo.hora_entrada[placa])})")


def opcion_historial(parqueo: Estacionamiento) -> None:
    try:
        placa = validar_placa(input("Placa a consultar: "))
    except EntradaInvalidaError as e:
        print(f"  ✖ Error: {e}")
        return
    eventos = parqueo.historial_de(placa)
    if not eventos:
        print(f"  El auto {placa} no tiene eventos registrados.")
        return
    print(f"  Historial de {placa}:")
    for ev in eventos:
        print("   " + fmt_evento(ev))
    total = sum(ev[3] for ev in eventos)
    print(f"   Total pagado: B/. {total:.2f}")


def opcion_todos_los_eventos(parqueo: Estacionamiento) -> None:
    if not parqueo.eventos:
        print("  Aún no hay eventos.")
        return
    print(f"  {'PLACA':<8} {'TIPO':<8} {'HORA':>6}   TARIFA")
    for ev in parqueo.eventos:
        print("  " + fmt_evento(ev))
    print(f"  Total de eventos: {len(parqueo.eventos)}")


def opcion_diccionario_historial(parqueo: Estacionamiento) -> None:
    """Muestra el diccionario completo placa -> historial (req. 11)."""
    if not parqueo.historial:
        print("  El diccionario de historial está vacío.")
        return
    for placa, eventos in parqueo.historial.items():
        movimientos = ", ".join(f"{t[1]} {fmt_hora(t[2])}" for t in eventos)
        print(f"  {placa}: {movimientos}")


MENU = {
    "1": ("Ciclo de simulación (tú indicas cuántos entran/salen)", opcion_ciclo_manual),
    "2": ("Ciclo de simulación aleatorio", opcion_ciclo_aleatorio),
    "3": ("Simular varios ciclos aleatorios", opcion_varios_ciclos),
    "4": ("Registrar entrada manual por placa", opcion_entrada_manual),
    "5": ("Registrar salida manual por placa", opcion_salida_manual),
    "6": ("Ver estado del parqueo", mostrar_estado),
    "7": ("Ver autos dentro", opcion_autos_dentro),
    "8": ("Ver historial de un auto", opcion_historial),
    "9": ("Ver todos los eventos", opcion_todos_los_eventos),
    "10": ("Ver diccionario de historial completo", opcion_diccionario_historial),
    "0": ("Salir", None),
}


def crear_parqueo() -> Estacionamiento:
    hora, minuto = map(int, HORA_APERTURA.split(":"))
    inicio = datetime.now().replace(hour=hora, minute=minuto, second=0, microsecond=0)
    return Estacionamiento(CAPACIDAD_MAXIMA, inicio)


def encabezado() -> None:
    print(LINEA)
    print("   🅿  SISTEMA DE PARQUEO INTELIGENTE - CENTRO COMERCIAL")
    print(f"   Capacidad: {CAPACIDAD_MAXIMA} | Tarifa: B/. {TARIFA_POR_HORA:.2f}/hora "
          f"(mín. B/. {TARIFA_MINIMA:.2f})")
    print(LINEA)


def menu_interactivo() -> None:
    parqueo = crear_parqueo()
    encabezado()
    mostrar_estado(parqueo)
    while True:
        print("\nMENÚ")
        for clave, (texto, _) in MENU.items():
            print(f"  {clave:>2}. {texto}")
        opcion = input("Elige una opción: ").strip()
        if opcion not in MENU:
            print("  ✖ Opción inválida. Elige un número del menú.")
            continue
        if opcion == "0":
            print("¡Hasta luego!")
            break
        print()
        MENU[opcion][1](parqueo)


def demo(max_ciclos: int = 40) -> None:
    """
    Simulación automática sin interacción, útil para mostrar el sistema rápido.
    Corre ciclos aleatorios hasta que el parqueo pase por los tres estados
    ("disponible", "medio ocupado" y "lleno") o se llegue a `max_ciclos`.
    """
    parqueo = crear_parqueo()
    encabezado()
    estados_vistos = set()
    for i in range(1, max_ciclos + 1):
        print(f"\n--- Ciclo {i} ---")
        mostrar_resultado_ciclo(ciclo_aleatorio(parqueo))
        mostrar_estado(parqueo)
        estados_vistos.add(parqueo.estado())
        if len(estados_vistos) == 3:
            break
    print(f"\nEstados observados: {', '.join(sorted(estados_vistos))}")
    print("\nAutos dentro al final:")
    opcion_autos_dentro(parqueo)


if __name__ == "__main__":
    # Evita errores con emojis/tildes en consolas de Windows
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        if "--demo" in sys.argv:
            demo()
        else:
            menu_interactivo()
    except (KeyboardInterrupt, EOFError):
        print("\nPrograma interrumpido. ¡Hasta luego!")
