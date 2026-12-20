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

CREATE TABLE IF NOT EXISTS simulation_devices (
    device_id TEXT PRIMARY KEY,
    state_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS simulation_commands (
    device_id TEXT NOT NULL,
    request_id TEXT NOT NULL,
    action TEXT NOT NULL,
    PRIMARY KEY (device_id, request_id)
);
CREATE TABLE IF NOT EXISTS watering_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    device_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    reason TEXT NOT NULL,
    created_at TEXT NOT NULL,
    moisture REAL NOT NULL,
    duration_seconds REAL
);
CREATE INDEX IF NOT EXISTS watering_events_device ON watering_events(device_id, id DESC);

CREATE TABLE IF NOT EXISTS device_commands (
    command_id TEXT NOT NULL,
    device_id TEXT NOT NULL,
    action TEXT NOT NULL CHECK (action IN ('water', 'stop')),
    status TEXT NOT NULL CHECK (status IN ('queued', 'delivered', 'done', 'rejected', 'expired', 'cancelled')),
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    delivered_at TEXT,
    finished_at TEXT,
    reason TEXT,
    pump_seconds REAL,
    PRIMARY KEY (device_id, command_id)
);
CREATE INDEX IF NOT EXISTS device_commands_device ON device_commands(device_id, created_at DESC);

CREATE TABLE IF NOT EXISTS device_config (
    device_id TEXT PRIMARY KEY,
    config_json TEXT NOT NULL,
    version INTEGER NOT NULL,
    updated_at TEXT NOT NULL
);
