import json
import logging
import os
import time

import django
import pika

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()

from django.conf import settings
from django.core.mail import send_mail
from django.db import close_old_connections
from notifications.models import NotificationHistory

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("s5.consumer")

RABBITMQ_URL = os.getenv("RABBITMQ_URL")
RABBITMQ_HOST = os.getenv("RABBITMQ_HOST", "rabbitmq")
RABBITMQ_PORT = int(os.getenv("RABBITMQ_PORT", "5672"))
RABBITMQ_VHOST = os.getenv("RABBITMQ_VHOST", "/")
RABBITMQ_USER = os.getenv("RABBITMQ_USER", "unitrack")
RABBITMQ_PASSWORD = os.getenv("RABBITMQ_PASSWORD", "change-me")
EXCHANGE_NAME = os.getenv("RABBITMQ_EXCHANGE", "unitrack.events")
QUEUE_NAME = os.getenv("RABBITMQ_QUEUE", "notifications_queue")
ROUTING_KEYS = (
    "attendance.absence_threshold_reached.#",
    "attendance.session.not_held.#",
)


def _connection():
    if RABBITMQ_URL:
        return pika.BlockingConnection(pika.URLParameters(RABBITMQ_URL))
    credentials = pika.PlainCredentials(RABBITMQ_USER, RABBITMQ_PASSWORD)
    return pika.BlockingConnection(
        pika.ConnectionParameters(
            host=RABBITMQ_HOST,
            port=RABBITMQ_PORT,
            virtual_host=RABBITMQ_VHOST,
            credentials=credentials,
        )
    )


def _safe_int(val, default=0):
    try:
        return int(val)
    except (TypeError, ValueError):
        return default


def _send_email_safe(subject, message, recipient):
    if not recipient:
        return "FAILED"
    try:
        send_mail(
            subject=subject,
            message=message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[recipient],
            fail_silently=False,
        )
        return "SENT"
    except Exception as exc:
        logger.warning("Email sending failed to %s: %s", recipient, exc)
        return "FAILED"


def handle_threshold_event(event_id, data):
    etudiant_id = _safe_int(data.get("etudiant_id", data.get("student_id")), 0)
    etudiant_nom = data.get("etudiant_nom") or data.get("student_name") or f"Étudiant #{etudiant_id}"
    etudiant_email = data.get("etudiant_email") or data.get("student_email") or ""
    module_nom = data.get("module_nom") or data.get("module_intitule") or "Module"
    nb_absences = _safe_int(data.get("nb_absences") or data.get("absences_count"), 0)

    if nb_absences < 3:
        return

    niveau = "WARNING" if nb_absences < 5 else "DANGER"
    sujet = (
        f"[UniTrack] {'Alerte Orange' if niveau == 'WARNING' else 'ALERTE ROUGE (Exclusion)'} : "
        f"{nb_absences} absences en {module_nom}"
    )
    message = (
        f"Bonjour {etudiant_nom}, vous avez atteint {nb_absences} absences non justifiées "
        f"dans le module {module_nom}."
    )

    NotificationHistory.objects.create(
        event_id=event_id,
        recipient_role="STUDENT",
        etudiant_id=etudiant_id,
        etudiant_nom=etudiant_nom,
        etudiant_email=etudiant_email,
        module_nom=module_nom,
        nb_absences=nb_absences,
        niveau=niveau,
        canal="IN_APP",
        statut="SENT",
        sujet=sujet,
        message=message,
    )

    email_status = _send_email_safe(sujet, message, etudiant_email)
    NotificationHistory.objects.create(
        event_id=f"{event_id}:email" if event_id else None,
        recipient_role="STUDENT",
        etudiant_id=etudiant_id,
        etudiant_nom=etudiant_nom,
        etudiant_email=etudiant_email,
        module_nom=module_nom,
        nb_absences=nb_absences,
        niveau=niveau,
        canal="EMAIL",
        statut=email_status,
        sujet=sujet,
        message=message,
    )

    if data.get("notify_admin"):
        NotificationHistory.objects.create(
            event_id=f"{event_id}:admin" if event_id else None,
            recipient_role="ADMIN",
            etudiant_id=etudiant_id,
            etudiant_nom=etudiant_nom,
            etudiant_email=etudiant_email,
            module_nom=module_nom,
            nb_absences=nb_absences,
            niveau=niveau,
            canal="IN_APP",
            statut="SENT",
            sujet=f"[Admin] {sujet}",
            message=f"L'étudiant {etudiant_nom} a atteint {nb_absences} absences en {module_nom}.",
        )


