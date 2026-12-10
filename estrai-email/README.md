# Estrai email da Google Takeout

Legge l'archivio Gmail scaricato con Google Takeout (file `.mbox`) e salva solo le
email che rispettano i filtri. Tutto si imposta in `config.ini`, senza toccare il codice.
Python 3, nessuna libreria da installare; funziona su Mac, Windows e Linux.

## Uso

```
cp config.ini.example config.ini     (poi adattare percorsi e filtri)
python3 estrai_email.py              # usa config.ini accanto allo script
python3 estrai_email.py altro.ini    # oppure un altro file di configurazione
```

I percorsi relativi in `config.ini` si riferiscono alla cartella da cui si lancia lo script.
Se il file `.mbox` non viene trovato, lo script elenca quelli presenti in cartella corrente,
Download e Scrivania.

## Filtri

- **Solo email già lette**: le non lette vengono scartate (`includi_non_lette = yes` per tenerle)
- **Intervallo di date**: `dal` / `al`, estremi inclusi
- **Mittenti esclusi**: basta una parte dell'indirizzo (es. `noreply`, `@newsletter.it`)
- **Destinatari esclusi**: controlla To, Cc, Bcc e Delivered-To
- **Parole incluse**: l'email deve contenerne almeno una, oppure tutte (`tutte = yes`)
- **Parole escluse**: basta una per scartare l'email
- **Dove cercare**: oggetto e testo, oppure solo l'oggetto (`solo_oggetto = yes`)
- **Parole intere**: con `parole_intere = yes`, "promo" non scarta "promozione"
- **Jolly `*`**: `fattur*` trova fattura, fatture, fatturazione

## Risultato

- un file `.eml` per email (`formato = eml`), un unico `.mbox` (`formato = mbox`) o entrambi
- un riepilogo CSV (data, mittente, destinatari, oggetto, stato)

Le email già salvate in esecuzioni precedenti vengono saltate: si può rilanciare senza doppioni.
