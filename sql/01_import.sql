-- Importe les 5 fichiers CSV dans DuckDB, une table par fichier.
-- La variable « dossier » est fournie par src/features/importer.py.
-- Les types sont écrits à la main : une valeur illisible arrête l'import au lieu de passer inaperçue.

CREATE OR REPLACE TABLE telemetry AS
SELECT datetime AS date_heure, machineID AS machine_id, volt, rotate, pressure, vibration
FROM read_csv(getvariable('dossier') || '/PdM_telemetry.csv', header = true, columns = {
    'datetime': 'TIMESTAMP', 'machineID': 'INTEGER',
    'volt': 'DOUBLE', 'rotate': 'DOUBLE', 'pressure': 'DOUBLE', 'vibration': 'DOUBLE'
});

CREATE OR REPLACE TABLE errors AS
SELECT datetime AS date_heure, machineID AS machine_id, errorID AS erreur
FROM read_csv(getvariable('dossier') || '/PdM_errors.csv', header = true, columns = {
    'datetime': 'TIMESTAMP', 'machineID': 'INTEGER', 'errorID': 'VARCHAR'
});

CREATE OR REPLACE TABLE maint AS
SELECT datetime AS date_heure, machineID AS machine_id, comp AS composant
FROM read_csv(getvariable('dossier') || '/PdM_maint.csv', header = true, columns = {
    'datetime': 'TIMESTAMP', 'machineID': 'INTEGER', 'comp': 'VARCHAR'
});

CREATE OR REPLACE TABLE failures AS
SELECT datetime AS date_heure, machineID AS machine_id, failure AS composant
FROM read_csv(getvariable('dossier') || '/PdM_failures.csv', header = true, columns = {
    'datetime': 'TIMESTAMP', 'machineID': 'INTEGER', 'failure': 'VARCHAR'
});

CREATE OR REPLACE TABLE machines AS
SELECT machineID AS machine_id, model AS modele, age
FROM read_csv(getvariable('dossier') || '/PdM_machines.csv', header = true, columns = {
    'machineID': 'INTEGER', 'model': 'VARCHAR', 'age': 'INTEGER'
});
