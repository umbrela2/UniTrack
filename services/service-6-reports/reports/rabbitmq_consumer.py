from datetime import date, time as dt_time
import hashlib
import json
import logging
import os
import time

from django.db import close_old_connections, transaction
from django.utils.dateparse import parse_date, parse_time
import pika

from .models import (
    Enseignant,
    Etudiant,
    Groupe,
    Module,
    Presence,
    ProcessedEvent,
    Salle,
    Seance,
)
from .sync import ENTITY_ALIASES, process_sync_payload

logger = logging.getLogger(__name__)

DEFAULT_RABBITMQ_URL = 'amqp://guest:guest@localhost:5672/'
EXCHANGE_NAME = 'unitrack.events'
QUEUE_NAME = 's6_statistics_queue'
ROUTING_KEYS = ('attendance.#', 'academic.seance.#', 'user.created', 'user.updated')

CONTRACT_ENVELOPE_KEYS = ('event_id', 'event_type', 'version', 'source', 'occurred_at', 'data')

STATUS_NORMALIZATION = {
    'present': Presence.StatutPresence.PRESENT,
    'présent': Presence.StatutPresence.PRESENT,
    'absent': Presence.StatutPresence.ABSENT,
    'justifie': Presence.StatutPresence.JUSTIFIE,
    'justifié': Presence.StatutPresence.JUSTIFIE,
}

SEANCE_TYPE_MAP = {
    'cours': Seance.TypeSeance.COURS,
    'td': Seance.TypeSeance.TD,
    'tp': Seance.TypeSeance.TP,
}


def _stable_int(raw, default=1):
    if raw in (None, ''):
        return default
    try:
        return int(raw)
    except (TypeError, ValueError):
        digest = hashlib.sha256(str(raw).encode('utf-8')).hexdigest()[:8]
        return (int(digest, 16) % 2_000_000_000) + 1


def _parse_date_safe(val):
    if isinstance(val, date):
        return val
    parsed = parse_date(str(val or ''))
    return parsed or date.today()


def _parse_time_safe(val, fallback_hour=8):
    if isinstance(val, dt_time):
        return val
    parsed = parse_time(str(val or ''))
    return parsed or dt_time(fallback_hour, 0)


def _upsert_groupe(group_id, label='', numero=None, annee=1, specialite=None):
    gid = _stable_int(group_id, default=1)
    grp, _ = Groupe.objects.update_or_create(
        external_id=gid,
        defaults={
            'numero': _stable_int(numero, default=gid % 100 or 1),
            'annee_etude': _stable_int(annee, default=1),
            'specialite': (specialite or label or f'Groupe {gid}')[:150],
        },
    )
    return grp


def _upsert_module(module_id, name='', semester='S1'):
    mid = _stable_int(module_id, default=1)
    mod, _ = Module.objects.update_or_create(
        external_id=mid,
        defaults={
            'intitule': (name or f'Module {mid}')[:200],
            'semestre': (semester or 'S1')[:10],
        },
    )
    return mod


def _upsert_salle(salle_id, name=''):
    sid = _stable_int(salle_id, default=1)
    salle, _ = Salle.objects.update_or_create(
        external_id=sid,
        defaults={'nom_salle': (name or f'Salle {sid}')[:100]},
    )
    return salle


def _upsert_enseignant(teacher_id, name='', email=''):
    tid = _stable_int(teacher_id, default=1)
    parts = (name or f'Enseignant {tid}').strip().split(' ', 1)
    nom = parts[0][:100]
    prenom = (parts[1] if len(parts) > 1 else '')[:100]
    ens, _ = Enseignant.objects.update_or_create(
        external_id=tid,
        defaults={
            'nom': nom,
            'prenom': prenom,
            'email': email or f'teacher{tid}@univ-boumerdes.dz',
        },
    )
    return ens


def _upsert_etudiant(student_id, matricule='', nom='', prenom='', email='', groupe=None):
    sid = _stable_int(student_id, default=1)
    grp = groupe or _upsert_groupe(1, 'Groupe 1')
    mat = (matricule or f'STU-{sid}')[:30]
    etud, _ = Etudiant.objects.update_or_create(
        external_id=sid,
        defaults={
            'matricule': mat,
            'nom': (nom or f'Étudiant {sid}')[:100],
            'prenom': (prenom or '')[:100],
            'email': email or f'student{sid}@univ-boumerdes.dz',
            'groupe': grp,
        },
    )
    return etud


