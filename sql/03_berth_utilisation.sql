-- How hard each berth works over the year.
SELECT
    b.berth_id,
    b.max_vessel_class,
    COUNT(v.call_id)                                                         AS vessel_calls,
    ROUND(SUM((julianday(v.atd) - julianday(v.berth_start)) * 24)
          / ((julianday('2026-01-01') - julianday('2025-01-01')) * 24), 4)   AS occupancy,
    SUM(v.moves_discharge + v.moves_load)                                    AS moves
FROM berths b
LEFT JOIN vessel_calls v USING (berth_id)
GROUP BY b.berth_id, b.max_vessel_class
ORDER BY b.berth_id;
