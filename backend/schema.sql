CREATE TABLE IF NOT EXISTS readings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    device_id TEXT NOT NULL,
    sample_id TEXT NOT NULL,
    soil_moisture REAL NOT NULL CHECK (soil_moisture BETWEEN 0 AND 100),
    water_level TEXT NOT NULL CHECK (water_level IN ('ok', 'low')),
    pump_running INTEGER NOT NULL CHECK (pump_running IN (0, 1)),
    source TEXT NOT NULL CHECK (source IN ('simulated', 'device')),
    measured_at TEXT NOT NULL,
    received_at TEXT NOT NULL,
    UNIQUE (device_id, sample_id)
);
CREATE INDEX IF NOT EXISTS readings_device_time
ON readings (device_id, measured_at DESC, id DESC);

CREATE TABLE IF NOT EXISTS cultivation_profiles (
    device_id TEXT PRIMARY KEY,
    profile_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
