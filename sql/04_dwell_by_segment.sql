-- Import container dwell time by segment. Free storage is 3 days; after that boxes pay storage.
WITH boxes AS (
    SELECT
        cargo_type,
        inland_mode,
        customs_hold,
        size_ft / 20.0                                                  AS teu,
        julianday(gate_out_at) - julianday(discharged_at)               AS dwell_days
    FROM import_containers
)
SELECT
    cargo_type,
    inland_mode,
    CASE customs_hold WHEN 1 THEN 'Held' ELSE 'Not held' END            AS customs,
    COUNT(*)                                                            AS containers,
    ROUND(AVG(dwell_days), 2)                                           AS avg_dwell_days,
    ROUND(AVG(dwell_days > 3), 4)                                       AS share_over_free_days,
    ROUND(AVG(dwell_days > 7), 4)                                       AS share_over_7_days,
    ROUND(SUM(teu * dwell_days) / SUM(SUM(teu * dwell_days)) OVER (), 4) AS share_of_yard_teu_days
FROM boxes
GROUP BY cargo_type, inland_mode, customs_hold
ORDER BY share_of_yard_teu_days DESC;
