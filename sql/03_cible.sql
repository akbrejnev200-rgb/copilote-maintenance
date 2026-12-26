-- Cible : ce qui se passe dans les 24 heures APRÈS la prédiction. Seul fichier qui regarde le futur.
-- Une panne à l'heure même de la prédiction ne compte pas : il est trop tard pour la prédire.

CREATE OR REPLACE TABLE cible AS
SELECT t.machine_id, t.date_heure,
       (count(f.composant) > 0)::INTEGER                      AS panne_24h,
       (count(*) FILTER (f.composant = 'comp1') > 0)::INTEGER AS panne_comp1_24h,
       (count(*) FILTER (f.composant = 'comp2') > 0)::INTEGER AS panne_comp2_24h,
       (count(*) FILTER (f.composant = 'comp3') > 0)::INTEGER AS panne_comp3_24h,
       (count(*) FILTER (f.composant = 'comp4') > 0)::INTEGER AS panne_comp4_24h
FROM telemetry t
LEFT JOIN failures f
    ON f.machine_id = t.machine_id
   AND f.date_heure >  t.date_heure
   AND f.date_heure <= t.date_heure + INTERVAL 24 HOUR
GROUP BY t.machine_id, t.date_heure;
