from __future__ import annotations

import logging
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.core.security import hash_password
from app.db.models import CampusNotice, Complaint, DailyQueryMetric, Document, StaffUser
from app.seed.pdf_builder import build_simple_pdf
from app.services.document_service import DocumentService

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class SeedStaffProfile:
    username: str
    display_name: str
    role: str = "staff"


@dataclass(frozen=True)
class SeedCircular:
    filename: str
    title: str
    category: str
    uploaded_by: str
    updated_at: datetime
    pages: list[list[str]]


# Disabled display-only profiles so the Circular Library displays realistic
# administrative office desk attribution without creating usable backdoor logins.
SAMPLE_STAFF_PROFILES: list[SeedStaffProfile] = [
    SeedStaffProfile("accounts_desk", "Accounts Section"),
    SeedStaffProfile("exam_branch", "Examination Branch"),
    SeedStaffProfile("academic_desk", "Academic Section"),
    SeedStaffProfile("warden_office", "Hostel Warden Office"),
    SeedStaffProfile("library_desk", "Central Library Desk"),
    SeedStaffProfile("placement_cell", "Training & Placement Cell"),
]


SAMPLE_CIRCULARS: list[SeedCircular] = [
    SeedCircular(
        filename="Fee Schedule 2026-27.pdf",
        title="Fee Schedule Circular 2026-27",
        category="Fees",
        uploaded_by="accounts_desk",
        updated_at=datetime(2026, 12, 18, 9, 30, tzinfo=timezone.utc),
        pages=[
            [
                "## Section 1: Tuition Fee Due Dates",
                "Even semester tuition fee due without fine is 15 January 2026.",
                "With a late fine of Rs. 500, payment is accepted until 25 January 2026 at the Accounts Counter or student portal.",
                "Students paying after 25 January 2026 must obtain written permission from the Principal and pay an additional late fine of Rs. 1,000.",
                "",
                "## Section 2: Payment Modes & Office Hours",
                "Accepted payment modes include UPI, net banking via the official college student portal, and demand draft payable at Visakhapatnam.",
                "The Accounts Counter operates Monday to Saturday from 9:00 AM to 4:00 PM (lunch break 1:00 PM to 1:30 PM).",
                "No cash payments above Rs. 5,000 are accepted at the counter. Keep your payment receipt for semester registration.",
            ]
        ],
    ),
    SeedCircular(
        filename="B.Tech Sem Exam Timetable.pdf",
        title="B.Tech Regular Semester Exam Timetable",
        category="Timetable",
        uploaded_by="exam_branch",
        updated_at=datetime(2026, 12, 15, 10, 15, tzinfo=timezone.utc),
        pages=[
            [
                "## Section 1: Theory Examination Schedule",
                "B.Tech II-II and III-II Regular Semester Theory Exams begin on 19 February 2026 (9:30 AM - 12:30 PM).",
                "Forenoon session timing is 9:30 AM to 12:30 PM. Students must report to the examination hall 20 minutes before the start time.",
                "Mid-term internal examinations for even semester conclude on 07 February 2026.",
                "",
                "## Section 2: Practical Exams & Hall Tickets",
                "Laboratory practical examinations are scheduled from 10 February 2026 to 16 February 2026 by the respective departments.",
                "Hall tickets are distributed by the Examination Branch three working days prior to the first theory exam. Carry your valid College ID card.",
            ],
            [
                "## Section 3: Examination Hall Guidelines",
                "Electronic gadgets including smartwatches, Bluetooth earbuds, and programmable calculators are strictly prohibited inside the exam hall.",
                "Only transparent pouches, blue/black pens, and authorized non-programmable scientific calculators are allowed.",
                "Any student arriving more than 30 minutes after commencement will not be permitted to write the exam.",
            ],
        ],
    ),
    SeedCircular(
        filename="Bonafide & TC Guide.pdf",
        title="Bonafide & Transfer Certificate Guide",
        category="Certificates",
        uploaded_by="academic_desk",
        updated_at=datetime(2026, 12, 10, 11, 0, tzinfo=timezone.utc),
        pages=[
            [
                "## Section 1: Overview",
                "This guide describes the official procedure to request Bonafide, Study, Custodian, and Transfer Certificates (TC) from the Academic Section.",
                "",
                "## Section 2: Bonafide Certificate Procedure",
                "Submit the Bonafide request form at the Academic Section with your College ID card copy. Certificates are issued within 2 working days.",
                "State the purpose clearly on the request form (bank education loan, passport application, internship verification, or general study proof).",
                "A nominal processing fee of Rs. 50 applies for duplicate copies.",
                "",
                "## Section 3: Transfer Certificate (TC) & No Dues",
                "To apply for a Transfer Certificate (TC), complete the No Dues clearance form from the Library, Accounts Counter, Department Lab, and Hostel (if applicable).",
                "Submit the signed No Dues form to the Academic Section. Transfer Certificates are processed within 5 working days.",
            ]
        ],
    ),
    SeedCircular(
        filename="Hostel Rules Handbook.pdf",
        title="Hostel Rules & Curfew Handbook 2025-26",
        category="Hostel",
        uploaded_by="warden_office",
        updated_at=datetime(2026, 11, 28, 14, 20, tzinfo=timezone.utc),
        pages=[
            [
                "## Section 1: General Conduct & Quiet Hours",
                "Residents must maintain cleanliness in rooms and common corridors. Quiet study hours are observed daily from 9:30 PM to 6:00 AM.",
                "Electrical appliances such as induction stoves, room heaters, and high-wattage irons are strictly prohibited inside hostel rooms.",
                "",
                "## Section 2: Mess Timings",
                "Breakfast is served from 7:30 AM to 8:45 AM, Lunch from 12:30 PM to 2:00 PM, Evening snacks at 4:45 PM, and Dinner from 7:30 PM to 9:00 PM.",
                "",
                "## Section 3: Visitors",
                "Parents and authorized guardians may meet residents in the visitor lounge between 4:30 PM and 6:30 PM on weekdays and 10:00 AM to 5:00 PM on Sundays.",
                "",
                "## Section 4: Night Gate Closing & Outing Passes",
                "Hostel main gate closes at 8:30 PM on working days and 9:00 PM on Sundays. Outing passes require warden approval before 5:00 PM.",
                "Weekend home-leave requests must be submitted through the warden office by Friday 4:00 PM with parent confirmation.",
            ],
            [
                "## Section 5: Hostel Maintenance & Medical Desk",
                "Report electrical, plumbing, or Wi-Fi issues in the maintenance register at the Block Warden Desk before 10:00 AM.",
                "The campus first-aid clinic is open 8:00 AM to 8:00 PM with on-call ambulance support overnight for emergencies.",
            ],
        ],
    ),
    SeedCircular(
        filename="Exam Fee Circular Jan 2026.pdf",
        title="Examination Fee Circular - January 2026",
        category="Fees",
        uploaded_by="exam_branch",
        updated_at=datetime(2026, 12, 22, 9, 42, tzinfo=timezone.utc),
        pages=[
            [
                "## Section 1: Semester Exam Registration Fee",
                "Regular semester examination fee for all B.Tech II-II and III-II students is Rs. 1,500 per semester.",
                "Without late fine, examination fee payment closes on 20 January 2026.",
                "With a late fine of Rs. 200, exam fee payment is accepted until 24 January 2026 at the Exam Branch portal.",
                "With a late fine of Rs. 1,000, final payment window closes on 28 January 2026.",
                "",
                "## Section 2: Supplementary Examination Fee",
                "For supplementary exams: Rs. 500 for one subject, Rs. 750 for two subjects, Rs. 1,000 for three subjects, and Rs. 1,500 for four or more subjects.",
                "Students must retain the fee acknowledgment slip until hall tickets are issued.",
            ]
        ],
    ),
    SeedCircular(
        filename="Academic Calendar Even Sem 2026.pdf",
        title="Academic Calendar - Even Semester 2026",
        category="Timetable",
        uploaded_by="academic_desk",
        updated_at=datetime(2026, 12, 21, 16, 10, tzinfo=timezone.utc),
        pages=[
            [
                "## Section 1: Key Semester Dates",
                "Classwork for Even Semester resumes on 02 January 2026 for all B.Tech II, III, and IV year batches.",
                "Pongal vacation is observed from 12 January 2026 to 17 January 2026; classes reopen on 19 January 2026.",
                "First spell of instruction concludes on 05 February 2026; Mid-1 examinations run from 06 to 08 February 2026.",
                "",
                "## Section 2: Minimum Attendance Requirement",
                "Students must maintain at least 75 percent aggregate attendance to appear for regular semester examinations.",
                "Medical condonation between 65 and 74 percent requires verified hospital documentation submitted before the final attendance freeze.",
            ]
        ],
    ),
    SeedCircular(
        filename="Central Library Hours & Rules.pdf",
        title="Central Library Hours & Borrowing Rules",
        category="General",
        uploaded_by="library_desk",
        updated_at=datetime(2026, 12, 19, 11, 45, tzinfo=timezone.utc),
        pages=[
            [
                "## Section 1: Library Timings",
                "Central Library is open from 8:30 AM to 7:00 PM on working days and 9:00 AM to 4:00 PM on Saturdays.",
                "During end-semester examination weeks, reading hall hours extend until 9:00 PM.",
                "",
                "## Section 2: Book Borrowing & Overdue Policy",
                "Undergraduate students may borrow up to 4 books for 14 days using their College ID card.",
                "Late return overdue fine is Rs. 2 per book per day after the due date.",
                "Digital journals and IEEE e-library terminals are accessible on the first floor mezzanine.",
            ]
        ],
    ),
    SeedCircular(
        filename="ID Card & Duplicate Issue Notice.pdf",
        title="Student ID Card & Duplicate Issue Procedure",
        category="Certificates",
        uploaded_by="academic_desk",
        updated_at=datetime(2026, 12, 16, 14, 5, tzinfo=timezone.utc),
        pages=[
            [
                "## Section 1: Duplicate ID Card Request",
                "In case of a lost or damaged College ID card, submit the Duplicate ID Request Form at the Academic Section.",
                "Attach a copy of the Rs. 250 payment receipt from the Accounts Counter and one recent passport-size photograph.",
                "Replacement ID cards are issued within 4 working days from verification.",
            ]
        ],
    ),
    SeedCircular(
        filename="Hostel Mess Menu & Special Dinners.pdf",
        title="Hostel Mess Menu Schedule - Dec 2026",
        category="Hostel",
        uploaded_by="warden_office",
        updated_at=datetime(2026, 12, 14, 8, 50, tzinfo=timezone.utc),
        pages=[
            [
                "## Section 1: Weekly Special Schedule",
                "Wednesday dinner features special biryani (vegetarian and non-vegetarian counters separated).",
                "Sunday morning breakfast includes masala dosa with coconut chutney and sambar from 8:00 AM to 9:30 AM.",
                "Monthly mess committee feedback meetings are held on the first Saturday of every month at 4:00 PM.",
            ]
        ],
    ),
    SeedCircular(
        filename="Revaluation & Recounting Rules.pdf",
        title="Semester Revaluation & Recounting Circular",
        category="Fees",
        uploaded_by="exam_branch",
        updated_at=datetime(2026, 12, 12, 15, 30, tzinfo=timezone.utc),
        pages=[
            [
                "## Section 1: Recounting & Revaluation Fees",
                "Application window for recounting or revaluation stays open for 7 calendar days after official result publication.",
                "Recounting fee is Rs. 300 per subject and full script revaluation fee is Rs. 1,000 per subject.",
                "Photocopy of answer script can be requested for Rs. 500 per subject at the Examination Branch counter.",
            ]
        ],
    ),
    SeedCircular(
        filename="Campus Placement Orientation 2026.pdf",
        title="Campus Placement Training & Orientation Notice",
        category="General",
        uploaded_by="placement_cell",
        updated_at=datetime(2026, 12, 8, 12, 0, tzinfo=timezone.utc),
        pages=[
            [
                "## Section 1: Aptitude & Coding Bootcamps",
                "Pre-placement aptitude and DSA training sessions for B.Tech III-II students begin on 22 January 2026 in Auditorium Hall B.",
                "Attendance at resume review clinics is recommended for students registering for summer internship drives.",
                "Office hours for Training & Placement Cell: Monday to Friday, 9:30 AM to 4:30 PM, Block C Second Floor.",
            ]
        ],
    ),
    SeedCircular(
        filename="Anti-Ragging & Campus Safety Charter.pdf",
        title="Anti-Ragging & Campus Safety Notice 2026",
        category="General",
        uploaded_by="academic_desk",
        updated_at=datetime(2026, 12, 2, 10, 0, tzinfo=timezone.utc),
        pages=[
            [
                "## Section 1: Zero Tolerance Policy",
                "Raghu Institute of Science and Technology strictly enforces a zero-tolerance anti-ragging policy across campus, hostels, and transit routes.",
                "Students may approach any faculty member, Anti-Ragging Committee coordinator, or Hostel Warden to report concerns confidentially.",
                "The 24/7 Campus Security Desk is located at the Main Gate Pavilion.",
            ]
        ],
    ),
]


