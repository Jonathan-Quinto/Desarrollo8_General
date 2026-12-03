"""
historico.py - Todas las consultas históricas de la base SQLite en un solo archivo.

Un solo switch (match/case) decide qué consulta correr. Se usa de dos formas:

1) Menú interactivo (sin argumentos):
    python gateway/historico.py

2) Directo por línea de comandos:
    python gateway/historico.py stats
    python gateway/historico.py ultimas -n 15
    python gateway/historico.py rango --desde "2026-12-01 08:00" --hasta "2026-12-01 10:00"
    python gateway/historico.py resumen --horas 24
    python gateway/historico.py eventos --sev CRIT -n 10
    python gateway/historico.py alarmas
    python gateway/historico.py excursiones
    python gateway/historico.py comandos
    python gateway/historico.py exportar lecturas --csv lecturas.csv
    python gateway/historico.py reporte                 # TODO el historial en un solo HTML
    python gateway/historico.py reporte --dias 7        # solo la última semana
(Todas las horas se muestran en hora de Panamá, UTC-5.)
"""
import argparse
import csv
import html
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import settings  # noqa: E402
from db import Database  # noqa: E402

TABLAS = ("lecturas", "eventos", "comandos", "dispositivos")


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


def exportar_csv(db, tabla, ruta):
    rows = db.table_rows(tabla)
    with open(ruta, "w", newline="", encoding="utf-8") as f:
        if rows:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
    print(f"{len(rows)} filas exportadas a {ruta}")


# ------------------------------------------------------------ reporte completo --
DIA_L = "date(ts_dispositivo/1000,'unixepoch','-5 hours')"
HORA_L = "time(ts_dispositivo/1000,'unixepoch','-5 hours')"
DIA_C = "date(substr(enviado_en,1,19),'-5 hours')"


def _tabla_html(rows, vacio="Sin registros."):
    if not rows:
        return f"<p class='vacio'>{vacio}</p>"
    cols = list(rows[0].keys())
    cab = "".join(f"<th>{html.escape(c)}</th>" for c in cols)
    filas = []
    for r in rows:
        clase = f" class='{str(r.get('severidad', '')).lower()}'" if r.get("severidad") else ""
        celdas = "".join(f"<td>{'' if r[c] is None else html.escape(str(r[c]))}</td>" for c in cols)
        filas.append(f"<tr{clase}>{celdas}</tr>")
    return f"<table><thead><tr>{cab}</tr></thead><tbody>{''.join(filas)}</tbody></table>"


