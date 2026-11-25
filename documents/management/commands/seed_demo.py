from datetime import date, timedelta
from decimal import Decimal

from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.utils import timezone

from accounts.models import User
from documents.models import DocumentRequest, DocumentType, StatusLog

DOCUMENTS = [
    dict(slug="barangay-clearance", name="Barangay Clearance", icon="shield", fee=Decimal("50"),
         processing_days=1, processing_label="Same day (2-4 hrs)", sort_order=1,
         short_description="Proof of good moral character and residency. Used for jobs, IDs and bank applications.",
         requirements="Valid government ID\nCedula (Community Tax Certificate)"),
    dict(slug="certificate-of-indigency", name="Certificate of Indigency", icon="heart", fee=Decimal("0"),
         processing_days=1, processing_label="Same day (1-2 hrs)", sort_order=2,
         short_description="For residents with low or no income. Used for medical help (DSWD / PCSO), scholarships or legal aid.",
         requirements="Valid ID or Voter's Certification\nProof of purpose (for example, a hospital bill)"),
    dict(slug="certificate-of-residency", name="Certificate of Residency", icon="home", fee=Decimal("50"),
         processing_days=1, processing_label="Same day (2-4 hrs)", sort_order=3,
         short_description="Proof that you have lived in the barangay for at least 6 months.",
         requirements="Valid ID with barangay address\nUtility bill (optional)"),
    dict(slug="business-clearance", name="Barangay Business Clearance", icon="store", fee=Decimal("250"),
         processing_days=2, processing_label="1-2 working days", sort_order=4,
         short_description="Needed before applying for a Mayor's Business Permit.",
         requirements="DTI / SEC registration\nContract of lease or land title"),
    dict(slug="barangay-id", name="Barangay ID Application", icon="id-card", fee=Decimal("100"),
         processing_days=1, processing_label="1 working day", sort_order=5,
         short_description="Official barangay identification card, accepted for local transactions and discounts.",
         requirements="1x1 ID photo (taken on-site)\nProof of residency"),
]


class Command(BaseCommand):
    help = "Create the document types, a staff account and a demo resident with sample requests."

    def add_arguments(self, parser):
        parser.add_argument("--no-demo-users", action="store_true",
                            help="Only create the document types.")

    def handle(self, *args, **options):
        for item in DOCUMENTS:
            slug = item.pop("slug")
            DocumentType.objects.update_or_create(slug=slug, defaults=item)
            item["slug"] = slug
        self.stdout.write(self.style.SUCCESS(f"{len(DOCUMENTS)} document types ready."))
        if options["no_demo_users"]:
            return

        staff, _ = User.objects.get_or_create(
            email="staff@barangay.gov.ph",
            defaults=dict(full_name="Maria Santos (Secretary)", is_staff=True, email_verified=True),
        )
        resident, _ = User.objects.get_or_create(
            email="juan@example.com",
            defaults=dict(full_name="Juan Dela Cruz", address="Block 4 Lot 12, Purok 2",
                          mobile="09175550192", birth_date=date(1996, 5, 14), email_verified=True),
        )
        if not resident.requests.exists():
            today = timezone.localdate()
            samples = [
                ("barangay-clearance", "Local employment", DocumentRequest.Status.READY, 2),
                ("certificate-of-indigency", "Medical or financial assistance", DocumentRequest.Status.FOR_PAYMENT, 3),
                ("certificate-of-residency", "Postal ID / National ID / Passport", DocumentRequest.Status.COMPLETED, -20),
                ("business-clearance", "Business permit", DocumentRequest.Status.PENDING, 4),
            ]
            for slug, purpose, status, days in samples:
                doc = DocumentType.objects.get(slug=slug)
                obj = DocumentRequest(
                    resident=resident, document_type=doc, purpose=purpose, full_name=resident.full_name,
                    mobile=resident.mobile, address=resident.address, birth_date=resident.birth_date,
                    pickup_date=today + timedelta(days=days), pickup_slot="morning",
                    status=status, fee=doc.fee,
                )
                obj.id_file.save("demo_id.txt", ContentFile(b"demo placeholder - not a real ID"), save=False)
                obj.save()
                StatusLog.objects.create(request=obj, status=DocumentRequest.Status.PENDING,
                                         note="Request submitted online.", changed_by=resident)
                if status != DocumentRequest.Status.PENDING:
                    StatusLog.objects.create(request=obj, status=status, changed_by=staff)
        self.stdout.write(self.style.SUCCESS(
            "Demo accounts ready:\n  Staff:    staff@barangay.gov.ph\n  Resident: juan@example.com\n"
            "(Sign in with the emailed code. In demo mode the code is shown on screen.)"
        ))
