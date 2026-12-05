import logging
import os
import requests

logger = logging.getLogger(__name__)


def register_service():
    if os.getenv("CONSUL_ENABLED", "true").strip().lower() not in ("1", "true", "yes"):
        return False

    consul_host = os.getenv("CONSUL_HOST", "consul")
    consul_port = int(os.getenv("CONSUL_PORT", "8500"))
    service_name = os.getenv("SERVICE_NAME", "service-1-auth")
    service_host = os.getenv("SERVICE_HOST", "s1-auth")
    service_port = int(os.getenv("SERVICE_PORT", "8001"))
    service_id = os.getenv("SERVICE_ID", f"{service_name}-{service_host}-{service_port}")

    payload = {
        "ID": service_id,
        "Name": service_name,
        "Address": service_host,
        "Port": service_port,
        "Tags": [
            "unitrack",
            "auth",
            "S1",
            "traefik.enable=true",
            "traefik.http.routers.s1-auth.rule=PathPrefix(`/api/auth`)",
            "traefik.http.routers.s1-auth.entrypoints=web",
            f"traefik.http.services.s1-auth.loadbalancer.server.port={service_port}",
        ],
        "Check": {
            "Name": "S1 Auth health",
            "HTTP": f"http://{service_host}:{service_port}/health/",
            "Interval": "10s",
            "Timeout": "3s",
            "DeregisterCriticalServiceAfter": "1m",
        },
    }
    try:
        resp = requests.put(
            f"http://{consul_host}:{consul_port}/v1/agent/service/register",
            json=payload,
            timeout=3,
        )
        resp.raise_for_status()
        logger.info("Consul: registered %s (%s:%s)", service_id, service_host, service_port)
        return True
    except Exception as exc:
        logger.warning("Consul registration skipped for S1: %s", exc)
        return False