def _seed_display_staff_profiles(db: Session) -> None:
    for profile in SAMPLE_STAFF_PROFILES:
        existing = db.execute(
            select(StaffUser).where(StaffUser.username == profile.username)
        ).scalar_one_or_none()
        if existing is not None:
            continue
        db.add(
            StaffUser(
                username=profile.username,
                display_name=profile.display_name,
                # Random unguessable hash + is_active=False ensures display-only office labels cannot log in.
                password_hash=hash_password(secrets.token_urlsafe(32)),
                role=profile.role,
                is_active=False,
            )
        )
    db.commit()


def _seed_sample_metrics(db: Session) -> None:
    has_metrics = db.execute(select(DailyQueryMetric.metric_date)).first()
    if has_metrics is not None:
        return

    today = datetime.now(timezone.utc).date()
    sample_rows = [
        (6, 48, 39, 9, 2),
        (5, 62, 51, 11, 3),
        (4, 54, 46, 8, 1),
        (3, 89, 75, 14, 4),
        (2, 112, 96, 16, 5),
        (1, 76, 65, 11, 2),
        (0, 41, 35, 6, 1),
    ]
    for days_ago, total, grounded, fallback, pii in sample_rows:
        d = today - timedelta(days=days_ago)
        db.add(
            DailyQueryMetric(
                metric_date=d.strftime("%Y-%m-%d"),
                total_queries=total,
                grounded_answers=grounded,
                office_fallbacks=fallback,
                pii_blocked=pii,
                updated_at=datetime.now(timezone.utc),
            )
        )
    db.commit()


