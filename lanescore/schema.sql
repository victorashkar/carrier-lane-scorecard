-- Money columns are whole cents. Dates are ISO text, which sorts correctly.
CREATE TABLE carriers (
    carrier_id   TEXT PRIMARY KEY,
    name         TEXT NOT NULL,
    fuel_bp      INTEGER NOT NULL CHECK (fuel_bp >= 0),
    min_density  INTEGER NOT NULL CHECK (min_density > 0)
);

CREATE TABLE accessorials (
    carrier_id   TEXT NOT NULL REFERENCES carriers,
    code         TEXT NOT NULL,
    charge_cents INTEGER NOT NULL CHECK (charge_cents >= 0),
    PRIMARY KEY (carrier_id, code)
);

-- One row per carrier, lane, start date and weight break.
CREATE TABLE rates (
    carrier_id       TEXT NOT NULL REFERENCES carriers,
    origin           TEXT NOT NULL,
    dest             TEXT NOT NULL,
    valid_from       TEXT NOT NULL,
    valid_to         TEXT NOT NULL,
    min_weight_lb    INTEGER NOT NULL CHECK (min_weight_lb >= 0),
    cents_per_cwt    INTEGER NOT NULL CHECK (cents_per_cwt > 0),
    min_charge_cents INTEGER NOT NULL CHECK (min_charge_cents >= 0),
    transit_days     INTEGER NOT NULL CHECK (transit_days > 0),
    CHECK (valid_from <= valid_to),
    PRIMARY KEY (carrier_id, origin, dest, valid_from, min_weight_lb)
);

-- How many shipments a week each carrier agreed to take. Optional.
CREATE TABLE capacity (
    carrier_id         TEXT PRIMARY KEY REFERENCES carriers,
    shipments_per_week INTEGER NOT NULL CHECK (shipments_per_week >= 0)
);

-- A carrier's fuel table: base_bp at the base diesel price, plus step_bp for every
-- full step_mills above it (fewer below). Optional; without it fuel_bp applies.
CREATE TABLE fuel_schedules (
    carrier_id        TEXT PRIMARY KEY REFERENCES carriers,
    base_diesel_mills INTEGER NOT NULL CHECK (base_diesel_mills > 0),
    base_bp           INTEGER NOT NULL CHECK (base_bp >= 0),
    step_mills        INTEGER NOT NULL CHECK (step_mills > 0),
    step_bp           INTEGER NOT NULL CHECK (step_bp >= 0)
);

-- Average diesel price per gallon, published each Monday for that week.
CREATE TABLE diesel_prices (
    week_start TEXT PRIMARY KEY,
    mills      INTEGER NOT NULL CHECK (mills > 0)
);

CREATE TABLE holidays (day TEXT PRIMARY KEY);

CREATE TABLE shipments (
    shipment_id      TEXT PRIMARY KEY,
    carrier_id       TEXT NOT NULL REFERENCES carriers,
    origin           TEXT NOT NULL,
    dest             TEXT NOT NULL,
    ship_date        TEXT NOT NULL,
    promised_date    TEXT NOT NULL,
    delivered_date   TEXT,               -- NULL while in transit
    weight_lb        INTEGER NOT NULL CHECK (weight_lb > 0),
    volume_ft3       INTEGER NOT NULL CHECK (volume_ft3 > 0),
    pieces_ordered   INTEGER NOT NULL CHECK (pieces_ordered > 0),
    pieces_delivered INTEGER CHECK (pieces_delivered >= 0),
    accessorials     TEXT NOT NULL DEFAULT '',  -- codes joined with ';'
    exception_code   TEXT NOT NULL DEFAULT '',  -- reason for a delay, if recorded
    CHECK (promised_date >= ship_date),
    CHECK (delivered_date IS NULL OR delivered_date >= ship_date)
);

CREATE INDEX shipments_by_lane ON shipments (origin, dest, carrier_id);

CREATE TABLE invoices (
    invoice_id   TEXT PRIMARY KEY,
    shipment_id  TEXT NOT NULL,          -- may name a shipment we never made
    carrier_id   TEXT NOT NULL REFERENCES carriers,
    billed_cents INTEGER NOT NULL
);
