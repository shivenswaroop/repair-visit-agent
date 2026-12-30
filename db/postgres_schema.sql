-- Relational store: customers, visits, technicians, waiting list,
-- call responses, and the final schedule. Slot uniqueness is enforced here.

CREATE TABLE IF NOT EXISTS technicians (
    id              TEXT PRIMARY KEY,
    name            TEXT NOT NULL,
    phone           TEXT NOT NULL,
    skills          TEXT[] NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS customers (
    id              TEXT PRIMARY KEY,
    name            TEXT NOT NULL,
    phone           TEXT NOT NULL UNIQUE,
    language        TEXT NOT NULL DEFAULT 'en',
    address         TEXT NOT NULL,
    do_not_call     BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE IF NOT EXISTS visits (
    id                  TEXT PRIMARY KEY,
    customer_id         TEXT NOT NULL REFERENCES customers(id),
    technician_id       TEXT REFERENCES technicians(id),
    visit_date          DATE NOT NULL,
    slot                TEXT NOT NULL,
    appliance           TEXT NOT NULL,
    status              TEXT NOT NULL DEFAULT 'booked',
    confirmation_status TEXT NOT NULL DEFAULT 'pending',
    notes               TEXT
);

-- Active bookings only: a cancelled visit must free the technician slot.
CREATE UNIQUE INDEX IF NOT EXISTS uniq_active_technician_slot
    ON visits (technician_id, visit_date, slot)
    WHERE technician_id IS NOT NULL
      AND status <> 'cancelled'
      AND confirmation_status NOT IN ('cancelled', 'do_not_call');

CREATE TABLE IF NOT EXISTS waiting_list (
    id              TEXT PRIMARY KEY,
    customer_id     TEXT NOT NULL REFERENCES customers(id),
    preferred_slot  TEXT,
    appliance       TEXT NOT NULL,
    priority        INTEGER NOT NULL DEFAULT 100,
    status          TEXT NOT NULL DEFAULT 'waiting'
);

CREATE TABLE IF NOT EXISTS call_responses (
    id              BIGSERIAL PRIMARY KEY,
    visit_id        TEXT REFERENCES visits(id),
    customer_id     TEXT NOT NULL REFERENCES customers(id),
    channel         TEXT NOT NULL DEFAULT 'ivr',
    raw_input       TEXT,
    dtmf            TEXT,
    outcome         TEXT NOT NULL,
    agent_message   TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS schedule (
    id              BIGSERIAL PRIMARY KEY,
    visit_id        TEXT NOT NULL REFERENCES visits(id),
    technician_id   TEXT NOT NULL REFERENCES technicians(id),
    visit_date      DATE NOT NULL,
    slot            TEXT NOT NULL,
    source          TEXT NOT NULL,
    reason          TEXT NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (technician_id, visit_date, slot),
    UNIQUE (visit_id)
);

CREATE INDEX IF NOT EXISTS idx_visits_date ON visits (visit_date);
CREATE INDEX IF NOT EXISTS idx_call_responses_customer ON call_responses (customer_id);
CREATE INDEX IF NOT EXISTS idx_schedule_tech_date ON schedule (technician_id, visit_date);
