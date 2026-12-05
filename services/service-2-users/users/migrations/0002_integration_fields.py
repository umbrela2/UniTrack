from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("users", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="user",
            name="auth_user_id",
            field=models.CharField(blank=True, db_index=True, max_length=64, null=True),
        ),
        migrations.AddField(
            model_name="user",
            name="department_external_id",
            field=models.CharField(blank=True, db_index=True, max_length=64),
        ),
        migrations.AddField(
            model_name="user",
            name="department_name",
            field=models.CharField(blank=True, max_length=150),
        ),
        migrations.AddField(
            model_name="studentprofile",
            name="group_external_id",
            field=models.CharField(blank=True, db_index=True, max_length=64),
        ),
        migrations.AddField(
            model_name="studentprofile",
            name="group_label",
            field=models.CharField(blank=True, max_length=150),
        ),
        migrations.AddField(
            model_name="teacherprofile",
            name="professor_code",
            field=models.CharField(blank=True, max_length=40),
        ),
    ]
