from django.db import migrations

# The mobile app's business setup lists these industries. Without rows here
# the app had nothing to save: it showed a built-in list, but the profile
# stores an Industry id, so every choice was dropped.
INDUSTRIES = [
    ("Software & Technology", "software-technology"),
    ("Real Estate", "real-estate"),
    ("Retail & E-commerce", "retail-e-commerce"),
    ("Professional Services", "professional-services"),
    ("Healthcare", "healthcare"),
    ("Education", "education"),
    ("Other", "other"),
]


def seed_industries(apps, schema_editor):
    Industry = apps.get_model("core", "Industry")
    for order, (name, slug) in enumerate(INDUSTRIES, start=1):
        # Keep rows an admin already created or edited.
        if Industry.objects.filter(name=name).exists() or Industry.objects.filter(slug=slug).exists():
            continue
        Industry.objects.create(name=name, slug=slug, sort_order=order, is_active=True)


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0029_generalsettings"),
    ]

    operations = [
        migrations.RunPython(seed_industries, migrations.RunPython.noop),
    ]
