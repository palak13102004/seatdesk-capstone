-- R1: non-cancelled booking totals for each route.
SELECT r.origin,
       r.destination,
       COUNT(b.id) AS bookings,
       COALESCE(SUM(b.seats), 0) AS seats,
       COALESCE(SUM(b.amount_inr), 0) AS amount_inr
FROM routes AS r
JOIN trips AS t ON t.route_id = r.id
LEFT JOIN bookings AS b
  ON b.trip_id = t.id AND b.status <> 'cancelled'
GROUP BY r.id, r.origin, r.destination;

-- R2: bus types with more than INR 60,000 in non-cancelled bookings.
SELECT t.bus_type,
       SUM(b.amount_inr) AS amount_inr
FROM trips AS t
JOIN bookings AS b ON b.trip_id = t.id
WHERE b.status <> 'cancelled'
GROUP BY t.bus_type
HAVING SUM(b.amount_inr) > 60000;

-- R3: trips that have no booking of any status.
SELECT t.id,
       r.origin,
       r.destination,
       COUNT(b.id) AS bookings
FROM trips AS t
JOIN routes AS r ON r.id = t.route_id
LEFT JOIN bookings AS b ON b.trip_id = t.id
GROUP BY t.id, r.origin, r.destination
HAVING COUNT(b.id) = 0;

-- R4: held bookings created before the stale-hold cutoff.
SELECT id, created_at
FROM bookings
WHERE status = 'held'
  AND created_at < '2026-12-01 08:45:00';

-- R5: entry counts and sums by ledger type.
SELECT entry_type,
       COUNT(*) AS entries,
       SUM(amount_inr) AS amount_inr
FROM ledger
GROUP BY entry_type;
