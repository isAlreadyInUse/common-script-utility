#!/usr/bin/env python3
"""
Estrae da un file .mbox di Google Takeout (Gmail) le email:
  - già lette (senza l'etichetta "Unread"/"Non letti" in X-Gmail-Labels)
  - in un intervallo di date
  - escludendo alcuni mittenti / destinatari
  - contenenti almeno una (o tutte) le parole chiave incluse in oggetto o corpo
  - scartando quelle che contengono anche una sola parola esclusa

Tutti i parametri sono nel file di configurazione (vedi config.ini).

Uso:
  python3 estrai_email.py              # usa config.ini accanto allo script
  python3 estrai_email.py altro.ini    # usa un altro file di configurazione
"""
import argparse, configparser, csv, hashlib, mailbox, os, re, sys
from email.parser import BytesHeaderParser
from datetime import datetime, timezone
from email.header import decode_header, make_header
from email.utils import parsedate_to_datetime, getaddresses

UNREAD_LABELS = {"unread", "non letti", "non letto"}


def dec(value):
    if not value:
        return ""
    try:
        return str(make_header(decode_header(str(value))))
    except Exception:
        return str(value)


def body_text(msg):
    parts = []
    for part in (msg.walk() if msg.is_multipart() else [msg]):
        if part.get_content_maintype() != "text":
            continue
        if part.get("Content-Disposition", "").lower().startswith("attachment"):
            continue
        payload = part.get_payload(decode=True)
        if not payload:
            continue
        charset = part.get_content_charset() or "utf-8"
        try:
            text = payload.decode(charset, errors="replace")
        except LookupError:
            text = payload.decode("utf-8", errors="replace")
        if part.get_content_subtype() == "html":
            text = re.sub(r"<[^>]+>", " ", text)
        parts.append(text)
    return "\n".join(parts)


def addresses(msg, *headers):
    vals = [dec(v) for h in headers for v in msg.get_all(h, [])]
    return [a.lower() for _, a in getaddresses(vals) if a]


def matches_any(addrs, patterns):
    return any(p in a for a in addrs for p in patterns)


def lista(valore):
    """Valori uno per riga (o separati da virgola), righe vuote ignorate."""
    return [x.strip().lower() for x in re.split(r"[\n,]", valore or "") if x.strip()]


def carica_config(path):
    cp = configparser.ConfigParser(interpolation=None)
    if not cp.read(path, encoding="utf-8"):
        sys.exit(f"File di configurazione non trovato: {path}")
    g = lambda sez, k, d="": cp.get(sez, k, fallback=d).strip()
    b = lambda sez, k: cp.getboolean(sez, k, fallback=False)
    return argparse.Namespace(
        mbox=g("file", "mbox"),
        formato=g("file", "formato", "mbox").lower(),
        output=g("file", "output", "risultati.mbox"),
        cartella_eml=g("file", "cartella_eml", "email_estratte"),
        csv=g("file", "csv") or None,
        dal=g("filtri", "dal") or None,
        al=g("filtri", "al") or None,
        includi_non_lette=b("filtri", "includi_non_lette"),
        escludi_mittente=lista(g("esclusioni", "mittenti")),
        escludi_destinatario=lista(g("esclusioni", "destinatari")),
        parola=lista(g("parole_chiave", "parole_incluse") or g("parole_chiave", "parole")),
        parole_escluse=lista(g("parole_chiave", "parole_escluse")),
        tutte=b("parole_chiave", "tutte"),
        solo_oggetto=b("parole_chiave", "solo_oggetto"),
        parole_intere=b("parole_chiave", "parole_intere"),
    )


def nome_eml(d, mittente, oggetto, cartella):
    """Nome file leggibile e univoco: 2024-01-15_1000_mittente_oggetto.eml"""
    data = d.strftime("%Y-%m-%d_%H%M") if d else "senza-data"
    addr = (getaddresses([mittente])[0][1] or "sconosciuto").split("@")[0]
    base = f"{data}_{addr}_{oggetto or 'senza-oggetto'}"
    base = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", base)   # caratteri vietati su Windows
    base = re.sub(r"\s+", " ", base).strip(" .")[:120]
    nome, n = base, 1
    while os.path.exists(os.path.join(cartella, nome + ".eml")):
        n += 1
        nome = f"{base}_{n}"
    return os.path.join(cartella, nome + ".eml")


def compila(parole, intere):
    """Una regex per parola.
    - '*' è un jolly: sostituisce zero o più lettere/cifre (fattur* -> fattura, fatture, fatturazione)
    - gli spazi nelle frasi accettano anche a-capo e spazi multipli
    - con intere=True la parola non deve essere attaccata ad altre lettere o cifre
      (\\w in Python comprende anche le lettere accentate)"""
    pats = []
    for p in parole:
        if not p.replace("*", "").strip():
            print(f"Attenzione: parola chiave '{p}' ignorata (solo jolly)", file=sys.stderr)
            continue
        token = [r"\w*".join(re.escape(pz) for pz in t.split("*")) for t in p.split()]
        rx = r"\s+".join(token)
        if intere:
            rx = rf"(?<!\w){rx}(?!\w)"
        pats.append(re.compile(rx))
    return pats


def chiave(msg):
    """Identificativo univoco: il Message-ID; se manca, un hash di data+mittente+oggetto."""
    mid = (msg.get("Message-ID") or "").strip().strip("<>").strip().lower()
    if mid:
        return mid
    base = "|".join(str(msg.get(h, "")).strip() for h in ("Date", "From", "Subject"))
    return "hash:" + hashlib.sha256(base.encode("utf-8", "replace")).hexdigest()


