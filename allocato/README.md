# Allocato mensile

Genera `ALLOCATO_<MESE>_<ANNO>.xlsx` (es. `ALLOCATO_NOV_2026.xlsx`) (colonne `COD`, `QTA`): l'allocato WFM per articolo
degli ordini non ancora fatturati/spediti in Navision alla data limite.

## Installazione (una volta)

```
python3 -m pip install --user -r requirements.txt
copy allocato.ini.example allocato.ini   (poi compilare le connessioni)
```

Per NAV lo script usa `pymssql` (nessun driver da installare, utente e password SQL Server).
In alternativa, con `libreria = pyodbc` in `allocato.ini`, usa un driver ODBC: serve
`pip install pyodbc` e il driver indicato alla voce `driver`; permette anche
l'autenticazione Windows (`trusted_connection = yes`).

## Utente in sola lettura su WFM

`crea_utente_readonly.sql` crea su MariaDB l'utente generico `readonly`, in sola lettura
su tutto il database e collegabile da qualsiasi host. Prima di eseguirlo come
amministratore, sostituire nome del database e password:

```
mysql -u root -p < crea_utente_readonly.sql
```

## Uso mensile

```
python genera_allocato.py --data-limite 2026-10-01
```

`--data-limite` è il primo giorno escluso: 2026-10-01 produce `ALLOCATO_SET_2026.xlsx`
(lotti WFM con INSERT_TIME <= 2026-10-01 06:00, documenti NAV con Posting Date < 2026-10-01).
Senza parametro usa il 1° del mese corrente.

Per scegliere il nome del file (l'estensione `.xlsx` si può omettere):

```
python genera_allocato.py --data-limite 2026-12-01 --nome ALLOCATO_NOV_2026
```

La data di inizio ordini (fissa) e l'ora limite WFM sono in `allocato.ini`.
Un ordine con almeno una fattura o spedizione in NAV è considerato chiuso
(anche se fatturato solo in parte), come nel procedimento manuale.
