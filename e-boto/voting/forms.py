from django import forms
from django.conf import settings
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from .models import (
    Candidate,
    Election,
    PROGRAM_CHOICES,
    User,
    YEAR_LEVEL_CHOICES,
)


class LoginForm(AuthenticationForm):
    username = forms.CharField(
        label="Student ID or email address",
        widget=forms.TextInput(
            attrs={
                "autofocus": True,
                "autocomplete": "username",
                "placeholder": "Enter your student ID or email",
            }
        ),
    )
    password = forms.CharField(
        label="Password",
        strip=False,
        widget=forms.PasswordInput(
            attrs={"autocomplete": "current-password", "placeholder": "Enter your password"}
        ),
    )

    def get_invalid_login_error(self):
        return ValidationError(
            _(
                "We couldn't sign you in. Check your student ID/email and password, "
                "then try again."
            ),
            code="invalid_login",
        )


class StudentSignupForm(UserCreationForm):
    email = forms.EmailField(
        widget=forms.EmailInput(
            attrs={
                "placeholder": "name@student.nemsu.edu.ph",
                "autocomplete": "email",
            }
        )
    )
    student_id = forms.CharField(
        max_length=32,
        label="Student ID number (required)",
        required=True,
        widget=forms.TextInput(
            attrs={
                "required": "required",
                "autocomplete": "off",
                "placeholder": "e.g. 2026-00123",
            }
        ),
    )
    program = forms.ChoiceField(
        label="Academic program",
        choices=[("", "Select your academic program"), *PROGRAM_CHOICES],
        required=True,
    )
    program_other = forms.CharField(
        label="Other program name",
        required=False,
        max_length=120,
        widget=forms.TextInput(attrs={"placeholder": "Enter your official program name"}),
    )
    year_level = forms.ChoiceField(
        label="Year level",
        choices=[(value, value) for value in ("1st Year", "2nd Year", "3rd Year", "4th Year", "5th Year")]
    )
    enrollment_proof = forms.FileField(required=False, label="Proof of enrollment")

    class Meta(UserCreationForm.Meta):
        model = User
        fields = (
            "first_name",
            "last_name",
            "student_id",
            "email",
            "program",
            "program_other",
            "year_level",
        )
        widgets = {
            "first_name": forms.TextInput(
                attrs={"placeholder": "Enter your first name", "autocomplete": "given-name"}
            ),
            "last_name": forms.TextInput(
                attrs={"placeholder": "Enter your last name", "autocomplete": "family-name"}
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.enrollment_proof_uploads_enabled = (
            settings.ENROLLMENT_PROOF_UPLOADS_ENABLED
        )
        if not self.enrollment_proof_uploads_enabled:
            self.fields.pop("enrollment_proof", None)
        self.fields["program_other"].widget.attrs["id"] = "id_program_other"
        self.fields["password1"].widget.attrs.update(
            {"placeholder": "Create a strong password", "autocomplete": "new-password"}
        )
        self.fields["password2"].widget.attrs.update(
            {"placeholder": "Enter your password again", "autocomplete": "new-password"}
        )

    def clean_student_id(self):
        value = self.cleaned_data["student_id"].strip()
        if not value:
            raise forms.ValidationError("Student ID number is required.")
        if User.objects.filter(Q(student_id__iexact=value) | Q(username__iexact=value)).exists():
            raise forms.ValidationError("An account already uses this student ID.")
        return value

    def clean_email(self):
        value = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=value).exists():
            raise forms.ValidationError("An account already uses this email.")
        return value

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("program") == "other" and not cleaned.get("program_other", "").strip():
            self.add_error("program_other", "Enter your academic program.")
        return cleaned

    def save(self, commit=True):
        user = super().save(commit=False)
        user.username = self.cleaned_data["student_id"]
        user.role = User.Role.STUDENT
        user.voter_status = User.VoterStatus.PENDING
        user.program = self.cleaned_data["program"]
        user.program_other = self.cleaned_data.get("program_other", "").strip()
        user.enrollment_proof = self.cleaned_data.get("enrollment_proof")
        if commit:
            user.save()
        return user


class CandidateForm(forms.ModelForm):
    POSITION_CHOICES = (
        ("President", "President"),
        ("Vice President", "Vice President"),
        ("Secretary", "Secretary"),
        ("Treasurer", "Treasurer"),
        ("Auditor", "Auditor"),
        ("Public Relations Officer", "Public Relations Officer"),
        ("Business Manager", "Business Manager"),
        ("Peace Officer", "Peace Officer"),
        ("Student Senator", "Student Senator"),
        ("other", "Other"),
    )

    name = forms.CharField(
        label="Candidate full name",
        max_length=120,
        widget=forms.TextInput(attrs={"placeholder": "Enter candidate's full name"}),
    )
    program = forms.ChoiceField(
        label="Academic program",
        choices=[("", "Select academic program"), *PROGRAM_CHOICES],
        required=True,
    )
    program_other = forms.CharField(
        label="Other program name",
        max_length=120,
        required=False,
        widget=forms.TextInput(attrs={"placeholder": "Enter the candidate's official program"}),
    )
    year_level = forms.ChoiceField(
        label="Year level",
        choices=[("", "Select year level"), *YEAR_LEVEL_CHOICES],
        required=True,
    )
    position = forms.ChoiceField(
        label="Position",
        choices=[("", "Select position"), *POSITION_CHOICES],
        required=True,
    )
    position_other = forms.CharField(
        label="Other position",
        max_length=80,
        required=False,
        widget=forms.TextInput(attrs={"placeholder": "Enter the official position title"}),
    )

    class Meta:
        model = Candidate
        fields = (
            "name",
            "program",
            "program_other",
            "year_level",
            "position",
            "position_other",
            "party",
            "platform",
        )
        widgets = {
            "party": forms.TextInput(
                attrs={"placeholder": "Choose a suggestion or enter a party name"}
            ),
            "platform": forms.Textarea(
                attrs={"rows": 4, "placeholder": "Summarize the candidate's priorities and plans"}
            ),
        }

    def __init__(self, *args, parties=(), **kwargs):
        super().__init__(*args, **kwargs)
        position_values = {value for value, _label in self.POSITION_CHOICES}
        if self.instance.pk and self.instance.position not in position_values:
            current_value = "__current__"
            self.fields["position"].choices = [
                *self.fields["position"].choices,
                (current_value, f"{self.instance.position} (current)"),
            ]
            self.initial["position"] = current_value
        self.party_suggestions = sorted(
            {party.strip() for party in parties if party and party.strip()} | {"Independent"},
            key=str.casefold,
        )
        self.fields["party"].widget.attrs["list"] = "candidate-party-choices"

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("program") == "other" and not cleaned.get("program_other", "").strip():
            self.add_error("program_other", "Enter the candidate's academic program.")
        if cleaned.get("position") == "other":
            position_other = cleaned.get("position_other", "").strip()
            if position_other:
                cleaned["position"] = position_other
            else:
                self.add_error("position_other", "Enter the candidate's position.")
        elif cleaned.get("position") == "__current__" and self.instance.pk:
            cleaned["position"] = self.instance.position
        return cleaned

    def clean_program_other(self):
        return self.cleaned_data.get("program_other", "").strip()

    def clean_position_other(self):
        return self.cleaned_data.get("position_other", "").strip()


class ElectionForm(forms.ModelForm):
    starts_at = forms.DateTimeField(
        input_formats=["%Y-%m-%dT%H:%M"],
        widget=forms.DateTimeInput(format="%Y-%m-%dT%H:%M", attrs={"type": "datetime-local"}),
    )
    ends_at = forms.DateTimeField(
        input_formats=["%Y-%m-%dT%H:%M"],
        widget=forms.DateTimeInput(format="%Y-%m-%dT%H:%M", attrs={"type": "datetime-local"}),
    )

    class Meta:
        model = Election
        fields = ("title", "description", "starts_at", "ends_at")
        widgets = {"description": forms.Textarea(attrs={"rows": 3})}

    def clean(self):
        cleaned = super().clean()
        start, end = cleaned.get("starts_at"), cleaned.get("ends_at")
        if start and end and end <= start:
            self.add_error("ends_at", "The end time must be after the start time.")
        return cleaned


class VoterFilterForm(forms.Form):
    q = forms.CharField(required=False, label="Search", max_length=120)
    status = forms.ChoiceField(
        required=False,
        choices=[("", "All statuses"), *User.VoterStatus.choices],
    )
    program = forms.ChoiceField(
        required=False,
        choices=[("", "All programs"), *PROGRAM_CHOICES],
    )
    year_level = forms.ChoiceField(
        required=False,
        choices=[("", "All year levels"), *YEAR_LEVEL_CHOICES],
    )


class AuditFilterForm(forms.Form):
    start_date = forms.DateField(
        required=False,
        input_formats=["%Y-%m-%d"],
        widget=forms.DateInput(attrs={"type": "date"}),
    )
    end_date = forms.DateField(
        required=False,
        input_formats=["%Y-%m-%d"],
        widget=forms.DateInput(attrs={"type": "date"}),
    )
    event = forms.CharField(required=False, max_length=120)
    actor = forms.CharField(required=False, max_length=120)
    level = forms.ChoiceField(
        required=False,
        choices=[("", "All levels"), ("info", "Info"), ("warn", "Warning"), ("error", "Error")],
    )

    def clean(self):
        cleaned = super().clean()
        start, end = cleaned.get("start_date"), cleaned.get("end_date")
        if start and end and end < start:
            self.add_error("end_date", "End date must be on or after the start date.")
        return cleaned


class RoleAssignmentForm(forms.Form):
    user_id = forms.IntegerField(min_value=1)
    role = forms.ChoiceField(choices=User.Role.choices)


class ProfileForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ("email", "program", "program_other", "year_level")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.role != User.Role.STUDENT:
            self.fields = {
                name: field
                for name, field in self.fields.items()
                if name == "email"
            }
            return
        self.fields["program"].required = self.instance.role == User.Role.STUDENT
        self.fields["program"].choices = [
            ("", "Select your academic program"),
            *PROGRAM_CHOICES,
        ]
        self.fields["program_other"].widget.attrs["placeholder"] = "Enter your official program name"

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("program") == "other" and not cleaned.get("program_other", "").strip():
            self.add_error("program_other", "Enter your academic program.")
        return cleaned
