CREATE TABLE IF NOT EXISTS remeasure_batches (
    code VARCHAR(40) PRIMARY KEY,
    reason VARCHAR(200) NOT NULL,
    state VARCHAR(9) NOT NULL CHECK (state IN ('pending','effective')),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS remeasure_readings (
    id VARCHAR(60) PRIMARY KEY,
    batch_code VARCHAR(40) NOT NULL,
    cast_code VARCHAR(30) NOT NULL,
    span_mm DOUBLE NOT NULL CHECK (span_mm > 0),
    depth_mm DOUBLE NOT NULL CHECK (depth_mm > 0),
    crown_mm DOUBLE NOT NULL CHECK (crown_mm > 0),
    heel_mm DOUBLE NOT NULL CHECK (heel_mm > 0),
    superseded INTEGER NOT NULL DEFAULT 0 CHECK (superseded IN (0,1)),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (batch_code) REFERENCES remeasure_batches(code),
    FOREIGN KEY (cast_code) REFERENCES teaching_casts(code)
);