def generar_reporte(db, ruta, dias=None):
    """Un solo documento HTML con todo el historial, agrupado por día (más reciente primero).
    dias=None -> todo; dias=N -> solo los últimos N días."""
    filtro = ""
    params = ()
    if dias:
        filtro = f"WHERE {DIA_L} >= date('now','-5 hours', ?)"
        params = (f"-{int(dias) - 1} days",)
    filtro_c = filtro.replace(DIA_L, DIA_C)

    q = db.query
    dias_l = {r["dia"] for r in q(f"SELECT DISTINCT {DIA_L} dia FROM lecturas {filtro}", params)}
    dias_e = {r["dia"] for r in q(f"SELECT DISTINCT {DIA_L} dia FROM eventos {filtro}", params)}
    dias_c = {r["dia"] for r in q(f"SELECT DISTINCT {DIA_C} dia FROM comandos {filtro_c}", params)}
    todos = sorted(dias_l | dias_e | dias_c, reverse=True)

    st = db.stats()
    resumen_global = _tabla_html([{k.replace("_", " "): v for k, v in st.items()}])
    dispositivos = _tabla_html(q("SELECT device_id, ubicacion, firmware, "
                                 "CASE online WHEN 1 THEN 'en línea' ELSE 'fuera de línea' END estado "
                                 "FROM dispositivos"))
    indice = " · ".join(f"<a href='#d{d}'>{d}</a>" for d in todos) or "—"

    secciones = []
    for d in todos:
        lect = q(f"SELECT device_id, COUNT(*) lecturas, "
                 "ROUND(MIN(temperatura),1) temp_min, ROUND(AVG(temperatura),1) temp_prom, "
                 "ROUND(MAX(temperatura),1) temp_max, ROUND(AVG(humedad),1) hum_prom, "
                 "MAX(co2_ppm) co2_max, SUM(puerta_abierta) lect_puerta_abierta, "
                 f"SUM(nivel_alarma='CRIT') lect_criticas, MIN({HORA_L}) primera, MAX({HORA_L}) ultima "
                 f"FROM lecturas WHERE {DIA_L} = ? GROUP BY device_id", (d,))
        conteo = q(f"SELECT severidad, COUNT(*) n FROM eventos WHERE {DIA_L} = ? GROUP BY severidad", (d,))
        c = {r["severidad"]: r["n"] for r in conteo}
        evs = q(f"SELECT {HORA_L} hora, device_id, tipo, codigo, severidad, mensaje "
                f"FROM eventos WHERE {DIA_L} = ? ORDER BY ts_dispositivo DESC", (d,))
        cmds = q("SELECT time(enviado_panama) hora, device_id, origen, texto_original, comando, estado, "
                 f"respuesta, latencia_ms FROM v_comandos WHERE date(enviado_panama) = ? ORDER BY id DESC", (d,))
        secciones.append(f"""
<section id="d{d}">
  <h2>{d}</h2>
  <p class="chips"><span class="crit">CRIT {c.get('CRIT', 0)}</span>
     <span class="warn">WARN {c.get('WARN', 0)}</span>
     <span class="info">INFO {c.get('INFO', 0)}</span>
     <span>Comandos {len(cmds)}</span></p>
  <h3>Lecturas del día</h3>{_tabla_html(lect)}
  <h3>Eventos ({len(evs)})</h3>{_tabla_html(evs)}
  <h3>Comandos ({len(cmds)})</h3>{_tabla_html(cmds)}
</section>""")

    alarmas = _tabla_html(db.open_alarms(), "No hay alarmas abiertas.")
    excursiones = _tabla_html(db.excursions(), "No hubo excursiones de temperatura.")
    generado = q("SELECT datetime('now','-5 hours') n")[0]["n"]
    alcance = f"últimos {dias} días" if dias else "todo el historial"

    doc = f"""<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8">
<title>Reefer Monitor - Reporte histórico</title>
<style>
 body{{font-family:Segoe UI,Arial,sans-serif;margin:24px auto;max-width:1200px;color:#1d2733;padding:0 16px}}
 h1{{margin-bottom:4px}} h2{{border-bottom:2px solid #1e6fb8;padding-bottom:4px;margin-top:40px}}
 h3{{margin:18px 0 6px;font-size:15px;color:#40566d}}
 .sub{{color:#5b6b7b;margin-top:0}}
 table{{border-collapse:collapse;width:100%;font-size:13px;margin-bottom:8px}}
 th,td{{border:1px solid #d5dde5;padding:4px 8px;text-align:left;vertical-align:top}}
 th{{background:#eef3f8}} tr.crit td{{background:#fde4e4}} tr.warn td{{background:#fff4d6}}
 .chips span{{display:inline-block;padding:2px 10px;border-radius:12px;background:#eef3f8;margin-right:6px;font-size:13px}}
 .chips .crit{{background:#fde4e4}} .chips .warn{{background:#fff4d6}} .chips .info{{background:#e3f1e6}}
 .vacio{{color:#7a8794;font-style:italic}} a{{color:#1e6fb8}}
 @media print{{section{{page-break-before:always}} a{{color:inherit;text-decoration:none}}}}
</style></head><body>
<h1>Reefer Monitor — Reporte histórico</h1>
<p class="sub">Generado {generado} (hora de Panamá, UTC-5) · Alcance: {alcance}</p>
<h2>Resumen general</h2>{resumen_global}
<h3>Dispositivos</h3>{dispositivos}
<h3>Alarmas abiertas ahora</h3>{alarmas}
<h3>Excursiones de temperatura</h3>{excursiones}
<h3>Días con registros</h3><p>{indice}</p>
{''.join(secciones) or "<p class='vacio'>No hay datos en el rango.</p>"}
</body></html>"""
    Path(ruta).write_text(doc, encoding="utf-8")
    print(f"Reporte generado: {Path(ruta).resolve()} ({len(todos)} días)")


def ejecutar(db, cmd, o):
    """El switch: una sola función decide qué consulta correr.
    `o` es un dict con las opciones (n, dev, desde, hasta, horas, sev, codigo, tabla, csv)."""
    match cmd:
        case "stats":
            print(json.dumps(db.stats(), indent=2, ensure_ascii=False))
        case "ultimas":
            print_table(db.last_readings(o.get("n") or 10, o.get("dev")))
        case "rango":
            print_table(db.readings_between(o["desde"], o["hasta"], o.get("dev")))
        case "resumen":
            print_table(db.hourly_summary(o.get("horas") or 24))
        case "eventos":
            print_table(db.events(o.get("n") or 20, o.get("sev"), o.get("codigo")))
        case "alarmas":
            print_table(db.open_alarms())
        case "excursiones":
            print_table(db.excursions())
        case "comandos":
            print_table(db.commands(o.get("n") or 20))
        case "exportar":
            exportar_csv(db, o["tabla"], o["csv"])
        case "reporte":
            generar_reporte(db, o.get("archivo") or "reporte_historico.html", o.get("dias"))
        case _:
            print(f"Consulta desconocida: {cmd}")


