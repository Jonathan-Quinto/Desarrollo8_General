"""
historico.py - Consultas históricas sobre la base SQLite desde la terminal.

Ejemplos:
    python gateway/historico.py stats
    python gateway/historico.py ultimas -n 15
    python gateway/historico.py rango --desde "2026-12-01 08:00" --hasta "2026-12-01 10:00"
    python gateway/historico.py resumen --horas 24
    python gateway/historico.py eventos --sev CRIT -n 10
    python gateway/historico.py alarmas
    python gateway/historico.py excursiones
    python gateway/historico.py comandos
    python gateway/historico.py exportar lecturas --csv lecturas.csv
(Todas las horas se muestran en hora de Panamá, UTC-5.)
"""
import argparse
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import settings  # noqa: E402
from db import Database  # noqa: E402


def print_table(rows, max_width=28):
    if not rows:
        print("(sin resultados)")
        return
    cols = list(rows[0].keys())
    fmt = lambda v: "" if v is None else str(v)[:max_width]   # noqa: E731
    widths = [max(len(c), *(len(fmt(r[c])) for r in rows)) for c in cols]
    line = "+".join("-" * (w + 2) for w in widths)
    print(" | ".join(c.ljust(w) for c, w in zip(cols, widths)))
    print(line)
    for r in rows:
        print(" | ".join(fmt(r[c]).ljust(w) for c, w in zip(cols, widths)))
    print(f"({len(rows)} filas)")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Consultas históricas - Reefer Monitor")
    ap.add_argument("--db", default=str(settings.DB_PATH), help="archivo SQLite")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("stats", help="totales de la base")
    p = sub.add_parser("ultimas", help="últimas lecturas")
    p.add_argument("-n", type=int, default=10)
    p.add_argument("--dev")
    p = sub.add_parser("rango", help="lecturas entre dos fechas (hora Panamá)")
    p.add_argument("--desde", required=True)
    p.add_argument("--hasta", required=True)
    p.add_argument("--dev")
    p = sub.add_parser("resumen", help="promedios por hora")
    p.add_argument("--horas", type=int, default=24)
    p = sub.add_parser("eventos", help="bitácora de eventos")
    p.add_argument("-n", type=int, default=20)
    p.add_argument("--sev", choices=["INFO", "WARN", "CRIT", "info", "warn", "crit"])
    p.add_argument("--codigo")
    sub.add_parser("alarmas", help="alarmas abiertas ahora")
    sub.add_parser("excursiones", help="excursiones de temperatura")
    p = sub.add_parser("comandos", help="comandos enviados y su ACK")
    p.add_argument("-n", type=int, default=20)
    p = sub.add_parser("exportar", help="exportar una tabla a CSV")
    p.add_argument("tabla", choices=["lecturas", "eventos", "comandos", "dispositivos"])
    p.add_argument("--csv", required=True)

    a = ap.parse_args(argv)
    db = Database(a.db, settings.SQL_DIR)

    if a.cmd == "stats":
        print(json.dumps(db.stats(), indent=2, ensure_ascii=False))
    elif a.cmd == "ultimas":
        print_table(db.last_readings(a.n, a.dev))
    elif a.cmd == "rango":
        print_table(db.readings_between(a.desde, a.hasta, a.dev))
    elif a.cmd == "resumen":
        print_table(db.hourly_summary(a.horas))
    elif a.cmd == "eventos":
        print_table(db.events(a.n, a.sev, a.codigo))
    elif a.cmd == "alarmas":
        print_table(db.open_alarms())
    elif a.cmd == "excursiones":
        print_table(db.excursions())
    elif a.cmd == "comandos":
        print_table(db.commands(a.n))
    elif a.cmd == "exportar":
        rows = db.table_rows(a.tabla)
        with open(a.csv, "w", newline="", encoding="utf-8") as f:
            if rows:
                w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
                w.writeheader()
                w.writerows(rows)
        print(f"{len(rows)} filas exportadas a {a.csv}")
    db.close()


if __name__ == "__main__":
    main()
