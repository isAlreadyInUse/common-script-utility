-- Crea su WFM (MariaDB) un utente in sola lettura per genera_allocato.py.
-- Da eseguire come root/amministratore, dopo aver sostituito:
--   NOME_DB   = database WFM (quello in [wfm] database di allocato.ini)
--   PASSWORD  = password dell'utente
--   '192.168.%' = rete da cui ci si collega ('%' = da qualsiasi host)
--
--   mysql -u root -p < crea_utente_readonly.sql

CREATE USER IF NOT EXISTS 'allocato_ro'@'192.168.%' IDENTIFIED BY 'PASSWORD';

-- Solo le tabelle usate dalla query dell'allocato
GRANT SELECT ON NOME_DB.rss_sale_ord          TO 'allocato_ro'@'192.168.%';
GRANT SELECT ON NOME_DB.rss_sale_ord_details  TO 'allocato_ro'@'192.168.%';
GRANT SELECT ON NOME_DB.rss_sale_ord_lots     TO 'allocato_ro'@'192.168.%';
GRANT SELECT ON NOME_DB.rss_production_plan   TO 'allocato_ro'@'192.168.%';

-- In alternativa, lettura su tutto il database (al posto delle 4 righe sopra):
-- GRANT SELECT, SHOW VIEW ON NOME_DB.* TO 'allocato_ro'@'192.168.%';

FLUSH PRIVILEGES;

SHOW GRANTS FOR 'allocato_ro'@'192.168.%';
