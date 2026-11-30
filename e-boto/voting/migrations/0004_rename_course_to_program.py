from django.db import migrations, models


PROGRAM_VALUE_MAP = {
    "BS Information Technology": ("bs_information_technology", ""),
    "BS Computer Science": ("bs_computer_science", ""),
    "BS Information Systems": ("bs_information_systems", ""),
    "BS Business Administration": ("bs_business_administration", ""),
    "BS Accountancy": ("bs_accountancy", ""),
    "BS Civil Engineering": ("bs_civil_engineering", ""),
    "BS Electrical Engineering": ("bs_electrical_engineering", ""),
    "BS Nursing": ("bs_nursing", ""),
    "BA Communication": ("ba_communication", ""),
    "BS Education": ("bs_education", ""),
}


def migrate_program_values(apps, schema_editor):
    User = apps.get_model("voting", "User")
    for user in User.objects.exclude(program=""):
        program, program_other = PROGRAM_VALUE_MAP.get(
            user.program,
            ("other", user.program),
        )
        user.program = program
        user.program_other = program_other
        user.save(update_fields=["program", "program_other"])


class Migration(migrations.Migration):

    dependencies = [
        ("voting", "0003_alter_user_options_user_student_requires_student_id"),
    ]

    operations = [
        migrations.RenameField(
            model_name="user",
            old_name="course",
            new_name="program",
        ),
        migrations.AddField(
            model_name="user",
            name="program_other",
            field=models.CharField(blank=True, max_length=120),
        ),
        migrations.RunPython(migrate_program_values, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="user",
            name="program",
            field=models.CharField(
                blank=True,
                choices=[
                    ("bs_information_technology", "Information Technology (BSIT)"),
                    ("bs_computer_science", "Computer Science (BSCS)"),
                    ("bs_information_systems", "Information Systems (BSIS)"),
                    ("bs_business_administration", "Business Administration (BSBA)"),
                    ("bs_accountancy", "Accountancy (BSA)"),
                    ("bs_civil_engineering", "Civil Engineering (BSCE)"),
                    ("bs_electrical_engineering", "Electrical Engineering (BSEE)"),
                    ("bs_nursing", "Nursing (BSN)"),
                    ("ba_communication", "Communication (BA Communication)"),
                    ("bs_education", "Education (BSEd)"),
                    ("other", "Other program"),
                ],
                max_length=40,
            ),
        ),
    ]
