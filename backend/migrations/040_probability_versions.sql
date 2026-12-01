CREATE TABLE probability_versions (
    code text PRIMARY KEY,
    params jsonb NOT NULL,
    sample jsonb NOT NULL DEFAULT '[]'::jsonb,
    campus text REFERENCES school_campuses(code),
    is_active boolean NOT NULL DEFAULT false,
    registered_by text REFERENCES users(username),
    registered_at timestamptz NOT NULL DEFAULT now(),
    accepted_by text REFERENCES users(username),
    accepted_at timestamptz
);
CREATE UNIQUE INDEX probability_versions_single_operative
    ON probability_versions(is_active) WHERE is_active;
-- Bootstrap the baseline still in use before any candidate was registered.
INSERT INTO probability_versions(code,params,is_active)
VALUES ('BASE-1','{"smoothing": 1, "fallback_min": 5}'::jsonb,true);
CREATE TABLE model_backtests (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    candidate text NOT NULL REFERENCES probability_versions(code),
    operative text NOT NULL REFERENCES probability_versions(code),
    accepted boolean NOT NULL,
    report jsonb NOT NULL,
    run_by text NOT NULL REFERENCES users(username),
    ran_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE model_acceptances (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    previous text NOT NULL REFERENCES probability_versions(code),
    accepted text NOT NULL REFERENCES probability_versions(code),
    backtest bigint NOT NULL REFERENCES model_backtests(id),
    approved_by text NOT NULL REFERENCES users(username),
    accepted_at timestamptz NOT NULL DEFAULT now()
);
