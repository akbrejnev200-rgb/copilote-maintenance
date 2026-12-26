-- Table d'entraînement : les variables et la cible côte à côte, sans les bords de l'année.
--   Début : on écarte les heures qui n'ont pas 24 relevés d'historique.
--   Fin   : on écarte les dernières 24 heures, car on ne sait pas ce qui se passe ensuite.
-- Une ligne toutes les 3 heures (0 h, 3 h, 6 h...) : deux heures voisines sont presque identiques.
-- Les moyennes et les erreurs, elles, sont calculées sur tous les relevés horaires.

CREATE OR REPLACE TABLE entrainement AS
SELECT v.* EXCLUDE (releves_24h),
       c.* EXCLUDE (machine_id, date_heure)
FROM variables v
JOIN cible c USING (machine_id, date_heure)
WHERE v.releves_24h = 24
  AND hour(v.date_heure) % 3 = 0
  AND v.date_heure <= (SELECT max(date_heure) FROM telemetry) - INTERVAL 24 HOUR
ORDER BY v.machine_id, v.date_heure;
