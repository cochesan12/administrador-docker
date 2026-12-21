"""Transformación de los objetos del SDK de Docker a datos simples para la API."""
from __future__ import annotations


def parse_stats(raw: dict) -> dict:
    """CPU %, memoria y red a partir de una lectura de `container.stats(stream=False)`."""
    cpu, pre = raw.get("cpu_stats", {}), raw.get("precpu_stats", {})
    cpu_delta = cpu.get("cpu_usage", {}).get("total_usage", 0) - pre.get("cpu_usage", {}).get("total_usage", 0)
    system_delta = cpu.get("system_cpu_usage", 0) - pre.get("system_cpu_usage", 0)
    cpus = cpu.get("online_cpus") or len(cpu.get("cpu_usage", {}).get("percpu_usage") or []) or 1
    cpu_percent = cpu_delta / system_delta * cpus * 100 if cpu_delta > 0 and system_delta > 0 else 0.0

    memory = raw.get("memory_stats", {})
    mem_stats = memory.get("stats", {})
    cache = mem_stats.get("inactive_file", mem_stats.get("cache", 0))  # cgroup v2 / v1
    usage, limit = max(memory.get("usage", 0) - cache, 0), memory.get("limit", 0)
    networks = (raw.get("networks") or {}).values()
    return {
        "cpu_percent": round(cpu_percent, 2),
        "mem_usage": usage,
        "mem_limit": limit,
        "mem_percent": round(usage / limit * 100, 2) if limit else 0.0,
        "net_rx": sum(n.get("rx_bytes", 0) for n in networks),
        "net_tx": sum(n.get("tx_bytes", 0) for n in networks),
    }


def format_ports(ports: dict | None) -> list[str]:
    result = []
    for container_port, bindings in (ports or {}).items():
        if not bindings:
            result.append(container_port)
        for b in bindings or []:
            result.append(f"{b.get('HostPort')}→{container_port}")
    return sorted(set(result))


def summarize_container(c) -> dict:
    state = c.attrs.get("State", {})
    return {
        "id": c.short_id,
        "name": c.name,
        "image": c.attrs.get("Config", {}).get("Image", ""),
        "status": c.status,
        "health": (state.get("Health") or {}).get("Status"),
        "started_at": state.get("StartedAt") if c.status == "running" else None,
        "created": c.attrs.get("Created"),
        "ports": format_ports(c.ports),
    }


def summarize_image(image) -> dict:
    return {
        "id": image.short_id.replace("sha256:", ""),
        "tags": image.tags or ["<sin etiqueta>"],
        "size": image.attrs.get("Size", 0),
        "created": image.attrs.get("Created"),
    }
