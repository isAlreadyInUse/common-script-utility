#!/usr/bin/env python3
"""Genera il file mensile ALLOCATO_<MESE>_<ANNO>.xlsx (colonne COD, QTA).

Riproduce il procedimento manuale:
  1. WFM (MySQL): lotti allocati agli ordini di vendita alla data limite
     (query ALLOCATO_ALLA_DATA_ORA).
  2. NAV (SQL Server): ordini fatturati (Sales Invoice Header) o spediti
     (Transfer Shipment Header) con data registrazione < data limite
     (query NAV_ORDINI_FATTURATI).
  3. Somma dell'allocato per codice articolo dei soli ordini NON presenti in NAV.

Uso:
  python genera_allocato.py                         # data limite = 1° del mese corrente
  python genera_allocato.py --data-limite 2026-10-01
  python genera_allocato.py --data-limite 2026-12-01 --nome ALLOCATO_NOV_2026
"""
import argparse
import configparser
import datetime as dt
import os
import sys
from collections import defaultdict
from decimal import Decimal

QUERY_WFM = """
SELECT SUBSTRING_INDEX(y.ID_ITEM, ' ', 1) AS ITEM_CODE,
       b.QTY,
       a.EXTERNAL_REFERENCE
  FROM rss_sale_ord_details y, rss_sale_ord_lots b,
       rss_production_plan x, rss_sale_ord a
 WHERE x.ID_PRODUCTION_PLAN = y.ID_PRODUCTION_PLAN
   AND b.ID_SALE_ORD_DETAIL = y.ID_SALE_ORD_DETAIL
   AND a.ID_SALE_ORD = y.ID_SALE_ORD
   AND b.INSERT_TIME <= %s
   AND a.ORDER_DATE >= %s
"""

QUERY_NAV = """
SELECT h.[Order No_] FROM [{company}$Sales Invoice Header] h
 WHERE h.[Order No_] IN ({params}) AND h.[Posting Date] < {ph}
UNION ALL
SELECT sh.[Transfer Order No_] FROM [{company}$Transfer Shipment Header] sh
 WHERE sh.[Transfer Order No_] IN ({params}) AND sh.[Posting Date] < {ph}
"""

MESI = ["GEN", "FEB", "MAR", "APR", "MAG", "GIU", "LUG", "AGO", "SET", "OTT", "NOV", "DIC"]
NAV_CHUNK = 900  # SQL Server accetta al massimo 2100 parametri per query


def norm(ordine):
    """Confronto come il CERCA.VERT di Excel: senza spazi e senza maiuscole/minuscole."""
    return str(ordine).strip().upper()


def calcola_allocato(righe_wfm, ordini_chiusi):
    """righe_wfm: iterabile di (item_code, qty, external_reference).
    ordini_chiusi: insieme di numeri ordine fatturati/spediti in NAV.
    Restituisce {codice: quantità} ordinato per codice."""
    chiusi = {norm(o) for o in ordini_chiusi}
    totali = defaultdict(Decimal)
    for item_code, qty, ordine in righe_wfm:
        if norm(ordine) not in chiusi:
            totali[item_code] += Decimal(str(qty or 0))
    return {k: totali[k] for k in sorted(totali, key=str.upper)}


def leggi_wfm(cfg, data_limite_ora, data_inizio):
    import pymysql
    conn = pymysql.connect(host=cfg["host"], port=cfg.getint("port", 3306),
                           user=cfg["user"], password=cfg["password"],
                           database=cfg["database"], charset="utf8")
    try:
        with conn.cursor() as cur:
            cur.execute(QUERY_WFM, (data_limite_ora, data_inizio))
            return cur.fetchall()
    finally:
        conn.close()


