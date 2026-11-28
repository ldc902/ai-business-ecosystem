from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_railway_runtime_uses_one_api_replica_in_singapore():
    config = (ROOT / ".railway" / "railway.ts").read_text(encoding="utf-8")

    assert 'replicas: { "asia-southeast1-eqsg3a": 1 }' in config
    assert 'region: "asia-southeast1-eqsg3a"' in config
    assert "replicas: 2" not in config


def test_railway_runtime_mounts_the_database_on_persistent_storage():
    config = (ROOT / ".railway" / "railway.ts").read_text(encoding="utf-8")

    assert 'volume("ai-business-ecosystem-state"' in config
    assert '"/app/data": state' in config
    assert 'DATABASE_PATH: "/app/data/ai_company.sqlite3"' in config


def test_railway_runtime_starts_embedded_worker_in_demo_mode():
    config = (ROOT / ".railway" / "railway.ts").read_text(encoding="utf-8")

    assert 'EMBEDDED_WORKER_ENABLED: "true"' in config
    assert 'DEMO_MODE: "true"' in config
    assert 'healthcheck: "/ready"' in config
    assert 'LIVE_PROVIDER_BILLING_LIMITS_CONFIRMED: "false"' in config
    assert 'LIVE_DATA_SHARING_REVIEW_CONFIRMED: "false"' in config
    assert "APP_API_KEY" not in config
