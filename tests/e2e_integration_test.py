#!/usr/bin/env python3
"""
UniTrack (WAMS) — Full End-to-End Integration Test Suite
Executes the complete real workflow through the Traefik API Gateway (default: http://localhost).

Usage:
  export UNITRACK_BASE_URL=http://localhost
  export INITIAL_ADMIN_EMAIL=admin@univ-boumerdes.dz
  export INITIAL_ADMIN_PASSWORD=<your-admin-password>
  export INITIAL_SUPERVISOR_EMAIL=supervisor@univ-boumerdes.dz
  export INITIAL_SUPERVISOR_PASSWORD=<your-supervisor-password>
  python3 tests/e2e_integration_test.py
"""
from datetime import date, timedelta
import os
import sys
import time
import uuid

import requests

BASE = os.getenv("UNITRACK_BASE_URL", "http://localhost").rstrip("/")
ADMIN_EMAIL = os.getenv("INITIAL_ADMIN_EMAIL", "admin@univ-boumerdes.dz")
ADMIN_PASSWORD = os.getenv("INITIAL_ADMIN_PASSWORD", "")
SUPERVISOR_EMAIL = os.getenv("INITIAL_SUPERVISOR_EMAIL", "supervisor@univ-boumerdes.dz")
SUPERVISOR_PASSWORD = os.getenv("INITIAL_SUPERVISOR_PASSWORD", "")


def auth_headers(token):
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


def assert_status(resp, expected, step):
    if isinstance(expected, int):
        expected = (expected,)
    if resp.status_code not in expected:
        raise AssertionError(
            f"[{step}] Expected HTTP {expected}, got {resp.status_code}: {resp.text[:500]}"
        )


def login(email, password, label):
    resp = requests.post(
        f"{BASE}/api/auth/login/",
        json={"email": email, "password": password},
        timeout=10,
    )
    assert_status(resp, 200, f"Login {label}")
    data = resp.json()
    assert data.get("access"), f"[{label}] Missing access token"
    return data["access"], data["user"]


def wait_for_s4_session(prof_token, academic_seance_id, timeout_s=20):
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        resp = requests.get(f"{BASE}/api/attendance/v1/seances/", headers=auth_headers(prof_token), timeout=10)
        if resp.status_code == 200:
            items = resp.json()
            if isinstance(items, dict):
                items = items.get("results", [])
            for item in items:
                if str(item.get("academic_seance_id")) == str(academic_seance_id):
                    return item
        time.sleep(1.5)
    raise AssertionError(f"S4 did not receive session academic_seance_id={academic_seance_id} via RabbitMQ within {timeout_s}s")


