-- Variables : ce que l'on sait d'une machine à l'heure de la prédiction, et rien de plus.
-- Une ligne par machine et par heure. Chaque fenêtre s'arrête à l'heure de la ligne, jamais après.

CREATE OR REPLACE TABLE variables AS
WITH erreurs AS (
    SELECT machine_id, date_heure,
           count(*) FILTER (erreur = 'error1') AS error1,
           count(*) FILTER (erreur = 'error2') AS error2,
           count(*) FILTER (erreur = 'error3') AS error3,
           count(*) FILTER (erreur = 'error4') AS error4,
           count(*) FILTER (erreur = 'error5') AS error5
    FROM errors
    GROUP BY machine_id, date_heure
),
glissantes AS (
    SELECT t.machine_id, t.date_heure,
           avg(volt)      OVER h3  AS volt_moy_3h,
           avg(rotate)    OVER h3  AS rotate_moy_3h,
           avg(pressure)  OVER h3  AS pressure_moy_3h,
           avg(vibration) OVER h3  AS vibration_moy_3h,
           avg(volt)      OVER h24 AS volt_moy_24h,
           avg(rotate)    OVER h24 AS rotate_moy_24h,
           avg(pressure)  OVER h24 AS pressure_moy_24h,
           avg(vibration) OVER h24 AS vibration_moy_24h,
           coalesce(sum(error1) OVER h24, 0)::INTEGER AS error1_24h,
           coalesce(sum(error2) OVER h24, 0)::INTEGER AS error2_24h,
           coalesce(sum(error3) OVER h24, 0)::INTEGER AS error3_24h,
           coalesce(sum(error4) OVER h24, 0)::INTEGER AS error4_24h,
           coalesce(sum(error5) OVER h24, 0)::INTEGER AS error5_24h,
           -- Sert à écarter les premières heures, où la fenêtre de 24 h est incomplète.
           count(*) OVER h24 AS releves_24h
    FROM telemetry t
    LEFT JOIN erreurs e USING (machine_id, date_heure)
    -- 24 relevés = celui de l'heure de la prédiction + les 23 précédents.
    WINDOW h3  AS (PARTITION BY t.machine_id ORDER BY t.date_heure
                   RANGE BETWEEN INTERVAL 2 HOUR PRECEDING AND CURRENT ROW),
           h24 AS (PARTITION BY t.machine_id ORDER BY t.date_heure
                   RANGE BETWEEN INTERVAL 23 HOUR PRECEDING AND CURRENT ROW)
)
-- ASOF JOIN prend, pour chaque pièce, le dernier remplacement déjà fait à l'heure de la prédiction.
SELECT g.*,
       date_diff('hour', m1.date_heure, g.date_heure) / 24.0 AS age_comp1_jours,
       date_diff('hour', m2.date_heure, g.date_heure) / 24.0 AS age_comp2_jours,
       date_diff('hour', m3.date_heure, g.date_heure) / 24.0 AS age_comp3_jours,
       date_diff('hour', m4.date_heure, g.date_heure) / 24.0 AS age_comp4_jours,
       machines.modele,
       machines.age AS age_machine_annees
FROM glissantes g
ASOF LEFT JOIN (FROM maint WHERE composant = 'comp1') m1
    ON g.machine_id = m1.machine_id AND g.date_heure >= m1.date_heure
ASOF LEFT JOIN (FROM maint WHERE composant = 'comp2') m2
    ON g.machine_id = m2.machine_id AND g.date_heure >= m2.date_heure
ASOF LEFT JOIN (FROM maint WHERE composant = 'comp3') m3
    ON g.machine_id = m3.machine_id AND g.date_heure >= m3.date_heure
ASOF LEFT JOIN (FROM maint WHERE composant = 'comp4') m4
    ON g.machine_id = m4.machine_id AND g.date_heure >= m4.date_heure
LEFT JOIN machines ON machines.machine_id = g.machine_id;