def _upsert_seance_from_event(data, statut):
    seance_ext_id = _stable_int(data.get('academic_seance_id') or data.get('seance_id') or data.get('id'))
    mod_data = data.get('module') if isinstance(data.get('module'), dict) else {}
    grp_data = data.get('group') if isinstance(data.get('group'), dict) else {}
    tch_data = data.get('teacher') if isinstance(data.get('teacher'), dict) else {}
    room_data = data.get('room') if isinstance(data.get('room'), dict) else {}

    groupe = _upsert_groupe(
        grp_data.get('id') or data.get('group_id') or 1,
        label=grp_data.get('label') or data.get('group_label') or '',
        numero=grp_data.get('numero'),
        annee=grp_data.get('annee_etude') or 1,
        specialite=grp_data.get('specialite') or grp_data.get('label') or data.get('group_label'),
    )
    module = _upsert_module(
        mod_data.get('id') or data.get('module_id') or 1,
        name=mod_data.get('name') or data.get('module_intitule') or '',
        semester=mod_data.get('semester') or data.get('semestre') or 'S1',
    )
    salle = _upsert_salle(
        room_data.get('id') or data.get('salle_id') or 1,
        name=room_data.get('name') or data.get('salle_nom') or '',
    )
    enseignant = _upsert_enseignant(
        tch_data.get('id') or data.get('enseignant_id') or 1,
        name=tch_data.get('name') or data.get('enseignant_nom') or '',
    )

    raw_type = str(data.get('type') or data.get('type_seance') or 'TD').strip().lower()
    seance_type = SEANCE_TYPE_MAP.get(raw_type, Seance.TypeSeance.TD)

    seance, _ = Seance.objects.update_or_create(
        external_id=seance_ext_id,
        defaults={
            'date_seance': _parse_date_safe(data.get('date_seance') or data.get('date')),
            'heure_debut': _parse_time_safe(data.get('heure_debut') or data.get('start_time'), 8),
            'heure_fin': _parse_time_safe(data.get('heure_fin') or data.get('end_time'), 10),
            'type_seance': seance_type,
            'statut': statut,
            'groupe': groupe,
            'module': module,
            'enseignant': enseignant,
            'salle': salle,
        },
    )
    return seance


def _handle_contract_event(event_type, data):
    if not isinstance(data, dict):
        return 0

    if event_type.startswith('academic.seance.upserted'):
        _upsert_seance_from_event(data, Seance.Statut.PLANIFIEE)
        return 1

    if event_type.startswith('attendance.session.started'):
        _upsert_seance_from_event(data, Seance.Statut.EN_COURS)
        return 1

    if event_type.startswith('attendance.session.not_held'):
        _upsert_seance_from_event(data, Seance.Statut.NON_ASSURREE)
        return 1

    if event_type.startswith('attendance.session.closed'):
        seance = _upsert_seance_from_event(data, Seance.Statut.CLOTUREE)
        count = 1
        for abs_sid in data.get('absent_student_ids') or []:
            etud = _upsert_etudiant(abs_sid, groupe=seance.groupe)
            Presence.objects.update_or_create(
                seance=seance,
                etudiant=etud,
                defaults={'statut_presence': Presence.StatutPresence.ABSENT},
            )
            count += 1
        return count

    if event_type.startswith('attendance.recorded'):
        seance_ext_id = _stable_int(data.get('academic_seance_id') or data.get('seance_id') or 1)
        seance = Seance.objects.filter(external_id=seance_ext_id).first()
        if seance is None:
            seance = _upsert_seance_from_event(data, Seance.Statut.EN_COURS)
        etud = _upsert_etudiant(
            data.get('student_id') or data.get('etudiant_id') or 1,
            matricule=data.get('matricule', ''),
            nom=data.get('student_name', ''),
            email=data.get('student_email', ''),
            groupe=seance.groupe,
        )
        raw_status = str(data.get('statut') or data.get('statut_presence') or 'PRESENT').strip().lower()
        statut = STATUS_NORMALIZATION.get(raw_status, Presence.StatutPresence.PRESENT)
        Presence.objects.update_or_create(
            seance=seance,
            etudiant=etud,
            defaults={'statut_presence': statut},
        )
        return 1

    if event_type.startswith('attendance.absence_threshold_reached'):
        _upsert_etudiant(
            data.get('student_id') or data.get('etudiant_id') or 1,
            nom=data.get('student_name', ''),
            email=data.get('student_email', ''),
        )
        return 1

    if event_type in ('user.created', 'user.updated'):
        role = str(data.get('role', '')).strip().lower()
        uid = data.get('auth_user_id') or data.get('user_id')
        if role in ('student', 'etudiant', 'étudiant'):
            stu = data.get('student') or {}
            grp = _upsert_groupe(stu.get('group_id') or 1, label=stu.get('group_label') or '')
            _upsert_etudiant(
                uid,
                matricule=stu.get('matricule', ''),
                nom=data.get('last_name', ''),
                prenom=data.get('first_name', ''),
                email=data.get('email', ''),
                groupe=grp,
            )
            return 1
        if role in ('teacher', 'professor', 'enseignant'):
            _upsert_enseignant(
                uid,
                name=f"{data.get('first_name', '')} {data.get('last_name', '')}".strip(),
                email=data.get('email', ''),
            )
            return 1

    return 0