def connetti_nav(cfg):
    """Restituisce (connessione, segnaposto dei parametri).
    libreria = pymssql (default, si installa solo con pip) oppure pyodbc (serve un driver ODBC)."""
    libreria = cfg.get("libreria", "pymssql").strip().lower()
    if libreria == "pymssql":
        import pymssql
        server = cfg["server"].strip()
        kw = {}
        if cfg.get("port", "").strip():
            kw["port"] = cfg["port"].strip()
        return pymssql.connect(server=server, user=cfg["user"], password=cfg["password"],
                               database=cfg["database"], **kw), "%s"
    import pyodbc
    parti = [f"DRIVER={{{cfg['driver']}}}", f"SERVER={cfg['server']}",
             f"DATABASE={cfg['database']}"]
    if cfg.getboolean("trusted_connection", False):
        parti.append("Trusted_Connection=yes")
    else:
        parti += [f"UID={cfg['user']}", f"PWD={cfg['password']}"]
    parti += [x for x in cfg.get("extra", "").split(";") if x]
    return pyodbc.connect(";".join(parti)), "?"


def leggi_nav(cfg, ordini, data_limite):
    conn, ph = connetti_nav(cfg)
    chiusi = set()
    try:
        cur = conn.cursor()
        ordini = sorted(ordini)
        for i in range(0, len(ordini), NAV_CHUNK):
            blocco = ordini[i:i + NAV_CHUNK]
            sql = QUERY_NAV.format(company=cfg["company"], ph=ph,
                                   params=",".join([ph] * len(blocco)))
            cur.execute(sql, tuple(blocco) + (data_limite,) + tuple(blocco) + (data_limite,))
            chiusi.update(r[0] for r in cur.fetchall())
    finally:
        conn.close()
    return chiusi


def scrivi_xlsx(path, allocato):
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "Foglio1"
    ws.append(["COD", "QTA"])
    for cod, qta in allocato.items():
        ws.append([cod, int(qta) if qta == qta.to_integral_value() else float(qta)])
    ws.column_dimensions["A"].width = 13
    wb.save(path)


def main():
    oggi = dt.date.today()
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--data-limite", type=dt.date.fromisoformat,
                   default=oggi.replace(day=1),
                   help="primo giorno escluso, es. 2026-10-01 per l'allocato di settembre "
                        "(default: 1° del mese corrente)")
    p.add_argument("--config", default=os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                    "allocato.ini"))
    p.add_argument("--nome", "--output", dest="nome",
                   help="nome del file di uscita, .xlsx facoltativo "
                        "(default: ALLOCATO_<MESE>_<ANNO>, es. ALLOCATO_NOV_2026)")
    a = p.parse_args()

    cfg = configparser.ConfigParser(interpolation=None)
    if not cfg.read(a.config, encoding="utf-8"):
        sys.exit(f"File di configurazione non trovato: {a.config} "
                 "(copiare allocato.ini.example in allocato.ini)")

    gen = cfg["generale"]
    data_inizio = gen["data_inizio_ordini"]
    data_limite_ora = f"{a.data_limite} {gen.get('ora_limite_wfm', '06:00:00')}"
    mese = a.data_limite - dt.timedelta(days=1)
    output = a.nome or f"ALLOCATO_{MESI[mese.month - 1]}_{mese:%Y}"
    if not output.lower().endswith(".xlsx"):
        output += ".xlsx"

    print(f"WFM: allocato con INSERT_TIME <= {data_limite_ora}, ORDER_DATE >= {data_inizio}")
    righe = leggi_wfm(cfg["wfm"], data_limite_ora, data_inizio)
    ordini = {r[2] for r in righe if r[2]}
    print(f"     {len(righe)} righe, {len(ordini)} ordini")

    print(f"NAV: ordini fatturati/spediti con Posting Date < {a.data_limite}")
    chiusi = leggi_nav(cfg["nav"], ordini, a.data_limite)
    print(f"     {len(chiusi)} ordini chiusi, {len(ordini - chiusi)} ancora aperti")

    allocato = calcola_allocato(righe, chiusi)
    scrivi_xlsx(output, allocato)
    totale = sum(allocato.values())
    print(f"Creato {output}: {len(allocato)} articoli, totale {totale.normalize():f}")


if __name__ == "__main__":
    main()