def _seed_sample_notices(db: Session) -> None:
    if db.execute(select(CampusNotice.id)).first() is not None:
        return
    now = datetime.now(timezone.utc)
    samples = [
        CampusNotice(
            title="Even Semester Tuition Fee Reminder",
            message="Tuition fee payment without late fine closes on 15 January 2026. Pay via the official student portal or Accounts Counter (9:00 AM – 4:00 PM).",
            severity="urgent",
            category="Fees",
            posted_by="Accounts Section",
            created_at=now - timedelta(hours=2),
        ),
        CampusNotice(
            title="Exam Fee Registration Closing Soon",
            message="B.Tech II-II & III-II regular exam registration without late fine ends on 20 January 2026. Keep your fee receipt safely.",
            severity="warning",
            category="Exams",
            posted_by="Examination Branch",
            created_at=now - timedelta(hours=8),
        ),
        CampusNotice(
            title="Pongal Vacation Schedule",
            message="Classes remain closed from 12 January to 17 January 2026 for Pongal vacation. Regular classwork resumes on 19 January 2026.",
            severity="info",
            category="Timetable",
            posted_by="Academic Section",
            created_at=now - timedelta(days=1),
        ),
        CampusNotice(
            title="Hostel Water Maintenance Window",
            message="Routine overhead tank cleaning in Block B Hostel today from 2:00 PM to 4:00 PM. Residents are advised to store drinking water in advance.",
            severity="warning",
            category="Hostel",
            posted_by="Hostel Warden Office",
            created_at=now - timedelta(days=1, hours=5),
        ),
    ]
    db.add_all(samples)
    db.commit()


