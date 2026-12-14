-- Productivity and service time by vessel class.
SELECT
    vessel_class,
    COUNT(*)                                                                         AS vessel_calls,
    ROUND(AVG(moves_discharge + moves_load), 0)                                      AS avg_moves,
    ROUND(AVG(cranes), 1)                                                            AS avg_cranes,
    ROUND(SUM(moves_discharge + moves_load)
          / SUM(cranes * (julianday(ops_end) - julianday(ops_start)) * 24), 1)        AS moves_per_crane_hour,
    ROUND(AVG((julianday(berth_start) - julianday(ata)) * 24), 1)                    AS avg_hours_to_berth,
    ROUND(AVG((julianday(atd) - julianday(ata)) * 24), 1)                            AS avg_turnaround_hours,
    ROUND(SUM(weather_delay_hours), 0)                                               AS weather_delay_hours
FROM vessel_calls
GROUP BY vessel_class
ORDER BY avg_moves;