def gia_in_mbox(path):
    if not os.path.exists(path):
        return set()
    print(f"Leggo le email già presenti in {path}...", file=sys.stderr)
    return {chiave(m) for m in mailbox.mbox(path, create=False)}


def gia_in_cartella(cartella):
    if not os.path.isdir(cartella):
        return set()
    viste, p = set(), BytesHeaderParser()
    for nome in os.listdir(cartella):
        if nome.lower().endswith(".eml"):
            with open(os.path.join(cartella, nome), "rb") as f:
                viste.add(chiave(p.parse(f)))
    return viste


def main():
    default_cfg = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.ini")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("config", nargs="?", default=default_cfg, help="file .ini (default: config.ini accanto allo script)")
    a = carica_config(ap.parse_args().config)
    if a.formato not in ("mbox", "eml", "entrambi"):
        sys.exit("[file] formato deve essere: mbox, eml oppure entrambi")
    if not a.mbox:
        sys.exit("Specifica il percorso del file mbox in [file] mbox = ...")

    dal = datetime.fromisoformat(a.dal).replace(tzinfo=timezone.utc) if a.dal else None
    al = datetime.fromisoformat(a.al).replace(hour=23, minute=59, second=59, tzinfo=timezone.utc) if a.al else None
    ex_from = a.escludi_mittente
    ex_to = a.escludi_destinatario
    kws = compila(a.parola, a.parole_intere)
    kws_ex = compila(a.parole_escluse, a.parole_intere)

    if not os.path.isfile(a.mbox):
        msg = [f"File mbox non trovato: {os.path.abspath(a.mbox)}",
               "Controlla il campo  mbox =  nella sezione [file] di config.ini.",
               "Suggerimento: trascina il file .mbox dal Finder nel Terminale per vederne il percorso esatto."]
        trovati = []
        for base in {os.getcwd(), os.path.expanduser("~/Downloads"), os.path.expanduser("~/Desktop")}:
            for radice, _, files in os.walk(base):
                if radice.count(os.sep) - base.count(os.sep) > 4:
                    continue
                trovati += [os.path.join(radice, f) for f in files if f.lower().endswith(".mbox")]
        if trovati:
            msg.append("File .mbox trovati sul computer:")
            msg += ["  " + t for t in sorted(set(trovati))[:20]]
        sys.exit("\n".join(msg))
    src = mailbox.mbox(a.mbox, create=False)
    usa_mbox = a.formato in ("mbox", "entrambi")
    usa_eml = a.formato in ("eml", "entrambi")
    out = None
    if usa_mbox:
        out = mailbox.mbox(a.output)
        out.lock()
    if usa_eml:
        os.makedirs(a.cartella_eml, exist_ok=True)
    # Email già salvate in esecuzioni precedenti (saltate per evitare doppioni)
    salvate_mbox = gia_in_mbox(a.output) if usa_mbox else set()
    salvate_eml = gia_in_cartella(a.cartella_eml) if usa_eml else set()
    rows, tot, ok, nuove = [], 0, 0, 0
    try:
        for msg in src:
            tot += 1
            if tot % 1000 == 0:
                print(f"  analizzate {tot}, trovate {ok}...", file=sys.stderr)
            labels = {l.strip().lower() for l in dec(msg.get("X-Gmail-Labels", "")).split(",")}
            if not a.includi_non_lette and labels & UNREAD_LABELS:
                continue
            try:
                d = parsedate_to_datetime(msg["Date"])
                if d.tzinfo is None:
                    d = d.replace(tzinfo=timezone.utc)
            except Exception:
                d = None
            if (dal or al) and d is None:
                continue
            if dal and d < dal or al and d > al:
                continue
            if ex_from and matches_any(addresses(msg, "From"), ex_from):
                continue
            if ex_to and matches_any(addresses(msg, "To", "Cc", "Bcc", "Delivered-To"), ex_to):
                continue
            subject = dec(msg.get("Subject"))
            if kws or kws_ex:
                text = subject if a.solo_oggetto else subject + "\n" + body_text(msg)
                text = text.lower()
                # basta una parola esclusa per scartare l'email
                if any(k.search(text) for k in kws_ex):
                    continue
                hit = all if a.tutte else any
                if kws and not hit(k.search(text) for k in kws):
                    continue
            ok += 1
            k = chiave(msg)
            nuova = False
            if out is not None and k not in salvate_mbox:
                out.add(msg)
                salvate_mbox.add(k)
                nuova = True
            if usa_eml and k not in salvate_eml:
                with open(nome_eml(d, dec(msg.get("From")), subject, a.cartella_eml), "wb") as f:
                    f.write(msg.as_bytes())
                salvate_eml.add(k)
                nuova = True
            nuove += nuova
            rows.append([d.isoformat() if d else "", dec(msg.get("From")), dec(msg.get("To")), subject,
                         "nuova" if nuova else "già salvata"])
    finally:
        if out is not None:
            out.flush(); out.unlock(); out.close()

    if a.csv:
        with open(a.csv, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["data", "mittente", "destinatari", "oggetto", "stato"])
            w.writerows(rows)
    dest = ([a.output] if usa_mbox else []) + ([a.cartella_eml + os.sep] if usa_eml else []) + ([a.csv] if a.csv else [])
    print(f"Analizzate {tot} email, trovate {ok}: {nuove} nuove salvate, {ok - nuove} già presenti e saltate")
    print("Destinazione: " + ", ".join(dest))


if __name__ == "__main__":
    main()
