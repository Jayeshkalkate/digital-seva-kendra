from django.db import migrations


SERVICES = [
    ("Aadhaar Service Assistance", "Identity & Government Services", "Guidance for understanding UIDAI enrolment and update services. Final processing is subject to UIDAI rules and authorised centres."),
    ("PAN Card Application Assistance", "Identity & Government Services", "Help understanding PAN application and correction steps through the official service provider."),
    ("Voter ID / Electoral Services Assistance", "Identity & Government Services", "Assistance with voter registration, corrections and application tracking through the Election Commission portal."),
    ("Passport Application Assistance", "Identity & Government Services", "Help preparing information and navigating the official Passport Seva application process."),
    ("Government Scheme Application Assistance", "Government Services", "Help finding scheme information and understanding the online application process. Eligibility is decided by the relevant department."),
    ("Online Form Filling Assistance", "Digital & Document Services", "Assistance entering information in online forms and reviewing details before submission."),
    ("Document Printing, Scanning & Photocopy", "Digital & Document Services", "Print, scan and photocopy support for commonly used documents."),
    ("Resume & Application Typing", "Digital & Document Services", "Typing and formatting assistance for resumes, letters and application documents."),
    ("Job Application Assistance", "Education & Employment", "Help navigating job portals and submitting applications. Recruitment decisions are made by employers."),
    ("DigiLocker Assistance", "Digital & Document Services", "Help understanding DigiLocker registration, document access and account navigation."),
]

AADHAAR_DOCS = [
    "Aadhaar Card / Aadhaar Number (if available)",
    "Date-of-birth proof (where applicable)",
    "Mobile Number",
    "Service-specific supporting document",
    "Valid Proof of Address",
    "Valid Proof of Identity",
]


def seed_services(apps, schema_editor):
    Service = apps.get_model("coredigital-seva-kendra", "Service")
    RequiredDocument = apps.get_model("coredigital-seva-kendra", "RequiredDocument")
    for name, category, description in SERVICES:
        service, _ = Service.objects.get_or_create(
            name=name,
            defaults={"category": category, "description": description, "active": True},
        )
        if name == "Aadhaar Service Assistance":
            for doc_name in AADHAAR_DOCS:
                RequiredDocument.objects.get_or_create(service=service, document_name=doc_name)


class Migration(migrations.Migration):
    dependencies = [("coredigital-seva-kendra", "0037_user_profile_image")]
    operations = [migrations.RunPython(seed_services, migrations.RunPython.noop)]