def _seed_sample_complaints(db: Session) -> None:
    if db.execute(select(Complaint.id)).first() is not None:
        return
    now = datetime.now(timezone.utc)
    samples = [
        Complaint(
            reference_code="CMP-2026-8A1F",
            category="Hostel",
            subject="Wi-Fi signal weak on Block A 3rd floor",
            description="Students on the east wing of Block A 3rd floor lose Wi-Fi connectivity frequently during evening study hours (7 PM – 10 PM).",
            status="in_progress",
            admin_note="IT maintenance team inspected the corridor router; replacement access point scheduled this week.",
            created_at=now - timedelta(days=2),
            updated_at=now - timedelta(hours=12),
        ),
        Complaint(
            reference_code="CMP-2026-4C9B",
            category="Library",
            subject="Extend reading hall timing before mid exams",
            description="Many day scholars and hostel students requested reading hall hours be extended past 7:00 PM during mid-term preparation week.",
            status="open",
            admin_note=None,
            created_at=now - timedelta(hours=9),
            updated_at=now - timedelta(hours=9),
        ),
    ]
    db.add_all(samples)
    db.commit()


def seed_sample_circulars(db: Session, doc_service: DocumentService, settings: Settings) -> int:
    if not settings.seed_sample_documents:
        return 0

    _seed_display_staff_profiles(db)

    existing_filenames = set(db.execute(select(Document.filename)).scalars().all())
    seeded = 0
    for item in SAMPLE_CIRCULARS:
        if item.filename in existing_filenames:
            continue
        pdf_bytes = build_simple_pdf(item.title, item.pages)
        doc = doc_service.create_document(
            db=db,
            filename=item.filename,
            data=pdf_bytes,
            category=item.category,
            title=item.title,
            uploaded_by=item.uploaded_by,
            run_index_sync=True,
        )
        doc.created_at = item.updated_at
        doc.updated_at = item.updated_at
        db.commit()
        seeded += 1

    # Seed realistic aggregate metrics, notices, and complaints in non-testing environments
    if settings.app_env != "testing":
        _seed_sample_metrics(db)
        _seed_sample_notices(db)
        _seed_sample_complaints(db)

    if seeded > 0:
        logger.info("Seeded and indexed %d official circular(s).", seeded)
    return seeded
