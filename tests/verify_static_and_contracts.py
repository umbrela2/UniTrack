#!/usr/bin/env python3
"""
Static syntax, encoding, security, and cross-service contract verification suite.
Runs without Docker/Django to validate all modified files across S1-S6, frontend, and infra.
"""
from pathlib import Path
import py_compile
import re
import sys

ROOT = Path(__file__).resolve().parent.parent


def check_python_syntax():
    py_files = list((ROOT / "services").rglob("*.py")) + list((ROOT / "tests").rglob("*.py"))
    errors = []
    for path in py_files:
        try:
            py_compile.compile(str(path), doraise=True)
        except py_compile.PyCompileError as exc:
            errors.append(f"{path}: {exc}")
    assert not errors, "Python syntax errors:\n" + "\n".join(errors)
    print(f"[PASS] Compiled {len(py_files)} Python files with 0 syntax errors.")


def check_requirements_utf8():
    req_files = list((ROOT / "services").glob("*/requirements.txt"))
    assert len(req_files) == 6, f"Expected 6 requirements.txt, found {len(req_files)}"
    for req in req_files:
        raw = req.read_bytes()
        assert not raw.startswith(b"\xff\xfe") and not raw.startswith(b"\xfe\xff"), f"UTF-16 BOM found in {req}"
        assert b"\x00" not in raw, f"Null bytes found in {req}"
        req.read_text(encoding="utf-8")
    print("[PASS] All 6 requirements.txt files are valid UTF-8 with no null bytes.")


def check_frontend_real_data_policy():
    html = (ROOT / "frontend" / "unitrack.html").read_text(encoding="utf-8")
    forbidden_patterns = [
        (r"127\.0\.0\.1:800[1-6]", "Hardcoded localhost microservice port"),
        (r"SHARED_JWT_SECRET", "Hardcoded JWT secret in frontend"),
        (r"createSignedDemoJwt", "Client-side demo JWT generator"),
        (r"quickLogin", "Demo quick-login bypass"),
        (r"HAOUCHINE Sara", "Hardcoded demo student name"),
        (r"GL-8492", "Hardcoded demo attendance code"),
        (r"UniTrack2026!", "Hardcoded demo password"),
        (r"Mode Démo", "Demo fallback message"),
    ]
    violations = []
    for pattern, desc in forbidden_patterns:
        if re.search(pattern, html):
            violations.append(f"{desc} ({pattern})")
    assert not violations, "Frontend real-data policy violations:\n" + "\n".join(violations)
    for route in ("/api/auth", "/api/users", "/api/academic", "/api/attendance/v1", "/api/notifications", "/api/statistics", "/api/reports"):
        assert route in html, f"Missing Traefik gateway route {route} in unitrack.html"
    print("[PASS] Frontend unitrack.html passes strict real-data policy & Traefik gateway routing.")


def check_docker_compose_and_isolation():
    compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    for expected in (
        "auth_db", "users_db", "academic_db", "attendance_db", "notifications_db", "statistics_db",
        "traefik:", "rabbitmq:", "consul:", "frontend:",
        "s1-auth:", "s2-users:", "s3-academic:", "s4-attendance:", "s5-notifications:", "s6-reports:",
        "s2-consumer:", "s4-consumer:", "s4-scheduler:", "s5-consumer:", "s6-consumer:",
        "PathPrefix(`/api/auth`)",
        "PathPrefix(`/api/users`)",
        "PathPrefix(`/api/academic`)",
        "PathPrefix(`/api/attendance`)",
        "PathPrefix(`/api/notifications`)",
        "PathPrefix(`/api/statistics`) || PathPrefix(`/api/reports`)",
        'REQUIRE_AUTH: "True"',
    ):
        assert expected in compose, f"Missing '{expected}' in docker-compose.yml"
    assert "dev-shared-secret-change-me" not in compose, "Hardcoded JWT secret in docker-compose.yml"
    print("[PASS] docker-compose.yml verified: 6 isolated DBs, Traefik, RabbitMQ, Consul, 6 services, 5 workers, frontend.")


def check_cross_service_contracts():
    # S3 Consul must NOT hijack /api
    s3_consul = (ROOT / "services/service-3-academic/academics/consul_client.py").read_text(encoding="utf-8")
    assert "PathPrefix(`/api`)" not in s3_consul, "S3 Consul tag still hijacks /api!"
    # S4 AMQP bindings must use # for 4-segment routing keys (.v1)
    s4_msg = (ROOT / "services/service-4-attendance/attendance/messaging.py").read_text(encoding="utf-8")
    assert "academic.seance.#" in s4_msg, "S4 AMQP binding missing academic.seance.#"
    # S5 health check must be inside urlpatterns
    s5_urls = (ROOT / "services/service-5-notifications/config/urls.py").read_text(encoding="utf-8")
    assert 'path("health/", health_check' in s5_urls, "S5 /health/ route missing from urlpatterns"
    # S6 must enforce JWT auth
    s6_settings = (ROOT / "services/service-6-reports/config/settings.py").read_text(encoding="utf-8")
    assert "'reports.auth.JWTAuthentication'" in s6_settings, "S6 missing stateless JWTAuthentication"
    assert "os.getenv('REQUIRE_AUTH', 'True')" in s6_settings, "S6 REQUIRE_AUTH must default to True"
    print("[PASS] All cross-service JWT, RabbitMQ, Consul, and Traefik contracts verified.")


if __name__ == "__main__":
    check_python_syntax()
    check_requirements_utf8()
    check_frontend_real_data_policy()
    check_docker_compose_and_isolation()
    check_cross_service_contracts()
    print("\nALL STATIC & CONTRACT VERIFICATIONS PASSED.")
