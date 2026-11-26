"""Consultas de históricos en Supabase (lo que pide el enunciado).

Muestra: últimas lecturas, promedios por hora, resumen diario,
conteo de eventos y últimos eventos.

Uso:
    python consultas.py
    python consultas.py --dispositivo grupo4-ds8-invernadero
"""

import argparse
from datetime import datetime

import requests

from config import SUPABASE_URL, HEADERS


def consultar(tabla, filtros):
    """GET a la API REST de Supabase (PostgREST) y devuelve la lista de filas."""
    r = requests.get(f"{SUPABASE_URL}/rest/v1/{tabla}?{filtros}", headers=HEADERS, timeout=10)
    r.raise_for_status()
    return r.json()


def formato(valor):
    """Convierte fechas ISO (UTC) a hora local y deja lo demás como texto."""
    if isinstance(valor, str) and len(valor) >= 19 and valor[4] == "-" and "T" in valor:
        try:
            return datetime.fromisoformat(valor).astimezone().strftime("%Y-%m-%d %H:%M:%S")
        except ValueError:
            pass
    return "" if valor is None else str(valor)[:40]


def tabla_texto(titulo, filas, columnas):
    """Imprime filas como una tabla de texto simple."""
    print(f"\n=== {titulo} ===")
    if not filas:
        print("(sin datos)")
        return
    celdas = [[formato(f.get(c)) for c in columnas] for f in filas]
    anchos = [max(len(c), *(len(fila[i]) for fila in celdas)) for i, c in enumerate(columnas)]
    print("  ".join(c.ljust(a) for c, a in zip(columnas, anchos)))
    for fila in celdas:
        print("  ".join(v.ljust(a) for v, a in zip(fila, anchos)))


def main():
    p = argparse.ArgumentParser(description="Consultas de históricos del invernadero")
    p.add_argument("--dispositivo", default="simulador-local")
    d = p.parse_args().dispositivo
    f = f"dispositivo=eq.{d}"

    tabla_texto("Últimas 10 lecturas", consultar("lecturas", f + "&order=creado_en.desc&limit=10"),
                ["creado_en", "temperatura", "humedad", "suelo", "luz", "bomba", "ventilador", "alarma"])
    tabla_texto("Promedios por hora (vista historico_por_hora)",
                consultar("historico_por_hora", f + "&order=hora.desc&limit=24"),
                ["hora", "temp_prom", "temp_max", "hum_prom", "suelo_prom", "lecturas", "lecturas_regando", "lecturas_en_alarma"])
    tabla_texto("Resumen diario (vista resumen_diario)", consultar("resumen_diario", f + "&order=dia.desc&limit=7"),
                ["dia", "temp_min", "temp_prom", "temp_max", "suelo_prom", "lecturas"])
    tabla_texto("Eventos por tipo (vista conteo_eventos)", consultar("conteo_eventos", f + "&order=total.desc"),
                ["tipo", "origen", "total", "ultimo"])
    tabla_texto("Últimos 10 eventos", consultar("eventos", f + "&order=creado_en.desc&limit=10"),
                ["creado_en", "tipo", "origen", "detalle"])


if __name__ == "__main__":
    main()