def handle_session_not_held_event(event_id, data):
    module_nom = data.get("module_intitule") or data.get("module_nom") or "Module"
    enseignant_nom = data.get("enseignant_nom") or f"Enseignant #{data.get('enseignant_id', '')}"
    group_label = data.get("group_label") or data.get("group_id") or ""
    date_seance = data.get("date_seance") or ""
    heure_debut = data.get("heure_debut") or ""

    sujet = f"[UniTrack] Séance non assurée : {module_nom} ({date_seance})"
    message = (
        f"La séance de {module_nom} ({group_label}) prévue le {date_seance} à {heure_debut} "
        f"avec {enseignant_nom} n'a pas été démarrée (RG8 — aucune absence étudiante comptabilisée)."
    )

    NotificationHistory.objects.create(
        event_id=event_id,
        recipient_role="ADMIN",
        etudiant_id=0,
        etudiant_nom=enseignant_nom,
        etudiant_email="",
        module_nom=module_nom,
        nb_absences=0,
        niveau="WARNING",
        canal="IN_APP",
        statut="SENT",
        sujet=sujet,
        message=message,
    )


def process_event(ch, method, properties, body):
    close_old_connections()
    try:
        payload = json.loads(body)
        event_id = (
            (properties.message_id if properties else None)
            or (payload.get("event_id") if isinstance(payload, dict) else None)
        )
        if event_id and NotificationHistory.objects.filter(event_id=event_id).exists():
            logger.info("Duplicate event %s ignored.", event_id)
            ch.basic_ack(delivery_tag=method.delivery_tag)
            return

        event_type = (
            (payload.get("event_type") if isinstance(payload, dict) else None)
            or method.routing_key
        )
        data = payload.get("data", payload) if isinstance(payload, dict) else {}

        if event_type.startswith("attendance.session.not_held"):
            handle_session_not_held_event(event_id, data)
        else:
            handle_threshold_event(event_id, data)

        ch.basic_ack(delivery_tag=method.delivery_tag)
    except Exception:
        logger.exception("Error processing RabbitMQ message (rk=%s)", method.routing_key)
        ch.basic_nack(delivery_tag=method.delivery_tag, requeue=not method.redelivered)


def start_consuming():
    while True:
        try:
            connection = _connection()
            channel = connection.channel()
            channel.exchange_declare(exchange=EXCHANGE_NAME, exchange_type="topic", durable=True)
            channel.queue_declare(queue=QUEUE_NAME, durable=True)
            for routing_key in ROUTING_KEYS:
                channel.queue_bind(queue=QUEUE_NAME, exchange=EXCHANGE_NAME, routing_key=routing_key)
            channel.basic_qos(prefetch_count=1)
            channel.basic_consume(queue=QUEUE_NAME, on_message_callback=process_event)
            logger.info("Listening on '%s' (exchange=%s, keys=%s)", QUEUE_NAME, EXCHANGE_NAME, ROUTING_KEYS)
            channel.start_consuming()
        except (pika.exceptions.AMQPError, OSError) as exc:
            logger.warning("RabbitMQ unavailable (%s), retrying in 5s...", exc)
            time.sleep(5)
        except KeyboardInterrupt:
            logger.info("S5 consumer stopped.")
            break


if __name__ == "__main__":
    start_consuming()