# ------------------------------------------------------------- menú interactivo --
MENU = [
    ("1", "stats", "Totales de la base"),
    ("2", "ultimas", "Últimas lecturas"),
    ("3", "rango", "Lecturas entre dos fechas"),
    ("4", "resumen", "Promedios por hora"),
    ("5", "eventos", "Historial de eventos"),
    ("6", "alarmas", "Alarmas abiertas ahora"),
    ("7", "excursiones", "Excursiones de temperatura"),
    ("8", "comandos", "Comandos enviados y su ACK"),
    ("9", "exportar", "Exportar una tabla a CSV"),
    ("10", "reporte", "Reporte completo (todo el historial por día, en un solo documento)"),
    ("0", "salir", "Salir"),
]


def pedir(texto, defecto=None, entero=False):
    sufijo = f" [{defecto}]" if defecto is not None else ""
    valor = input(f"  {texto}{sufijo}: ").strip()
    if not valor:
        return defecto
    if entero:
        try:
            return int(valor)
        except ValueError:
            print("  (no es un número, uso el valor por defecto)")
            return defecto
    return valor


def pedir_opciones(cmd):
    """Pide solo los datos que necesita cada consulta."""
    match cmd:
        case "ultimas":
            return {"n": pedir("¿Cuántas?", 10, True), "dev": pedir("Dispositivo (vacío = todos)")}
        case "rango":
            return {"desde": pedir("Desde (AAAA-MM-DD HH:MM)"), "hasta": pedir("Hasta (AAAA-MM-DD HH:MM)"),
                    "dev": pedir("Dispositivo (vacío = todos)")}
        case "resumen":
            return {"horas": pedir("¿Últimas cuántas horas?", 24, True)}
        case "eventos":
            sev = pedir("Severidad INFO/WARN/CRIT (vacío = todas)")
            if sev and sev.upper() not in ("INFO", "WARN", "CRIT"):
                print("  (severidad no válida, muestro todas)")
                sev = None
            return {"n": pedir("¿Cuántos?", 20, True), "sev": sev,
                    "codigo": pedir("Código, ej. PUERTA_ABIERTA (vacío = todos)")}
        case "comandos":
            return {"n": pedir("¿Cuántos?", 20, True)}
        case "exportar":
            tabla = pedir(f"Tabla ({'/'.join(TABLAS)})", "eventos")
            return {"tabla": tabla, "csv": pedir("Archivo CSV", f"{tabla}.csv")}
        case "reporte":
            return {"dias": pedir("¿Últimos cuántos días? (vacío = todo)", None, True),
                    "archivo": pedir("Archivo", "reporte_historico.html")}
        case _:
            return {}


def menu(db):
    opciones = {num: cmd for num, cmd, _ in MENU}
    while True:
        print("\n=== Reefer Monitor - Consultas históricas ===")
        for num, _, desc in MENU:
            print(f"  {num}. {desc}")
        try:
            eleccion = input("Elige una opción: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        cmd = opciones.get(eleccion)
        if cmd is None:
            print("Opción no válida.")
            continue
        if cmd == "salir":
            return
        try:
            o = pedir_opciones(cmd)
            if cmd == "rango" and not (o["desde"] and o["hasta"]):
                print("Faltan las fechas.")
                continue
            if cmd == "exportar" and o["tabla"] not in TABLAS:
                print("Tabla no permitida.")
                continue
            print()
            ejecutar(db, cmd, o)
        except (EOFError, KeyboardInterrupt):
            print()
            return
        except Exception as e:  # noqa: BLE001 - el menú no debe caerse por una consulta mala
            print(f"Error en la consulta: {e}")


# -------------------------------------------------------------- línea de comandos --
def build_parser():
    ap = argparse.ArgumentParser(description="Consultas históricas - Reefer Monitor")
    ap.add_argument("--db", default=str(settings.DB_PATH), help="archivo SQLite")
    sub = ap.add_subparsers(dest="cmd")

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
    p.add_argument("tabla", choices=list(TABLAS))
    p.add_argument("--csv", required=True)
    p = sub.add_parser("reporte", help="un solo documento HTML con todo el historial por día")
    p.add_argument("--dias", type=int, help="solo los últimos N días (por defecto, todo)")
    p.add_argument("--archivo", default="reporte_historico.html")
    return ap


def main(argv=None):
    a = build_parser().parse_args(argv)
    db = Database(a.db, settings.SQL_DIR)
    try:
        if a.cmd is None:
            menu(db)                       # sin argumentos -> menú
        else:
            ejecutar(db, a.cmd, vars(a))   # con argumentos -> mismo switch
    finally:
        db.close()


if __name__ == "__main__":
    main()
