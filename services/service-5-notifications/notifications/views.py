from django.conf import settings
from django.core.mail import send_mail
from django.db import connection
from django.http import HttpResponse, JsonResponse
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .models import NotificationHistory, NotificationPreference


def health_check(request):
    try:
        connection.ensure_connection()
    except Exception:
        return JsonResponse({"status": "down", "service": "service-5-notifications"}, status=503)
    return JsonResponse({"status": "ok", "service": "service-5-notifications"}, status=200)


def home_dashboard(request):
    return JsonResponse(
        {
            "service": "service-5-notifications",
            "status": "ok",
            "docs": "/api/notifications/docs/",
        }
    )


def _serialize_notification(n):
    return {
        "id": n.id,
        "etudiant_id": n.etudiant_id,
        "etudiant_nom": n.etudiant_nom,
        "etudiant_email": n.etudiant_email,
        "recipient_role": n.recipient_role,
        "module_nom": n.module_nom,
        "nb_absences": n.nb_absences,
        "niveau": n.niveau,
        "canal": n.canal,
        "statut": n.statut,
        "sujet": n.sujet,
        "message": n.message,
        "date_creation": n.date_creation.isoformat() if n.date_creation else None,
    }


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def list_notifications(request):
    """Liste des notifications selon le rôle de l'utilisateur authentifié."""
    qs = NotificationHistory.objects.filter(canal="IN_APP").order_by("-date_creation")
    user = request.user
    if user.role in ("ADMIN", "SUPERVISOR"):
        pass
    elif user.role == "STUDENT":
        try:
            uid = int(user.id)
            qs = qs.filter(etudiant_id=uid, recipient_role="STUDENT")
        except (TypeError, ValueError):
            qs = qs.filter(etudiant_email__iexact=user.email, recipient_role="STUDENT")
    else:
        qs = qs.filter(etudiant_email__iexact=user.email)

    return Response([_serialize_notification(n) for n in qs[:50]], status=200)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def send_absence_alert(request):
    if request.user.role not in ("ADMIN", "PROFESSOR"):
        return Response({"detail": "Accès réservé aux administrateurs et enseignants."}, status=403)

    data = request.data
    etudiant_id = int(data.get("etudiant_id", 0))
    etudiant_nom = data.get("etudiant_nom", "")
    etudiant_email = data.get("etudiant_email", "")
    module_nom = data.get("module_nom", "")
    nb_absences = int(data.get("nb_absences", 0))

    if nb_absences < 3:
        return Response({"status": "ignored", "detail": "Moins de 3 absences, aucune alerte requise."}, status=200)

    if 3 <= nb_absences < 5:
        niveau = "WARNING"
        sujet = f"[UniTrack] Alerte Orange : {nb_absences} absences en {module_nom}"
        message = (
            f"Bonjour {etudiant_nom}, vous avez atteint {nb_absences} absences dans le module "
            f"{module_nom}. Attention au seuil d'exclusion (5 absences)."
        )
    else:
        niveau = "DANGER"
        sujet = f"[UniTrack] ALERTE ROUGE (Exclusion) : {nb_absences} absences en {module_nom}"
        message = (
            f"Bonjour {etudiant_nom}, vous avez atteint {nb_absences} absences en {module_nom}. "
            "Vous avez atteint le seuil d'exclusion."
        )

    notif_in_app = NotificationHistory.objects.create(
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

    statut_email = "SENT"
    if etudiant_email:
        try:
            send_mail(
                subject=sujet,
                message=message,
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[etudiant_email],
                fail_silently=False,
            )
        except Exception:
            statut_email = "FAILED"
    else:
        statut_email = "FAILED"

    NotificationHistory.objects.create(
        recipient_role="STUDENT",
        etudiant_id=etudiant_id,
        etudiant_nom=etudiant_nom,
        etudiant_email=etudiant_email,
        module_nom=module_nom,
        nb_absences=nb_absences,
        niveau=niveau,
        canal="EMAIL",
        statut=statut_email,
        sujet=sujet,
        message=message,
    )

    return Response(
        {
            "status": "success",
            "id": notif_in_app.id,
            "niveau": niveau,
            "email_status": statut_email,
            "message": message,
        },
        status=201,
    )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def student_notifications(request, etudiant_id):
    if request.user.role == "STUDENT" and str(request.user.id) != str(etudiant_id):
        return Response({"detail": "Accès interdit aux notifications d'un autre étudiant."}, status=403)
    notifs = NotificationHistory.objects.filter(
        etudiant_id=etudiant_id, canal="IN_APP"
    ).order_by("-date_creation")
    return Response([_serialize_notification(n) for n in notifs], status=200)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def update_preferences(request):
    data = request.data
    user_id = int(request.user.id) if request.user.role == "STUDENT" else int(data.get("user_id", request.user.id))
    user_email = data.get("user_email") or request.user.email or ""

    pref, _ = NotificationPreference.objects.get_or_create(
        user_id=user_id,
        defaults={"user_email": user_email},
    )
    pref.receive_email = data.get("receive_email", pref.receive_email)
    pref.receive_in_app = data.get("receive_in_app", pref.receive_in_app)
    pref.receive_push = data.get("receive_push", pref.receive_push)
    pref.save()

    return Response({"status": "success", "message": "Préférences mises à jour avec succès."}, status=200)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def mark_as_read(request, notif_id):
    try:
        notif = NotificationHistory.objects.get(id=notif_id)
    except NotificationHistory.DoesNotExist:
        return Response({"error": "Notification introuvable."}, status=404)

    if request.user.role == "STUDENT" and str(notif.etudiant_id) != str(request.user.id):
        return Response({"detail": "Accès interdit."}, status=403)

    notif.statut = "READ"
    notif.save(update_fields=["statut"])
    return Response({"status": "success", "message": "Notification marquée comme lue."}, status=200)