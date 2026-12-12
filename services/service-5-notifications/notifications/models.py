from django.db import models


class NotificationTemplate(models.Model):
    CODE_CHOICES = [
        ("ALERTE_3_ABS", "Alerte Orange - 3 Absences"),
        ("EXCLUSION_5_ABS", "Alerte Rouge - 5 Absences (Exclusion)"),
        ("SEANCE_NON_ASSUREE", "Alerte Séance Non Assurée"),
    ]
    code = models.CharField(max_length=30, choices=CODE_CHOICES, unique=True)
    sujet = models.CharField(max_length=200)
    corps = models.TextField()

    def __str__(self):
        return self.code


class NotificationPreference(models.Model):
    user_id = models.IntegerField(unique=True)
    user_email = models.EmailField()
    receive_email = models.BooleanField(default=True)
    receive_in_app = models.BooleanField(default=True)
    receive_push = models.BooleanField(default=False)

    def __str__(self):
        return f"Preferences User #{self.user_id}"


class NotificationHistory(models.Model):
    LEVEL_CHOICES = [
        ("INFO", "Information Système"),
        ("WARNING", "Alerte Orange (3 absences)"),
        ("DANGER", "Alerte Rouge - Exclusion (5 absences)"),
    ]
    CHANNEL_CHOICES = [
        ("IN_APP", "In-App"),
        ("EMAIL", "Email"),
        ("PUSH", "Push"),
    ]
    STATUS_CHOICES = [
        ("SENT", "Envoyée"),
        ("FAILED", "Échec"),
        ("READ", "Lue"),
    ]

    event_id = models.CharField(max_length=255, null=True, blank=True, db_index=True)
    recipient_role = models.CharField(max_length=20, default="STUDENT", db_index=True)
    etudiant_id = models.IntegerField(default=0, db_index=True)
    etudiant_nom = models.CharField(max_length=150, blank=True)
    etudiant_email = models.EmailField(blank=True)
    module_nom = models.CharField(max_length=150, blank=True)
    nb_absences = models.IntegerField(default=0)

    niveau = models.CharField(max_length=15, choices=LEVEL_CHOICES)
    canal = models.CharField(max_length=15, choices=CHANNEL_CHOICES, default="EMAIL")
    statut = models.CharField(max_length=15, choices=STATUS_CHOICES, default="SENT")

    sujet = models.CharField(max_length=200)
    message = models.TextField()
    date_creation = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"[{self.statut}] {self.etudiant_nom or self.recipient_role} - {self.module_nom} ({self.niveau})"