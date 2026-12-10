-- Crea su WFM (MariaDB) un utente generico in sola lettura su tutto il database,
-- collegabile da qualsiasi host.
-- Da eseguire come root/amministratore, dopo aver sostituito:
--   NOME_DB  = database WFM (quello in [wfm] database di allocato.ini)
--   PASSWORD = password dell'utente (usarne una robusta: l'utente entra da qualsiasi host)
--
--   mysql -u root -p < crea_utente_readonly.sql

CREATE USER IF NOT EXISTS 'readonly'@'%' IDENTIFIED BY 'PASSWORD';

GRANT SELECT, SHOW VIEW ON NOME_DB.* TO 'readonly'@'%';

FLUSH PRIVILEGES;

SHOW GRANTS FOR 'readonly'@'%';
