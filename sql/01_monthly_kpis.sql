-- Monthly terminal KPIs, grouped by the month each vessel arrived.
-- Berth occupancy = berth hours of those vessels / hours available on all berths that month.
WITH calls AS (
    SELECT
        strftime('%Y-%m', ata)                                           AS month,
        (julianday(berth_start) - julianday(ata)) * 24                   AS hours_to_berth,
        (julianday(atd) - julianday(ata)) * 24                           AS turnaround_hours,
        (julianday(atd) - julianday(berth_start)) * 24                   AS berth_hours,
        (julianday(ops_end) - julianday(ops_start)) * 24                 AS ops_hours,
        cranes,
        moves_discharge + moves_load                                     AS moves
    FROM vessel_calls
),
month_hours AS (
    SELECT month,
           (julianday(date(month || '-01', '+1 month')) - julianday(month || '-01')) * 24 AS hours
    FROM (SELECT DISTINCT month FROM calls)
)
SELECT
    c.month,
    COUNT(*)                                                             AS vessel_calls,
    SUM(c.moves)                                                         AS moves,
    ROUND(SUM(c.berth_hours) / (mh.hours * (SELECT COUNT(*) FROM berths)), 4) AS berth_occupancy,
    ROUND(AVG(c.hours_to_berth), 1)                                      AS avg_hours_to_berth,
    ROUND(AVG(c.turnaround_hours), 1)                                    AS avg_turnaround_hours,
    ROUND(SUM(c.moves) / SUM(c.cranes * c.ops_hours), 1)                 AS moves_per_crane_hour
FROM calls c
JOIN month_hours mh USING (month)
GROUP BY c.month
ORDER BY c.month;
