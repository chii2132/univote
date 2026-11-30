import secrets

from django.contrib.auth.models import AbstractUser, UserManager as DjangoUserManager
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.utils import timezone


PROGRAM_CHOICES = [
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
]

YEAR_LEVEL_CHOICES = [
    ("1st Year", "1st Year"),
    ("2nd Year", "2nd Year"),
    ("3rd Year", "3rd Year"),
    ("4th Year", "4th Year"),
    ("5th Year", "5th Year"),
]


class VotingUserManager(DjangoUserManager):
    def create_superuser(self, username, email=None, password=None, **extra_fields):
        extra_fields.setdefault("role", "admin")
        extra_fields.setdefault("voter_status", "approved")
        return super().create_superuser(username, email, password, **extra_fields)


class User(AbstractUser):
    class Role(models.TextChoices):
        STUDENT = "student", "Student"
        OFFICER = "officer", "Election Officer"
        ADMIN = "admin", "Administrator"

    class VoterStatus(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        SUSPENDED = "suspended", "Suspended"

    role = models.CharField(max_length=12, choices=Role.choices, default=Role.STUDENT)
    student_id = models.CharField(max_length=32, unique=True, null=True, blank=True)
    program = models.CharField(max_length=40, choices=PROGRAM_CHOICES, blank=True)
    program_other = models.CharField(max_length=120, blank=True)
    year_level = models.CharField(max_length=20, blank=True)
    enrollment_proof = models.FileField(upload_to="enrollment_proofs/", blank=True)
    voter_status = models.CharField(
        max_length=12, choices=VoterStatus.choices, default=VoterStatus.PENDING
    )
    objects = VotingUserManager()

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=~Q(role="student")
                | (Q(student_id__isnull=False) & ~Q(student_id="")),
                name="student_requires_student_id",
            )
        ]

    def clean(self):
        super().clean()
        if self.role == self.Role.STUDENT and not (self.student_id or "").strip():
            raise ValidationError(
                {"student_id": "Student ID number is required for student accounts."}
            )
        if self.role == self.Role.STUDENT and not self.program:
            raise ValidationError({"program": "Select your academic program."})
        if self.role == self.Role.STUDENT and self.program == "other" and not self.program_other.strip():
            raise ValidationError({"program_other": "Enter your program name."})

    @property
    def can_manage_election(self):
        return self.is_superuser or self.role in {self.Role.OFFICER, self.Role.ADMIN}

    @property
    def can_administer_election(self):
        return self.is_superuser or self.role == self.Role.ADMIN


class Election(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        OPEN = "open", "Open"
        CLOSED = "closed", "Closed"
        PUBLISHED = "published", "Published"

    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.title

    @property
    def voting_is_open(self):
        return (
            self.status == self.Status.OPEN
            and self.starts_at <= timezone.now() <= self.ends_at
        )

    @property
    def schedule_state(self):
        now = timezone.now()
        if self.status == self.Status.DRAFT:
            return self.get_status_display()
        if self.status == self.Status.CLOSED:
            return self.get_status_display()
        if self.status == self.Status.PUBLISHED:
            return self.get_status_display()
        if now < self.starts_at:
            return "Scheduled"
        if now > self.ends_at:
            return "Voting window ended"
        return "Open now"

    @property
    def candidate_details_locked(self):
        return self.status in {self.Status.CLOSED, self.Status.PUBLISHED} or self.ballots.exists()


class Candidate(models.Model):
    election = models.ForeignKey(Election, on_delete=models.CASCADE, related_name="candidates")
    name = models.CharField(max_length=120)
    program = models.CharField(max_length=40, choices=PROGRAM_CHOICES, blank=True)
    program_other = models.CharField(max_length=120, blank=True)
    year_level = models.CharField(max_length=20, choices=YEAR_LEVEL_CHOICES, blank=True)
    position = models.CharField(max_length=80)
    party = models.CharField(max_length=120, default="Independent")
    platform = models.TextField()

    class Meta:
        ordering = ["position", "name"]

    def __str__(self):
        return f"{self.name} — {self.position}"

    @property
    def symbol(self):
        return "".join(part[0] for part in self.name.split()[:2]).upper()


class Ballot(models.Model):
    election = models.ForeignKey(Election, on_delete=models.PROTECT, related_name="ballots")
    voter = models.ForeignKey(User, on_delete=models.PROTECT, related_name="ballots")
    receipt = models.CharField(max_length=64, unique=True, default=secrets.token_hex)
    cast_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["election", "voter"], name="one_ballot_per_voter_election")
        ]


class VoteChoice(models.Model):
    ballot = models.ForeignKey(Ballot, on_delete=models.CASCADE, related_name="choices")
    position = models.CharField(max_length=80)
    candidate = models.ForeignKey(
        Candidate, on_delete=models.PROTECT, related_name="vote_choices", null=True, blank=True
    )
    abstained = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["ballot", "position"], name="one_choice_per_ballot_position")
        ]


class AuditLog(models.Model):
    actor = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="audit_events"
    )
    event = models.CharField(max_length=255)
    level = models.CharField(max_length=12, default="info")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.created_at:%Y-%m-%d %H:%M} {self.event}"