def main():
    if not ADMIN_PASSWORD:
        print("ERROR: Set INITIAL_ADMIN_PASSWORD in environment before running E2E tests.", file=sys.stderr)
        sys.exit(2)

    suffix = uuid.uuid4().hex[:6]
    print(f"=== UniTrack E2E Integration Test (gateway={BASE}, run={suffix}) ===")

    # 1. Admin logs in via S1
    admin_token, admin_user = login(ADMIN_EMAIL, ADMIN_PASSWORD, "ADMIN")
    assert admin_user["role"] == "ADMIN"
    print(f"[1/14] ADMIN logged in (id={admin_user['id']})")

    # 2. Admin creates Department, Group, Module, Room in S3
    dept = requests.post(f"{BASE}/api/academic/departements/", json={"nom": f"Info-{suffix}"}, headers=auth_headers(admin_token), timeout=10)
    assert_status(dept, 201, "Create Department")
    dept_id = dept.json()["id"]

    grp = requests.post(
        f"{BASE}/api/academic/groupes/",
        json={"departement": dept_id, "numero": 1, "annee_etude": "ING4", "specialite": f"GL-{suffix}"},
        headers=auth_headers(admin_token),
        timeout=10,
    )
    assert_status(grp, 201, "Create Group")
    group_id = grp.json()["id"]

    mod = requests.post(
        f"{BASE}/api/academic/modules/",
        json={"departement": dept_id, "intitule": f"Architecture-{suffix}", "semestre": "S7"},
        headers=auth_headers(admin_token),
        timeout=10,
    )
    assert_status(mod, 201, "Create Module")
    module_id = mod.json()["id"]

    room = requests.post(
        f"{BASE}/api/academic/salles/",
        json={"nom_salle": f"TP-{suffix}", "capacite": 40},
        headers=auth_headers(admin_token),
        timeout=10,
    )
    assert_status(room, 201, "Create Room")
    room_id = room.json()["id"]
    print(f"[2/14] Academic structure created in S3 (dept={dept_id}, group={group_id}, mod={module_id}, room={room_id})")

    # 3. Admin creates Student and Professor via S2 (coordinating with S1)
    student_email = f"student.{suffix}@univ-boumerdes.dz"
    student_pwd = f"StudentPass!{suffix}"
    stu_resp = requests.post(
        f"{BASE}/api/users/",
        json={
            "role": "STUDENT",
            "first_name": "Sara",
            "last_name": f"Test{suffix}",
            "email": student_email,
            "initial_password": student_pwd,
            "department_external_id": str(dept_id),
            "department_name": f"Info-{suffix}",
            "student_profile": {
                "matricule": f"MAT{suffix.upper()}",
                "group_external_id": str(group_id),
                "group_label": f"GL-{suffix} G1",
            },
        },
        headers=auth_headers(admin_token),
        timeout=10,
    )
    assert_status(stu_resp, 201, "Create Student S2+S1")
    stu_data = stu_resp.json()
    assert stu_data.get("auth_user_id"), "Student not linked to S1 auth_user_id"

    prof_email = f"prof.{suffix}@univ-boumerdes.dz"
    prof_pwd = f"ProfPass!{suffix}"
    prof_resp = requests.post(
        f"{BASE}/api/users/",
        json={
            "role": "PROFESSOR",
            "first_name": "Karim",
            "last_name": f"Prof{suffix}",
            "email": prof_email,
            "initial_password": prof_pwd,
            "department_external_id": str(dept_id),
            "department_name": f"Info-{suffix}",
            "teacher_profile": {"professor_code": f"PR-{suffix}", "grade": "MCA"},
        },
        headers=auth_headers(admin_token),
        timeout=10,
    )
    assert_status(prof_resp, 201, "Create Professor S2+S1")
    prof_data = prof_resp.json()
    assert prof_data.get("auth_user_id"), "Professor not linked to S1 auth_user_id"
    print(f"[3/14] Student (auth_id={stu_data['auth_user_id']}) and Professor (auth_id={prof_data['auth_user_id']}) created in S1 & S2")

    # 4. Verify Student & Professor can log in via S1 and have strict role isolation
    stu_token, stu_auth = login(student_email, student_pwd, "STUDENT")
    assert stu_auth["role"] == "STUDENT"
    prof_token, prof_auth = login(prof_email, prof_pwd, "PROFESSOR")
    assert prof_auth["role"] == "PROFESSOR"

    assert_status(requests.get(f"{BASE}/api/users/", headers=auth_headers(stu_token), timeout=10), 403, "Student blocked from S2 admin list")
    assert_status(requests.get(f"{BASE}/api/users/", headers=auth_headers(prof_token), timeout=10), 403, "Professor blocked from S2 admin list")
    print("[4/14] Student & Professor authenticated via S1 and blocked from ADMIN endpoints")

    # 5. Admin schedules a session for Professor in S3 (triggers academic.seance.upserted.v1 -> S4)
    seance_resp = requests.post(
        f"{BASE}/api/academic/seances/",
        json={
            "date_seance": date.today().isoformat(),
            "heure_debut": "08:00",
            "heure_fin": "23:59",
            "type_seance": "TP",
            "module": module_id,
            "groupe": group_id,
            "salle": room_id,
            "enseignant_id": int(prof_data["auth_user_id"]),
        },
        headers=auth_headers(admin_token),
        timeout=10,
    )
    assert_status(seance_resp, 201, "Create Session in S3")
    academic_seance_id = seance_resp.json()["id"]
    print(f"[5/14] Session scheduled in S3 (id={academic_seance_id})")

    # 6. Wait for RabbitMQ sync to S4
    s4_seance = wait_for_s4_session(prof_token, academic_seance_id)
    s4_seance_id = s4_seance["id"]
    print(f"[6/14] Session synchronized to S4 via RabbitMQ (s4_id={s4_seance_id})")

    # 7. Professor starts session -> S4 generates attendance code
    start_resp = requests.post(
        f"{BASE}/api/attendance/v1/seances/{s4_seance_id}/start/",
        json={},
        headers=auth_headers(prof_token),
        timeout=10,
    )
    assert_status(start_resp, 200, "Professor start session")
    code = start_resp.json()["code"]
    print(f"[7/14] Professor started session; S4 generated code={code}")

    # 8. Student submits attendance code -> S4 records attendance
    checkin_resp = requests.post(
        f"{BASE}/api/attendance/v1/seances/{s4_seance_id}/check-in/",
        json={"code": code},
        headers=auth_headers(stu_token),
        timeout=10,
    )
    assert_status(checkin_resp, (200, 201), "Student check-in")
    print("[8/14] Student checked in successfully on S4")

    # 9. Professor closes session -> S4 publishes attendance.session.closed.v1 to RabbitMQ
    close_resp = requests.post(
        f"{BASE}/api/attendance/v1/seances/{s4_seance_id}/close/",
        json={},
        headers=auth_headers(prof_token),
        timeout=10,
    )
    assert_status(close_resp, 200, "Professor close session")
    print("[9/14] Professor closed session; outbox events queued for S5 & S6")

    # 10. Allow S4 scheduler + S6 consumer to process events
    time.sleep(5)

    # 11. Admin retrieves updated statistics from S6
    stats_resp = requests.get(f"{BASE}/api/statistics/dashboard/summary/", headers=auth_headers(admin_token), timeout=10)
    assert_status(stats_resp, 200, "Admin S6 dashboard summary")
    print(f"[10-11/14] S6 dashboard summary retrieved: kpis={stats_resp.json().get('kpis')}")

    # 12. Supervisor role verification (if configured)
    if SUPERVISOR_PASSWORD:
        sup_token, sup_auth = login(SUPERVISOR_EMAIL, SUPERVISOR_PASSWORD, "SUPERVISOR")
        assert sup_auth["role"] == "SUPERVISOR"
        assert_status(requests.get(f"{BASE}/api/statistics/dashboard/summary/", headers=auth_headers(sup_token), timeout=10), 200, "Supervisor S6 summary")
        assert_status(requests.get(f"{BASE}/api/reports/export/pdf/", headers=auth_headers(sup_token), timeout=15), 200, "Supervisor PDF export")
        assert_status(requests.get(f"{BASE}/api/reports/export/excel/", headers=auth_headers(sup_token), timeout=15), 200, "Supervisor Excel export")
        # Supervisor must NOT have ADMIN write permissions
        assert_status(
            requests.post(f"{BASE}/api/users/", json={"email": "blocked@univ-boumerdes.dz", "role": "STUDENT"}, headers=auth_headers(sup_token), timeout=10),
            403,
            "Supervisor blocked from creating users",
        )
        print("[12-14/14] Supervisor verified: stats + PDF/Excel exports allowed, ADMIN mutations forbidden (403)")
    else:
        print("[12-14/14] Supervisor password not set; skipping supervisor checks")

    print("=== ALL E2E INTEGRATION CHECKS PASSED ===")


if __name__ == "__main__":
    main()
