from datetime import timedelta

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .forms import StudentSignupForm
from .models import AuditLog, Ballot, Candidate, Election, User, VoteChoice


class VotingWorkflowTests(TestCase):
    def setUp(self):
        self.student = User.objects.create_user(
            username="2024-001",
            email="student@nemsu.edu.ph",
            password="SecurePass123!",
            role=User.Role.STUDENT,
            student_id="2024-001",
            program="bs_information_technology",
            voter_status=User.VoterStatus.APPROVED,
        )
        self.officer = User.objects.create_user(
            username="officer",
            password="SecurePass123!",
            role=User.Role.OFFICER,
        )
        self.admin = User.objects.create_user(
            username="admin",
            password="SecureAdminPass123!",
            role=User.Role.ADMIN,
        )
        self.election = Election.objects.create(
            title="Student Council Election",
            starts_at=timezone.now() - timedelta(hours=1),
            ends_at=timezone.now() + timedelta(days=1),
            status=Election.Status.OPEN,
        )
        self.candidate = Candidate.objects.create(
            election=self.election,
            name="Alex Garcia",
            position="President",
            party="Unity",
            platform="Better student representation.",
        )

    def test_student_can_sign_in_with_student_id(self):
        self.assertTrue(self.client.login(username="2024-001", password="SecurePass123!"))
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 200)

    def test_unapproved_student_cannot_vote(self):
        self.student.voter_status = User.VoterStatus.PENDING
        self.student.save()
        self.client.force_login(self.student)
        response = self.client.get(reverse("ballot"))
        self.assertRedirects(response, reverse("dashboard"))
        self.assertEqual(Ballot.objects.count(), 0)

    def test_student_submits_only_one_complete_ballot(self):
        self.client.force_login(self.student)
        response = self.client.post(
            reverse("ballot"),
            {"choice_0": str(self.candidate.pk)},
        )
        self.assertRedirects(response, reverse("ballot"))
        self.assertEqual(Ballot.objects.filter(election=self.election).count(), 1)
        self.assertEqual(VoteChoice.objects.get().candidate, self.candidate)

        self.client.post(reverse("ballot"), {"choice_0": "abstain"})
        self.assertEqual(Ballot.objects.filter(election=self.election).count(), 1)

    def test_ballot_page_renders_position_hierarchy_and_progress(self):
        self.client.force_login(self.student)
        response = self.client.get(reverse("ballot"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "How to vote")
        self.assertContains(response, "Ballot progress")
        self.assertContains(response, "0 of 1 positions selected")
        self.assertContains(response, "President")
        self.assertContains(response, "Submit ballot")
        self.assertContains(response, 'data-ballot-position')

    def test_candidate_creation_saves_academic_information(self):
        self.client.force_login(self.officer)
        response = self.client.post(
            reverse("candidates"),
            {
                "name": "Jamie Santos",
                "program": "bs_information_technology",
                "program_other": "",
                "year_level": "2nd Year",
                "position": "Secretary",
                "party": "Student Voice",
                "platform": "Improve student communication.",
            },
        )

        self.assertRedirects(response, reverse("candidates"))
        candidate = Candidate.objects.get(name="Jamie Santos")
        self.assertEqual(candidate.program, "bs_information_technology")
        self.assertEqual(candidate.year_level, "2nd Year")

    def test_candidate_position_other_requires_and_saves_custom_position(self):
        self.client.force_login(self.officer)
        data = {
            "name": "Jamie Santos",
            "program": "bs_information_technology",
            "program_other": "",
            "year_level": "2nd Year",
            "position": "other",
            "position_other": "",
            "party": "Student Voice",
            "platform": "Improve student communication.",
        }
        response = self.client.post(reverse("candidates"), data)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Enter the candidate&#x27;s position.")
        self.assertFalse(Candidate.objects.filter(name="Jamie Santos").exists())

        data["position_other"] = "College Representative"
        response = self.client.post(reverse("candidates"), data)
        self.assertRedirects(response, reverse("candidates"))
        self.assertTrue(
            Candidate.objects.filter(name="Jamie Santos", position="College Representative").exists()
        )

    def test_party_field_suggests_existing_parties_but_accepts_custom_value(self):
        Candidate.objects.create(
            election=self.election,
            name="Party Member",
            program="bs_information_technology",
            year_level="1st Year",
            position="Secretary",
            party="Campus Voice",
            platform="Existing party option.",
        )
        self.client.force_login(self.officer)
        response = self.client.get(reverse("candidates"))
        self.assertContains(response, '<label for="id_name">Candidate full name:</label>')
        self.assertContains(response, '<select name="position"')
        self.assertContains(response, '<option value="President">President</option>')
        self.assertContains(response, '<option value="other">Other</option>')
        self.assertContains(response, '<datalist id="candidate-party-choices">')
        self.assertContains(response, '<option value="Campus Voice"></option>')
        self.assertContains(response, '<option value="Independent"></option>')

        response = self.client.post(
            reverse("candidates"),
            {
                "name": "Custom Party Candidate",
                "program": "bs_information_technology",
                "program_other": "",
                "year_level": "3rd Year",
                "position": "Auditor",
                "position_other": "",
                "party": "New Student Coalition",
                "platform": "A custom typed party.",
            },
        )
        self.assertRedirects(response, reverse("candidates"))
        self.assertTrue(
            Candidate.objects.filter(
                name="Custom Party Candidate", party="New Student Coalition"
            ).exists()
        )

    def test_edit_candidate_preserves_a_custom_existing_position(self):
        self.candidate.position = "College Representative"
        self.candidate.save()
        self.client.force_login(self.officer)

        response = self.client.get(reverse("edit_candidate", args=[self.candidate.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "College Representative (current)")

        response = self.client.post(
            reverse("edit_candidate", args=[self.candidate.pk]),
            {
                "name": self.candidate.name,
                "program": "bs_information_technology",
                "program_other": "",
                "year_level": "2nd Year",
                "position": "__current__",
                "position_other": "",
                "party": self.candidate.party,
                "platform": self.candidate.platform,
            },
        )
        self.assertRedirects(response, reverse("candidates"))
        self.candidate.refresh_from_db()
        self.assertEqual(self.candidate.position, "College Representative")

    def test_candidate_other_program_requires_program_name(self):
        self.client.force_login(self.officer)
        response = self.client.post(
            reverse("candidates"),
            {
                "name": "Jamie Santos",
                "program": "other",
                "program_other": "",
                "year_level": "2nd Year",
                "position": "Secretary",
                "party": "Student Voice",
                "platform": "Improve student communication.",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Enter the candidate&#x27;s academic program.")
        self.assertFalse(Candidate.objects.filter(name="Jamie Santos").exists())

    def test_candidate_academic_details_appear_on_roster_and_ballot(self):
        self.candidate.program = "bs_information_technology"
        self.candidate.year_level = "3rd Year"
        self.candidate.save()

        self.client.force_login(self.officer)
        roster = self.client.get(reverse("candidates"))
        self.assertContains(roster, "Information Technology (BSIT)")
        self.assertContains(roster, "3rd Year")

        self.client.force_login(self.student)
        ballot = self.client.get(reverse("ballot"))
        self.assertContains(ballot, "Information Technology (BSIT) · 3rd Year")

    def test_candidate_cannot_be_submitted_from_another_election(self):
        other_election = Election.objects.create(
            title="Other Election",
            starts_at=timezone.now() - timedelta(hours=1),
            ends_at=timezone.now() + timedelta(days=1),
            status=Election.Status.OPEN,
        )
        Election.objects.filter(pk=other_election.pk).update(
            created_at=timezone.now() - timedelta(days=2)
        )
        other_candidate = Candidate.objects.create(
            election=other_election,
            name="Unauthorised Candidate",
            position="President",
            platform="No.",
        )
        self.client.force_login(self.student)
        self.client.post(reverse("ballot"), {"choice_0": str(other_candidate.pk)})
        self.assertEqual(Ballot.objects.count(), 0)

    def test_registration_creates_pending_student(self):
        response = self.client.post(
            reverse("register"),
            {
                "first_name": "New",
                "last_name": "Student",
                "student_id": "2026-099",
                "email": "new@student.nemsu.edu.ph",
                "program": "bs_information_technology",
                "program_other": "",
                "year_level": "1st Year",
                "password1": "StrongPass123!Campus",
                "password2": "StrongPass123!Campus",
            },
        )
        self.assertRedirects(response, reverse("dashboard"))
        user = User.objects.get(student_id="2026-099")
        self.assertEqual(user.voter_status, User.VoterStatus.PENDING)
        self.assertEqual(user.program, "bs_information_technology")
        self.assertTrue(user.check_password("StrongPass123!Campus"))

    def test_other_program_requires_program_name(self):
        response = self.client.post(
            reverse("register"),
            {
                "first_name": "Other",
                "last_name": "Program",
                "student_id": "2026-101",
                "email": "other@student.nemsu.edu.ph",
                "program": "other",
                "program_other": "",
                "year_level": "1st Year",
                "password1": "StrongPass123!Campus",
                "password2": "StrongPass123!Campus",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Enter your academic program.")
        self.assertFalse(User.objects.filter(student_id="2026-101").exists())

    def test_other_program_name_is_saved(self):
        response = self.client.post(
            reverse("register"),
            {
                "first_name": "Other",
                "last_name": "Program",
                "student_id": "2026-102",
                "email": "other2@student.nemsu.edu.ph",
                "program": "other",
                "program_other": "Bachelor of Fine Arts",
                "year_level": "1st Year",
                "password1": "StrongPass123!Campus",
                "password2": "StrongPass123!Campus",
            },
        )
        self.assertRedirects(response, reverse("dashboard"))
        user = User.objects.get(student_id="2026-102")
        self.assertEqual(user.program_other, "Bachelor of Fine Arts")

    def test_registration_requires_student_id(self):
        response = self.client.post(
            reverse("register"),
            {
                "first_name": "No",
                "last_name": "ID",
                "email": "noid@student.nemsu.edu.ph",
                "program": "bs_information_technology",
                "program_other": "",
                "year_level": "1st Year",
                "password1": "StrongPass123!Campus",
                "password2": "StrongPass123!Campus",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Student ID number is required")
        self.assertFalse(User.objects.filter(email="noid@student.nemsu.edu.ph").exists())

    def test_registration_form_marks_student_id_required(self):
        response = self.client.get(reverse("register"))
        self.assertContains(response, 'name="student_id"')
        self.assertContains(response, 'name="student_id" required')
        self.assertContains(response, "Academic information")
        self.assertContains(response, "Information Technology (BSIT)")
        self.assertContains(response, 'data-toggle-password="id_password1"')
        self.assertContains(response, 'data-toggle-password="id_password2"')

    @override_settings(ENROLLMENT_PROOF_UPLOADS_ENABLED=False)
    def test_registration_disables_enrollment_upload_when_storage_is_unavailable(self):
        response = self.client.get(reverse("register"))
        form = StudentSignupForm()
        self.assertNotIn("enrollment_proof", form.fields)
        self.assertNotContains(response, 'name="enrollment_proof"')
        self.assertContains(response, "Enrollment document uploads are unavailable")

    def test_login_form_has_placeholders_and_password_visibility_toggle(self):
        response = self.client.get(reverse("login"))
        self.assertContains(response, "Enter your student ID or email")
        self.assertContains(response, "Enter your password")
        self.assertContains(response, 'data-toggle-password="id_password"')

    def test_login_form_hides_inline_error_when_there_are_no_authentication_errors(self):
        response = self.client.get(reverse("login"))
        self.assertNotContains(response, 'class="login-auth-error"')

    def test_invalid_login_error_is_near_fields_and_does_not_identify_which_credential_failed(self):
        self.student.set_password("KnownTestPassword123!")
        self.student.save()
        errors = []
        for username in (self.student.student_id, "unknown-student-id"):
            response = self.client.post(
                reverse("login"),
                {"username": username, "password": "wrong-password"},
            )
            self.assertEqual(response.status_code, 200)
            self.assertContains(response, "Check your student ID/email and password")
            self.assertContains(response, 'id="login-auth-error"')
            self.assertNotContains(response, 'class="auth-messages"')
            errors.append(str(response.context["form"].non_field_errors()[0]))
        self.assertEqual(errors[0], errors[1])

    def test_program_choices_include_other(self):
        form = StudentSignupForm()
        self.assertIn(("bs_information_technology", "Information Technology (BSIT)"), form.fields["program"].choices)
        self.assertIn(("other", "Other program"), form.fields["program"].choices)

    def test_students_cannot_access_voter_queue(self):
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(reverse("registrations")).status_code, 403)

    def test_staff_pages_render(self):
        self.client.force_login(self.officer)
        paths = (
            "dashboard",
            "candidates",
            "registrations",
            "results",
            "profile",
        )
        for path in paths:
            with self.subTest(path=path):
                self.assertEqual(self.client.get(reverse(path)).status_code, 200)
        self.assertEqual(self.client.get(reverse("election_settings")).status_code, 403)
        self.assertEqual(self.client.get(reverse("audit_logs")).status_code, 403)
        self.assertEqual(self.client.get(reverse("admin_accounts")).status_code, 403)
        self.assertEqual(self.client.get(reverse("turnout_report")).status_code, 403)
        self.assertEqual(
            self.client.get(reverse("edit_candidate", args=[self.candidate.pk])).status_code,
            200,
        )
        response = self.client.get(reverse("profile"))
        self.assertContains(response, "Officer Account Settings")
        self.assertContains(response, 'class="sidebar-account"')
        self.assertNotContains(response, 'class="sidebar-account-name"')
        self.assertContains(response, "officer")
        self.assertContains(response, "Election Officer")
        self.assertNotContains(response, 'class="user-pill"')
        self.assertContains(response, 'class="topbar"')
        self.assertContains(response, "NEMSU Voting Platform")
        self.assertContains(response, 'id="menuToggle"')
        self.assertContains(response, "Voter Management")
        self.assertContains(response, "Election Management")
        self.assertNotContains(response, "System Administration")
        self.assertNotContains(response, 'class="ico"')
        self.assertNotContains(response, "Academic program")
        self.assertContains(response, 'name="email"')
        self.assertContains(response, "Save account settings")
        self.assertContains(response, 'class="sidebar-logout"')
        self.assertNotContains(response, '<button class="btn ghost small" type="submit">Logout</button>')
        self.assertContains(response, "Password &amp; security")
        self.assertContains(response, 'name="old_password"')

        voter_queue = self.client.get(reverse("registrations"))
        self.assertContains(voter_queue, "Bulk update voter status")
        self.assertContains(voter_queue, "data-bulk-selected-count")
        self.assertContains(voter_queue, "Select voters in the table")

    def test_administrator_can_access_administration_tools(self):
        self.client.force_login(self.admin)
        for path in (
            "election_settings",
            "audit_logs",
            "admin_accounts",
            "turnout_report",
            "election_archive",
        ):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(reverse(path)).status_code, 200)

    def test_staff_can_change_password_without_being_logged_out(self):
        self.officer.set_password("CurrentAdminPass123!")
        self.officer.save()
        self.client.force_login(self.officer)

        response = self.client.post(
            reverse("profile"),
            {
                "change_password": "1",
                "old_password": "CurrentAdminPass123!",
                "new_password1": "NewSecureAdminPass456!",
                "new_password2": "NewSecureAdminPass456!",
            },
        )

        self.assertRedirects(response, reverse("profile"))
        self.officer.refresh_from_db()
        self.assertTrue(self.officer.check_password("NewSecureAdminPass456!"))
        self.assertEqual(self.client.get(reverse("profile")).status_code, 200)

    def test_student_profile_does_not_show_administration_security_controls(self):
        self.client.force_login(self.student)
        response = self.client.get(reverse("profile"))
        self.assertNotContains(response, "Password &amp; security")
        self.assertNotContains(response, "Election access")

    def test_student_navigation_keeps_personal_profile_label(self):
        self.client.force_login(self.student)
        response = self.client.get(reverse("profile"))
        self.assertContains(response, "My Profile")
        self.assertContains(response, "Election")
        self.assertContains(response, "Account")
        self.assertNotContains(response, "Administration Settings")
        self.assertContains(response, "Academic program")

    def test_staff_can_approve_pending_voter(self):
        self.student.voter_status = User.VoterStatus.PENDING
        self.student.save()
        self.client.force_login(self.officer)
        response = self.client.post(
            reverse("update_voter_status", args=[self.student.pk, "approved"])
        )
        self.assertRedirects(response, reverse("registrations"))
        self.student.refresh_from_db()
        self.assertEqual(self.student.voter_status, User.VoterStatus.APPROVED)

    def test_voter_queue_filters_and_bulk_updates_with_audit_events(self):
        pending = User.objects.create_user(
            username="pending-002",
            password="SecureStudentPass123!",
            first_name="Pending",
            last_name="Student",
            email="pending@nemsu.edu.ph",
            role=User.Role.STUDENT,
            student_id="2024-002",
            program="bs_information_technology",
            year_level="1st Year",
            voter_status=User.VoterStatus.PENDING,
        )
        self.client.force_login(self.officer)
        response = self.client.get(
            reverse("registrations"),
            {
                "q": "Pending",
                "status": "pending",
                "program": "bs_information_technology",
                "year_level": "1st Year",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, pending.email)
        self.assertNotContains(response, self.student.email)

        response = self.client.post(
            reverse("registrations"),
            {
                "action": "bulk_update",
                "status": "approved",
                "voter_ids": [str(pending.pk)],
            },
        )
        self.assertRedirects(response, reverse("registrations"))
        pending.refresh_from_db()
        self.assertEqual(pending.voter_status, User.VoterStatus.APPROVED)
        self.assertTrue(
            AuditLog.objects.filter(actor=self.officer, event__contains=pending.username).exists()
        )

    def test_admin_can_assign_roles_but_cannot_change_own_role(self):
        self.client.force_login(self.admin)
        response = self.client.post(
            reverse("admin_accounts"),
            {"user_id": self.student.pk, "role": User.Role.OFFICER},
        )
        self.assertRedirects(response, reverse("admin_accounts"))
        self.student.refresh_from_db()
        self.assertEqual(self.student.role, User.Role.OFFICER)

        response = self.client.post(
            reverse("admin_accounts"),
            {"user_id": self.admin.pk, "role": User.Role.OFFICER},
        )
        self.assertRedirects(response, reverse("admin_accounts"))
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.role, User.Role.ADMIN)

    def test_scheduled_election_closeout_and_archive_are_read_only(self):
        self.election.status = Election.Status.DRAFT
        self.election.starts_at = timezone.now() + timedelta(hours=1)
        self.election.ends_at = timezone.now() + timedelta(days=1)
        self.election.save()
        self.client.force_login(self.admin)
        response = self.client.get(reverse("election_settings"))
        self.assertContains(response, "Election readiness")
        self.assertContains(response, "Schedule election")

        response = self.client.post(reverse("election_transition", args=["schedule"]))
        self.assertRedirects(response, reverse("election_settings"))
        self.election.refresh_from_db()
        self.assertEqual(self.election.status, Election.Status.OPEN)
        self.assertFalse(self.election.voting_is_open)
        self.assertEqual(self.election.schedule_state, "Scheduled")

        self.client.post(reverse("election_transition", args=["close"]))
        self.election.refresh_from_db()
        self.assertEqual(self.election.status, Election.Status.CLOSED)
        self.client.post(reverse("election_transition", args=["publish"]))
        self.election.refresh_from_db()
        self.assertEqual(self.election.status, Election.Status.PUBLISHED)

        response = self.client.get(reverse("election_archive"))
        self.assertContains(response, self.election.title)
        response = self.client.get(reverse("election_results", args=[self.election.pk]))
        self.assertEqual(response.status_code, 200)

        response = self.client.get(reverse("election_settings"), {"new": "1"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Save draft")

    def test_turnout_report_suppresses_groups_smaller_than_five(self):
        for index in range(4):
            User.objects.create_user(
                username=f"it-student-{index}",
                password="SecureStudentPass123!",
                email=f"it{index}@nemsu.edu.ph",
                role=User.Role.STUDENT,
                student_id=f"IT-{index}",
                program="bs_information_technology",
                year_level="1st Year",
                voter_status=User.VoterStatus.APPROVED,
            )
        for index in range(4):
            User.objects.create_user(
                username=f"ba-student-{index}",
                password="SecureStudentPass123!",
                email=f"ba{index}@nemsu.edu.ph",
                role=User.Role.STUDENT,
                student_id=f"BA-{index}",
                program="bs_business_administration",
                year_level="2nd Year",
                voter_status=User.VoterStatus.APPROVED,
            )
        Ballot.objects.create(election=self.election, voter=self.student)
        self.client.force_login(self.admin)
        response = self.client.get(reverse("turnout_report"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Information Technology (BSIT)")
        self.assertNotContains(response, "Business Administration (BSBA)")
        self.assertContains(response, "Groups with fewer than five eligible voters are suppressed")
        self.assertNotContains(response, self.student.username)

    def test_audit_filters_and_csv_export_escape_spreadsheet_formulas(self):
        AuditLog.objects.create(actor=self.admin, event='=HYPERLINK("example")')
        AuditLog.objects.create(actor=self.officer, event="Routine status update.")
        self.client.force_login(self.admin)
        today = timezone.localdate().isoformat()
        response = self.client.get(
            reverse("audit_logs"),
            {
                "event": "HYPERLINK",
                "actor": "admin",
                "start_date": today,
                "end_date": today,
            },
        )
        self.assertContains(response, "HYPERLINK")
        self.assertNotContains(response, "Routine status update")

        response = self.client.get(
            reverse("audit_logs"),
            {"event": "HYPERLINK", "format": "csv"},
        )
        self.assertEqual(response["Content-Type"], "text/csv; charset=utf-8")
        self.assertIn("'=HYPERLINK", response.content.decode())

    def test_results_are_hidden_until_election_closes(self):
        self.client.force_login(self.student)
        response = self.client.get(reverse("results"))
        self.assertTemplateUsed(response, "voting/results_locked.html")

        self.election.status = Election.Status.CLOSED
        self.election.save()
        response = self.client.get(reverse("results"))
        self.assertTemplateUsed(response, "voting/results_locked.html")

        self.election.status = Election.Status.PUBLISHED
        self.election.save()
        response = self.client.get(reverse("results"))
        self.assertTemplateUsed(response, "voting/results.html")
