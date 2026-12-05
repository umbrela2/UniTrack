"""Evenements asynchrones via RabbitMQ (Exigence WAMS 2.4 & Contrats v1)."""
from datetime import datetime, timezone
import json
import logging
import urllib.request
import uuid

from django.conf import settings

log = logging.getLogger(__name__)

SOURCE = "service-3-academic"


def build_envelope(event_type, payload):
    return {
        "event_id": str(uuid.uuid4()),
        "event_type": event_type,
        "version": 1,
        "source": SOURCE,
        "occurred_at": datetime.now(timezone.utc).isoformat(),
        "data": payload,
    }


def _publish_rabbitmq(event_type, payload):
    if not getattr(settings, "RABBITMQ_ENABLED", True):
        return False
    try:
        import pika
    except ImportError:
        log.warning("Librairie pika non installee.")
        return False

    rabbitmq_url = getattr(settings, "RABBITMQ_URL", "")
    if rabbitmq_url:
        params = pika.URLParameters(rabbitmq_url)
        params.socket_timeout = 3
    else:
        credentials = pika.PlainCredentials(
            settings.RABBITMQ_USER,
            settings.RABBITMQ_PASSWORD,
        )
        params = pika.ConnectionParameters(
            host=settings.RABBITMQ_HOST,
            port=settings.RABBITMQ_PORT,
            virtual_host=settings.RABBITMQ_VHOST,
            credentials=credentials,
            connection_attempts=2,
            retry_delay=1,
            socket_timeout=3,
        )

    envelope = build_envelope(event_type, payload)
    message = json.dumps(envelope)
    try:
        connection = pika.BlockingConnection(params)
        channel = connection.channel()
        channel.exchange_declare(
            exchange=settings.RABBITMQ_EXCHANGE,
            exchange_type="topic",
            durable=True,
        )
        channel.basic_publish(
            exchange=settings.RABBITMQ_EXCHANGE,
            routing_key=event_type,
            body=message.encode("utf-8"),
            properties=pika.BasicProperties(
                content_type="application/json",
                delivery_mode=2,
                message_id=envelope["event_id"],
            ),
        )
        connection.close()
        return True
    except Exception as exc:  # noqa: BLE001
        log.warning("Echec publication RabbitMQ (%s): %s", event_type, exc)
        return False


def send_event(event_type, payload):
    sent_mq = _publish_rabbitmq(event_type, payload)

    url = getattr(settings, "NOTIFICATION_URL", "")
    if not url:
        if not sent_mq:
            log.info("Evenement %s (broker non disponible): %s", event_type, payload)
        return sent_mq

    body = json.dumps(build_envelope(event_type, payload)).encode()
    req = urllib.request.Request(
        url, data=body, headers={"Content-Type": "application/json"}, method="POST"
    )
    try:
        urllib.request.urlopen(req, timeout=3)
        return True
    except Exception as exc:  # noqa: BLE001
        log.warning("Echec fallback HTTP %s: %s", event_type, exc)
        return sent_mq


def publish_seance_upserted(seance):
    """Publie academic.seance.upserted.v1 conforme au contrat S3 -> S4 & S6."""
    payload = {
        "id": str(seance.pk),
        "module": {
            "id": str(seance.module_id),
            "name": seance.module.intitule,
            "semester": seance.module.semestre,
        },
        "group": {
            "id": str(seance.groupe_id),
            "label": str(seance.groupe),
            "numero": seance.groupe.numero,
            "annee_etude": seance.groupe.annee_etude,
            "specialite": seance.groupe.specialite,
            "department": seance.groupe.departement.nom,
        },
        "teacher": {
            "id": str(seance.enseignant_id),
            "name": f"Enseignant #{seance.enseignant_id}",
        },
        "room": {
            "id": str(seance.salle_id),
            "name": seance.salle.nom_salle,
        },
        "date": seance.date_seance.isoformat(),
        "start_time": seance.heure_debut.strftime("%H:%M"),
        "end_time": seance.heure_fin.strftime("%H:%M"),
        "type": seance.type_seance,
        "statut": seance.statut,
    }
    return send_event("academic.seance.upserted.v1", payload)


def publish_seance_deleted(seance_id):
    """Publie academic.seance.deleted.v1 conforme au contrat S3 -> S4."""
    return send_event("academic.seance.deleted.v1", {"id": str(seance_id)})
