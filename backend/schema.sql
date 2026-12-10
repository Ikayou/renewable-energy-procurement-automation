CREATE TABLE IF NOT EXISTS scrape_runs (
    id uuid PRIMARY KEY,
    status text NOT NULL CHECK (status IN ('success', 'partial', 'failed')),
    failures jsonb NOT NULL,
    finished_at timestamptz NOT NULL DEFAULT clock_timestamp()
);

CREATE TABLE IF NOT EXISTS price_snapshots (
    run_id uuid NOT NULL REFERENCES scrape_runs(id),
    supplier text NOT NULL,
    model_number text NOT NULL,
    currency text NOT NULL,
    observed_at timestamptz NOT NULL,
    product jsonb NOT NULL,
    PRIMARY KEY (run_id, supplier, model_number, currency)
);

CREATE INDEX IF NOT EXISTS price_snapshots_model_time
    ON price_snapshots (model_number, observed_at DESC);
