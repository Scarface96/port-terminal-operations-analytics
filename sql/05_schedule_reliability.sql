-- How reliably each shipping line arrives against its published ETA.
SELECT
    line,
    COUNT(*)                                                                 AS vessel_calls,
    ROUND(AVG(ABS(julianday(ata) - julianday(eta)) * 24 <= 24), 4)           AS on_time_within_24h,
    ROUND(AVG((julianday(ata) - julianday(eta)) * 24), 1)                    AS avg_hours_late
FROM vessel_calls
GROUP BY line
ORDER BY on_time_within_24h;
