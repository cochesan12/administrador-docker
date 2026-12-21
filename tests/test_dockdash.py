import pytest
from docker.errors import NotFound
from fastapi.testclient import TestClient

from dockdash import __main__ as launcher
from dockdash.main import app, get_client
from dockdash.service import format_ports, parse_stats

MiB = 1024 ** 2
RAW_STATS = {
    "cpu_stats": {"cpu_usage": {"total_usage": 200_000_000}, "system_cpu_usage": 2_000_000_000, "online_cpus": 4},
    "precpu_stats": {"cpu_usage": {"total_usage": 100_000_000}, "system_cpu_usage": 1_000_000_000},
    "memory_stats": {"usage": 300 * MiB, "limit": 1024 * MiB, "stats": {"inactive_file": 50 * MiB}},
    "networks": {"eth0": {"rx_bytes": 1000, "tx_bytes": 2000}, "eth1": {"rx_bytes": 500, "tx_bytes": 0}},
}


class FakeContainer:
    def __init__(self, cid, name, status="running", image="nginx:1.27", ports=None, health=None):
        self.short_id, self.name, self.status, self.ports = cid, name, status, ports or {}
        state = {"StartedAt": "2026-12-19T06:00:00Z"}
        if health:
            state["Health"] = {"Status": health}
        self.attrs = {"Config": {"Image": image}, "Created": "2026-12-01T10:00:00Z", "State": state}
        self.calls = []

    def stats(self, stream=False):
        return RAW_STATS

    def logs(self, tail=200, timestamps=True):
        return f"2026-12-19T07:00:00Z línea de log (tail={tail})\n".encode()

    def start(self):
        self.status = "running"; self.calls.append("start")

    def stop(self, timeout=10):
        self.status = "exited"; self.calls.append("stop")

    def restart(self, timeout=10):
        self.status = "running"; self.calls.append("restart")

    def reload(self):
        pass


class FakeImage:
    short_id, tags = "sha256:abcdef123456", ["nginx:1.27"]
    attrs = {"Size": 190 * MiB, "Created": "2026-11-01T00:00:00Z"}


class FakeClient:
    def __init__(self):
        self.items = [FakeContainer("aaa111", "web", ports={"80/tcp": [{"HostIp": "0.0.0.0", "HostPort": "8080"}]}, health="healthy"),
                      FakeContainer("bbb222", "db", status="exited", image="postgres:16", ports={"5432/tcp": None})]
        outer = self

        class Containers:
            def list(self, all=False):
                return [c for c in outer.items if all or c.status == "running"]

            def get(self, cid):
                for c in outer.items:
                    if cid in (c.short_id, c.name):
                        return c
                raise NotFound("No such container")

        self.containers = Containers()
        self.images = type("Images", (), {"list": lambda self: [FakeImage()]})()

    def version(self):
        return {"Version": "27.3.1"}


@pytest.fixture
def fake():
    client = FakeClient()
    app.dependency_overrides[get_client] = lambda: client
    yield client
    app.dependency_overrides.clear()


@pytest.fixture
def http(fake):
    return TestClient(app)


def test_parse_stats():
    s = parse_stats(RAW_STATS)
    assert s["cpu_percent"] == 40.0 and s["mem_usage"] == 250 * MiB and s["mem_percent"] == 24.41
    assert (s["net_rx"], s["net_tx"]) == (1500, 2000)
    assert parse_stats({})["cpu_percent"] == 0.0


def test_format_ports():
    assert format_ports({"80/tcp": [{"HostPort": "8080"}], "443/tcp": None}) == ["443/tcp", "8080→80/tcp"]
    assert format_ports(None) == []


def test_list_containers(http):
    everything = http.get("/api/containers").json()
    assert [c["name"] for c in everything] == ["web", "db"]
    assert everything[0]["ports"] == ["8080→80/tcp"] and everything[0]["health"] == "healthy"
    assert everything[1]["started_at"] is None
    assert [c["name"] for c in http.get("/api/containers", params={"all": False}).json()] == ["web"]


def test_stats_only_for_running_containers(http):
    data = http.get("/api/stats").json()
    assert list(data) == ["aaa111"] and data["aaa111"]["cpu_percent"] == 40.0


def test_logs_and_validation(http):
    assert "tail=50" in http.get("/api/containers/web/logs", params={"tail": 50}).json()["logs"]
    assert http.get("/api/containers/web/logs", params={"tail": 99999}).status_code == 422
    assert http.get("/api/containers/nope/logs").status_code == 404
    assert http.get("/api/containers/..%2Fetc/logs").status_code in (404, 422)


def test_actions(http, fake):
    assert http.post("/api/containers/db/start").json()["status"] == "running"
    assert http.post("/api/containers/web/stop").json()["status"] == "exited"
    assert http.post("/api/containers/web/restart").json()["status"] == "running"
    assert [c.calls for c in fake.items] == [["stop", "restart"], ["start"]]
    assert http.post("/api/containers/web/remove").status_code == 422  # solo start/stop/restart
    assert http.post("/api/containers/nope/start").status_code == 404


def test_images_and_info(http):
    assert http.get("/api/images").json() == [{"id": "abcdef123456", "tags": ["nginx:1.27"], "size": 190 * MiB,
                                               "created": "2026-11-01T00:00:00Z"}]
    info = http.get("/api/info").json()
    assert (info["docker_version"], info["containers"], info["running"], info["images"]) == ("27.3.1", 2, 1, 1)


def test_token_protects_the_api(http, monkeypatch):
    monkeypatch.setenv("DOCKDASH_TOKEN", "secreto")
    assert http.get("/api/containers").status_code == 401
    assert http.get("/api/containers", headers={"Authorization": "Bearer incorrecto"}).status_code == 401
    assert http.get("/api/containers", headers={"Authorization": "Bearer secreto"}).status_code == 200
    assert http.post("/api/containers/web/stop").status_code == 401


def test_frontend_is_served(http):
    assert "Docker Dashboard" in http.get("/").text
    assert http.get("/app.js").status_code == 200


def test_launcher_refuses_public_binding_without_token(monkeypatch, capsys):
    monkeypatch.delenv("DOCKDASH_TOKEN", raising=False)
    assert launcher.main(["--host", "0.0.0.0"]) == 2
    assert "DOCKDASH_TOKEN" in capsys.readouterr().err
