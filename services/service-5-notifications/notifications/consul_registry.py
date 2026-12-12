import logging
import os
import requests

logger = logging.getLogger(__name__)


def register_service():
    if os.getenv("CONSUL_ENABLED", "true").strip().lower() not in ("1", "true", "yes"):
        return False

    consul_host = os.getenv("CONSUL_HOST", "consul")
    consul_port = int(os.getenv("CONSUL_PORT", "8500"))
    service_name = os.getenv("SERVICE_NAME", "service-5-notifications")
    service_host = os.getenv("SERVICE_HOST", "s5-notifications")
    service_port = int(os.getenv("SERVICE_PORT", "8005"))
    service_id = os.getenv("SERVICE_ID", f"{service_name}-{service_host}-{service_port}")

    payload = {
        "ID": service_id,
        "Name": service_name,
        "Address": service_host,
        "Port": service_port,
        "Tags": [
            "unitrack",
            "notifications",
            "S5",
            "traefik.enable=true",
            "traefik.http.routers.s5-notifications.rule=PathPrefix(`/api/notifications`)",
            "traefik.http.routers.s5-notifications.entrypoints=web",
            f"traefik.http.services.s5-notifications.loadbalancer.server.port={service_port}",
        ],
        "Check": {
            "Name": "S5 Notifications health",
            "HTTP": f"http://{service_host}:{service_port}/health/",
            "Interval": "10s",
            "Timeout": "5s",
            "DeregisterCriticalServiceAfter": "1m",
        },
    }
    try:
        res = requests.put(
            f"http://{consul_host}:{consul_port}/v1/agent/service/register",
            json=payload,
            timeout=3,
        )
        res.raise_for_status()
        logger.info("[Consul] Registered %s (%s:%s)", service_id, service_host, service_port)
        return True
    except Exception as exc:
        logger.warning("[Consul] Registration skipped for S5: %s", exc)
        return False