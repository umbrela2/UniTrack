from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("notifications", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="notificationhistory",
            name="event_id",
            field=models.CharField(blank=True, db_index=True, max_length=255, null=True),
        ),
        migrations.AddField(
            model_name="notificationhistory",
            name="recipient_role",
            field=models.CharField(db_index=True, default="STUDENT", max_length=20),
        ),
        migrations.AlterField(
            model_name="notificationhistory",
            name="etudiant_email",
            field=models.EmailField(blank=True, max_length=254),
        ),
        migrations.AlterField(
            model_name="notificationhistory",
            name="etudiant_id",
            field=models.IntegerField(db_index=True, default=0),
        ),
        migrations.AlterField(
            model_name="notificationhistory",
            name="etudiant_nom",
            field=models.CharField(blank=True, max_length=150),
        ),
        migrations.AlterField(
            model_name="notificationhistory",
            name="module_nom",
            field=models.CharField(blank=True, max_length=150),
        ),
        migrations.AlterField(
            model_name="notificationhistory",
            name="nb_absences",
            field=models.IntegerField(default=0),
        ),
        migrations.AlterField(
            model_name="notificationhistory",
            name="niveau",
            field=models.CharField(
                choices=[
                    ("INFO", "Information Système"),
                    ("WARNING", "Alerte Orange (3 absences)"),
                    ("DANGER", "Alerte Rouge - Exclusion (5 absences)"),
                ],
                max_length=15,
            ),
        ),
    ]
