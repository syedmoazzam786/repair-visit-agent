CREATE TABLE IF NOT EXISTS customers (id text PRIMARY KEY, do_not_call boolean NOT NULL DEFAULT false);
CREATE TABLE IF NOT EXISTS technicians (id text PRIMARY KEY);
CREATE TABLE IF NOT EXISTS visits (id text PRIMARY KEY, customer_id text NOT NULL REFERENCES customers(id), technician_id text NOT NULL REFERENCES technicians(id), visit_date date NOT NULL, slot time NOT NULL);
CREATE TABLE IF NOT EXISTS waiting_list (customer_id text PRIMARY KEY REFERENCES customers(id), priority int NOT NULL UNIQUE, status text NOT NULL, opted_in boolean NOT NULL);
CREATE TABLE IF NOT EXISTS call_responses (visit_id text REFERENCES visits(id), attempt int, key text, status text NOT NULL, PRIMARY KEY(visit_id,attempt));
CREATE TABLE IF NOT EXISTS final_schedule (visit_id text PRIMARY KEY REFERENCES visits(id), technician_id text NOT NULL REFERENCES technicians(id), visit_date date NOT NULL, slot time NOT NULL CHECK(slot IN ('10:00','11:00','14:00','15:00')), status text NOT NULL, UNIQUE(technician_id,visit_date,slot));
-- Demo query: include held slots explicitly so dispatchers don't confuse them with confirmed.
-- SELECT technician_id, slot, visit_id, status FROM final_schedule WHERE visit_date=CURRENT_DATE+1 ORDER BY technician_id, slot;
