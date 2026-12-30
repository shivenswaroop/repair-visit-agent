-- Tomorrow's schedule by technician (demo query)
SELECT
    t.name AS technician,
    s.slot,
    c.name AS customer,
    c.phone,
    v.appliance,
    v.confirmation_status,
    s.source,
    s.reason
FROM schedule s
JOIN technicians t ON t.id = s.technician_id
JOIN visits v ON v.id = s.visit_id
JOIN customers c ON c.id = v.customer_id
WHERE s.visit_date = DATE '2026-12-30'
ORDER BY t.name, s.slot;