def _unwrap_contract_envelope(payload):
    if not isinstance(payload, dict):
        return None, None, payload
    if not all(key in payload for key in ('event_id', 'event_type')):
        return None, None, payload

    event_id = payload.get('event_id')
    event_type = payload.get('event_type')
    data = payload.get('data')
    if data is None:
        data = {k: v for k, v in payload.items() if k not in CONTRACT_ENVELOPE_KEYS}
    return event_id, event_type, data


def handle_message(channel, method, properties, body):
    close_old_connections()
    routing_key = method.routing_key
    try:
        payload = json.loads(body.decode('utf-8'))
        event_id, event_type, data = _unwrap_contract_envelope(payload)

        if event_id is not None and ProcessedEvent.objects.filter(event_id=event_id).exists():
            logger.info('Duplicate event %s ignored (rk=%s).', event_id, routing_key)
            channel.basic_ack(delivery_tag=method.delivery_tag)
            return

        with transaction.atomic():
            if event_type is not None:
                processed = _handle_contract_event(event_type, data)
            else:
                result = process_sync_payload(payload if isinstance(payload, dict) else {'event': routing_key, 'data': payload})
                processed = result.get('total_processed', 0)

            if event_id is not None:
                ProcessedEvent.objects.get_or_create(event_id=event_id)

        logger.info('Message %s processed (rk=%s, items=%s).', method.delivery_tag, routing_key, processed)
        channel.basic_ack(delivery_tag=method.delivery_tag)
    except Exception:
        logger.exception('Failed to process message %s (rk=%s).', method.delivery_tag, routing_key)
        channel.basic_nack(delivery_tag=method.delivery_tag, requeue=not method.redelivered)


def run_consumer(url=None, queue=None):
    rabbitmq_url = url or os.getenv('RABBITMQ_URL', DEFAULT_RABBITMQ_URL)
    queue_name = queue or os.getenv('RABBITMQ_QUEUE', QUEUE_NAME)
    exchange_name = os.getenv('RABBITMQ_EXCHANGE', EXCHANGE_NAME)

    while True:
        try:
            parameters = pika.URLParameters(rabbitmq_url)
            parameters.heartbeat = 60
            connection = pika.BlockingConnection(parameters)
            channel = connection.channel()

            channel.exchange_declare(exchange=exchange_name, exchange_type='topic', durable=True)
            channel.queue_declare(queue=queue_name, durable=True)
            for routing_key in ROUTING_KEYS:
                channel.queue_bind(queue=queue_name, exchange=exchange_name, routing_key=routing_key)

            channel.basic_qos(prefetch_count=1)
            channel.basic_consume(queue=queue_name, on_message_callback=handle_message)
            logger.info('S6 consuming %s (exchange=%s, keys=%s)', queue_name, exchange_name, ROUTING_KEYS)
            channel.start_consuming()
        except (pika.exceptions.AMQPError, OSError) as exc:
            logger.warning('RabbitMQ unavailable (%s), retrying in 5s...', exc)
            time.sleep(5)
        except KeyboardInterrupt:
            logger.info('S6 consumer stopped.')
            break
