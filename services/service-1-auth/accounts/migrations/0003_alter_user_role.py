from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0002_user_failed_login_attempts_user_locked_until"),
    ]

    operations = [
        migrations.AlterField(
            model_name="user",
            name="role",
            field=models.CharField(
                choices=[
                    ("ADMIN", "Department Administrator"),
                    ("SUPERVISOR", "Faculty Supervisor"),
                    ("PROFESSOR", "Professor"),
                    ("TEACHER", "Teacher (Legacy Alias)"),
                    ("STUDENT", "Student"),
                ],
                default="STUDENT",
                max_length=20,
            ),
        ),
    ]
