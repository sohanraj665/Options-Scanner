import app.api.health as health_module


async def test_live_ok(client):
    r = await client.get("/health/live")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["time"].endswith("Z") or "+00:00" in body["time"]


async def test_ready_reports_503_when_dependencies_down(client):
    r = await client.get("/health/ready")
    assert r.status_code == 503
    body = r.json()
    assert body["status"] == "degraded"
    assert body["components"]["database"]["status"] == "error"
    assert body["components"]["redis"]["status"] == "error"


async def test_ready_ok_when_probes_succeed(client, monkeypatch):
    async def fake_db(_engine):
        return {"timescaledb": "2.17.2", "migration_revision": "0001"}

    async def fake_redis(_client):
        return {"redis_version": "7.4"}

    monkeypatch.setattr(health_module, "check_database", fake_db)
    monkeypatch.setattr(health_module, "check_redis", fake_redis)

    r = await client.get("/health/ready")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["components"]["database"]["detail"]["timescaledb"] == "2.17.2"
