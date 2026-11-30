import csv
from collections import defaultdict
from datetime import timedelta

from django.contrib import messages
from django.contrib.auth import login, update_session_auth_hash
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.http import HttpResponse, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import (
    AuditFilterForm,
    CandidateForm,
    ElectionForm,
    ProfileForm,
    RoleAssignmentForm,
    StudentSignupForm,
    VoterFilterForm,
)
from .models import AuditLog, Ballot, Candidate, Election, User, VoteChoice


def current_election():
    return Election.objects.first()


def record_audit(event, actor=None, level="info"):
    AuditLog.objects.create(actor=actor, event=event, level=level)


def staff_required(view_func):
    def wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect("login")
        if not request.user.can_manage_election:
            raise PermissionDenied
        return view_func(request, *args, **kwargs)

    return wrapped


def admin_required(view_func):
    def wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect("login")
        if not request.user.can_administer_election:
            raise PermissionDenied
        return view_func(request, *args, **kwargs)

    return wrapped


def election_readiness(election):
    candidate_count = election.candidates.count()
    position_count = election.candidates.values("position").distinct().count()
    approved_count = User.objects.filter(
        role=User.Role.STUDENT,
        voter_status=User.VoterStatus.APPROVED,
    ).count()
    return [
        {
            "label": "Candidates and ballot positions configured",
            "complete": candidate_count > 0 and position_count > 0,
            "detail": f"{candidate_count} candidates across {position_count} positions",
        },
        {
            "label": "Eligible voters approved",
            "complete": approved_count > 0,
            "detail": f"{approved_count} approved student accounts",
        },
        {
            "label": "Voting schedule is valid",
            "complete": (
                election.ends_at > election.starts_at
                and election.ends_at > timezone.now()
            ),
            "detail": (
                f"{timezone.localtime(election.starts_at):%b %d, %Y %I:%M %p} – "
                f"{timezone.localtime(election.ends_at):%b %d, %Y %I:%M %p}"
            ),
        },
    ]


def audit_filter_queryset(request):
    form = AuditFilterForm(request.GET or None)
    logs = AuditLog.objects.select_related("actor")
    if form.is_valid():
        cleaned = form.cleaned_data
        if cleaned["start_date"]:
            logs = logs.filter(created_at__date__gte=cleaned["start_date"])
        if cleaned["end_date"]:
            logs = logs.filter(created_at__date__lte=cleaned["end_date"])
        if cleaned["event"]:
            logs = logs.filter(event__icontains=cleaned["event"])
        if cleaned["actor"]:
            logs = logs.filter(
                Q(actor__username__icontains=cleaned["actor"])
                | Q(actor__email__icontains=cleaned["actor"])
                | Q(actor__first_name__icontains=cleaned["actor"])
                | Q(actor__last_name__icontains=cleaned["actor"])
            )
        if cleaned["level"]:
            logs = logs.filter(level=cleaned["level"])
    return form, logs


def register(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    form = StudentSignupForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        record_audit("Student completed registration; awaiting voter approval.", user)
        login(request, user, backend="voting.backends.EmailOrStudentIdBackend")
        messages.success(request, "Registration complete. Your account is pending officer approval.")
        return redirect("dashboard")
    return render(request, "voting/register.html", {"form": form})


@login_required
def dashboard(request):
    election = current_election()
    students = User.objects.filter(role=User.Role.STUDENT)
    approved_count = students.filter(voter_status=User.VoterStatus.APPROVED).count()
    ballot_count = election.ballots.count() if election else 0
    turnout = round(ballot_count * 100 / approved_count) if approved_count else 0
    context = {
        "election": election,
        "student_count": students.count(),
        "approved_count": approved_count,
        "candidate_count": election.candidates.count() if election else 0,
        "ballot_count": ballot_count,
        "turnout": turnout,
        "readiness": election_readiness(election) if election and request.user.can_administer_election else [],
        "recent_audits": (
            AuditLog.objects.select_related("actor")[:5]
            if request.user.can_administer_election
            else AuditLog.objects.none()
        ),
    }
    return render(request, "voting/dashboard.html", context)


@login_required
def candidates(request):
    election = current_election()
    parties = (
        election.candidates.values_list("party", flat=True).distinct()
        if election
        else ()
    )
    form = CandidateForm(request.POST or None, parties=parties)
    if request.method == "POST":
        if not request.user.can_manage_election:
            return HttpResponseForbidden("Only election staff can manage candidates.")
        if not election:
            messages.error(request, "Create an election before adding candidates.")
        elif election.candidate_details_locked:
            messages.error(request, "Candidate details are locked after voting is closed or a ballot is recorded.")
        elif form.is_valid():
            candidate = form.save(commit=False)
            candidate.election = election
            candidate.save()
            record_audit(f"Added candidate {candidate.name} for {candidate.position}.", request.user)
            messages.success(request, "Candidate added.")
            return redirect("candidates")
    candidate_list = election.candidates.all() if election else Candidate.objects.none()
    return render(
        request,
        "voting/candidates.html",
        {
            "election": election,
            "candidates": candidate_list,
            "form": form,
            "candidate_details_locked": election.candidate_details_locked if election else True,
        },
    )


@login_required
@staff_required
def edit_candidate(request, candidate_id):
    election = current_election()
    candidate = get_object_or_404(Candidate, pk=candidate_id, election=election)
    if election.candidate_details_locked:
        messages.error(request, "Candidate details are locked after voting is closed or a ballot is recorded.")
        return redirect("candidates")
    parties = election.candidates.values_list("party", flat=True).distinct()
    form = CandidateForm(request.POST or None, instance=candidate, parties=parties)
    if request.method == "POST" and form.is_valid():
        form.save()
        record_audit(f"Updated candidate {candidate.name}.", request.user)
        messages.success(request, "Candidate updated.")
        return redirect("candidates")
    return render(request, "voting/candidate_edit.html", {"form": form, "candidate": candidate})


@login_required
@require_POST
@staff_required
def delete_candidate(request, candidate_id):
    candidate = get_object_or_404(Candidate, pk=candidate_id, election=current_election())
    if candidate.election.candidate_details_locked:
        messages.error(request, "Candidate details are locked after voting is closed or a ballot is recorded.")
    else:
        name = candidate.name
        candidate.delete()
        record_audit(f"Removed candidate {name}.", request.user)
        messages.success(request, "Candidate removed.")
    return redirect("candidates")


@login_required
@staff_required
def registrations(request):
    base_voters = User.objects.filter(role=User.Role.STUDENT)
    if request.method == "POST" and request.POST.get("action") == "bulk_update":
        status = request.POST.get("status", "")
        if status not in {value for value, _label in User.VoterStatus.choices}:
            messages.error(request, "Select a valid voter status.")
            return redirect("registrations")
        raw_ids = request.POST.getlist("voter_ids")
        if not raw_ids:
            messages.error(request, "Select at least one voter account.")
            return redirect("registrations")
        selected_ids = []
        for value in raw_ids:
            try:
                selected_ids.append(int(value))
            except ValueError:
                messages.error(request, "One or more selected voter IDs are invalid.")
                return redirect("registrations")
        voters_to_update = base_voters.filter(pk__in=set(selected_ids)).exclude(
            voter_status=status
        )
        updated_count = 0
        with transaction.atomic():
            for voter in voters_to_update:
                voter.voter_status = status
                voter.save(update_fields=["voter_status"])
                record_audit(
                    f"Changed voter status for {voter.username} to {voter.get_voter_status_display()}.",
                    request.user,
                )
                updated_count += 1
        if updated_count:
            messages.success(request, f"Updated {updated_count} voter account(s).")
        else:
            messages.info(request, "No selected student accounts were found or needed a status change.")
        return redirect("registrations")

    filter_form = VoterFilterForm(request.GET or None)
    voters = base_voters.order_by("voter_status", "last_name", "first_name")
    if filter_form.is_valid():
        cleaned = filter_form.cleaned_data
        if cleaned["q"]:
            voters = voters.filter(
                Q(first_name__icontains=cleaned["q"])
                | Q(last_name__icontains=cleaned["q"])
                | Q(username__icontains=cleaned["q"])
                | Q(student_id__icontains=cleaned["q"])
                | Q(email__icontains=cleaned["q"])
            )
        if cleaned["status"]:
            voters = voters.filter(voter_status=cleaned["status"])
        if cleaned["program"]:
            voters = voters.filter(program=cleaned["program"])
        if cleaned["year_level"]:
            voters = voters.filter(year_level=cleaned["year_level"])
    return render(
        request,
        "voting/registrations.html",
        {"voters": voters, "filter_form": filter_form},
    )


@login_required
@require_POST
@staff_required
def update_voter_status(request, user_id, status):
    allowed = {choice for choice, _label in User.VoterStatus.choices}
    voter = get_object_or_404(User, pk=user_id, role=User.Role.STUDENT)
    if status not in allowed:
        raise PermissionDenied
    voter.voter_status = status
    voter.save(update_fields=["voter_status"])
    record_audit(f"Changed voter status for {voter.username} to {voter.get_voter_status_display()}.", request.user)
    messages.success(request, f"Voter status updated to {voter.get_voter_status_display()}.")
    return redirect("registrations")


@login_required
@admin_required
def election_settings(request):
    active_election = current_election()
    creating_new = request.GET.get("new") == "1"
    if creating_new and active_election and active_election.status not in {
        Election.Status.CLOSED,
        Election.Status.PUBLISHED,
    }:
        messages.error(request, "Close the current election before creating another.")
        return redirect("election_settings")
    election = None if creating_new else active_election
    can_edit = election is None or election.status == Election.Status.DRAFT
    form = ElectionForm(
        request.POST or None,
        instance=election,
        initial={
            "starts_at": timezone.localtime(),
            "ends_at": timezone.localtime() + timedelta(days=30),
        },
    )
    if request.method == "POST":
        if not can_edit:
            messages.error(request, "Election details are read-only after activation.")
            return redirect("election_settings")
        if form.is_valid():
            is_new = election is None
            updated = form.save(commit=False)
            if is_new:
                updated.status = Election.Status.DRAFT
            updated.save()
            action = "Created" if is_new else "Updated"
            record_audit(f"{action} election settings: {updated.title}.", request.user)
            messages.success(request, "Election settings saved as a draft.")
            return redirect("election_settings")
    readiness = election_readiness(election) if election else []
    return render(
        request,
        "voting/election_settings.html",
        {
            "form": form if can_edit else None,
            "election": election,
            "active_election": active_election,
            "creating_new": creating_new,
            "can_edit": can_edit,
            "readiness": readiness,
            "readiness_complete": bool(readiness) and all(
                item["complete"] for item in readiness
            ),
        },
    )


@login_required
@require_POST
@admin_required
def election_transition(request, action):
    election = current_election()
    if not election:
        messages.error(request, "Create an election before changing its status.")
        return redirect("election_settings")
    if action == "schedule":
        if election.status != Election.Status.DRAFT:
            messages.error(request, "Only draft elections can be scheduled.")
        else:
            checks = election_readiness(election)
            if not all(item["complete"] for item in checks):
                messages.error(request, "Complete the readiness checklist before scheduling.")
            else:
                election.status = Election.Status.OPEN
                election.save(update_fields=["status", "updated_at"])
                record_audit(f"Scheduled election {election.title}.", request.user)
                messages.success(
                    request,
                    "Election scheduled. Ballots are only available during the configured voting window.",
                )
    elif action == "close":
        if election.status != Election.Status.OPEN:
            messages.error(request, "Only a scheduled or open election can be closed.")
        else:
            election.status = Election.Status.CLOSED
            election.save(update_fields=["status", "updated_at"])
            record_audit(f"Closed election {election.title}.", request.user)
            messages.success(request, "Voting has been closed.")
    elif action == "publish":
        if election.status != Election.Status.CLOSED:
            messages.error(request, "Close the election before publishing its results.")
        else:
            election.status = Election.Status.PUBLISHED
            election.save(update_fields=["status", "updated_at"])
            record_audit(f"Published results for election {election.title}.", request.user)
            messages.success(request, "Election results are now published.")
    else:
        raise PermissionDenied
    return redirect("election_settings")


@login_required
def election_archive(request):
    elections = Election.objects.filter(
        status__in=[Election.Status.CLOSED, Election.Status.PUBLISHED]
    ).annotate(candidate_count=Count("candidates"))
    if not request.user.can_manage_election:
        elections = elections.filter(status=Election.Status.PUBLISHED)
    return render(request, "voting/election_archive.html", {"elections": elections})


@login_required
def ballot(request):
    election = current_election()
    if not election:
        messages.info(request, "No election has been configured yet.")
        return redirect("dashboard")
    if request.user.role != User.Role.STUDENT:
        raise PermissionDenied
    if request.user.voter_status != User.VoterStatus.APPROVED:
        messages.error(request, "Your voter registration must be approved before you can vote.")
        return redirect("dashboard")

    existing = Ballot.objects.filter(election=election, voter=request.user).first()
    positions = list(
        election.candidates.order_by("position").values_list("position", flat=True).distinct()
    )
    if request.method == "POST":
        if not election.voting_is_open:
            messages.error(request, "Voting is not currently open.")
            return redirect("ballot")
        if existing:
            messages.error(request, "A ballot has already been submitted for this election.")
            return redirect("ballot")
        selections = []
        for index, position in enumerate(positions):
            selected = request.POST.get(f"choice_{index}")
            if selected == "abstain":
                selections.append((position, None, True))
                continue
            try:
                candidate = Candidate.objects.get(
                    pk=int(selected), election=election, position=position
                )
            except (TypeError, ValueError, Candidate.DoesNotExist):
                messages.error(request, f"Choose a candidate or abstain for {position}.")
                return redirect("ballot")
            selections.append((position, candidate, False))

        if not positions:
            messages.error(request, "This election has no ballot positions configured.")
            return redirect("ballot")
        try:
            with transaction.atomic():
                ballot_record = Ballot.objects.create(election=election, voter=request.user)
                VoteChoice.objects.bulk_create(
                    [
                        VoteChoice(
                            ballot=ballot_record,
                            position=position,
                            candidate=candidate,
                            abstained=abstained,
                        )
                        for position, candidate, abstained in selections
                    ]
                )
        except IntegrityError:
            messages.error(request, "A ballot has already been submitted for this election.")
            return redirect("ballot")
        record_audit(f"Ballot submitted for election {election.title}.", request.user)
        messages.success(request, "Your ballot has been recorded. Keep the receipt shown below.")
        return redirect("ballot")

    grouped_candidates = [
        (position, election.candidates.filter(position=position))
        for position in positions
    ]
    return render(
        request,
        "voting/ballot.html",
        {
            "election": election,
            "positions": grouped_candidates,
            "existing": existing,
        },
    )


@login_required
def results(request, election_id=None):
    election = (
        get_object_or_404(Election, pk=election_id)
        if election_id is not None
        else current_election()
    )
    if not election:
        messages.info(request, "No election has been configured yet.")
        return redirect("dashboard")
    if election.status not in {
        Election.Status.CLOSED,
        Election.Status.PUBLISHED,
    } or (
        election.status == Election.Status.CLOSED
        and not request.user.can_manage_election
    ):
        return render(request, "voting/results_locked.html", {"election": election})
    position_results = []
    positions = election.candidates.order_by("position").values_list("position", flat=True).distinct()
    for position in positions:
        candidates_for_position = election.candidates.filter(position=position).annotate(
            vote_count=Count(
                "vote_choices",
                filter=Q(vote_choices__ballot__election=election),
            )
        )
        total = VoteChoice.objects.filter(ballot__election=election, position=position).count()
        position_results.append(
            {
                "position": position,
                "total": total,
                "candidates": [
                    {
                        "candidate": candidate,
                        "votes": candidate.vote_count,
                        "percent": round(candidate.vote_count * 100 / total) if total else 0,
                    }
                    for candidate in candidates_for_position
                ],
                "abstentions": VoteChoice.objects.filter(
                    ballot__election=election, position=position, abstained=True
                ).count(),
            }
        )
    return render(request, "voting/results.html", {"election": election, "position_results": position_results})


@login_required
@admin_required
def audit_logs(request):
    form, logs = audit_filter_queryset(request)
    if request.GET.get("format") == "csv":
        if not form.is_valid():
            return render(request, "voting/audit.html", {"form": form, "logs": logs})
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = 'attachment; filename="e-boto-audit-log.csv"'
        writer = csv.writer(response)
        writer.writerow(["Timestamp", "Event", "Actor", "Level"])
        for item in logs.iterator():
            values = [
                timezone.localtime(item.created_at).isoformat(),
                item.event,
                item.actor.username if item.actor else "System",
                item.level,
            ]
            writer.writerow(
                [
                    f"'{value}" if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\t", "\r")) else value
                    for value in values
                ]
            )
        return response
    return render(request, "voting/audit.html", {"form": form, "logs": logs[:500]})


@login_required
@admin_required
def turnout_report(request):
    elections = Election.objects.all()
    election = current_election()
    requested_id = request.GET.get("election")
    if requested_id:
        try:
            election = elections.get(pk=int(requested_id))
        except (ValueError, Election.DoesNotExist):
            messages.error(request, "Select a valid election.")
            return redirect("turnout_report")

    program_labels = dict(User._meta.get_field("program").choices)
    approved_voters = User.objects.filter(
        role=User.Role.STUDENT,
        voter_status=User.VoterStatus.APPROVED,
    )
    total_eligible = approved_voters.count()
    report_ballots = (
        election.ballots.filter(
            voter__role=User.Role.STUDENT,
            voter__voter_status=User.VoterStatus.APPROVED,
        )
        if election
        else Ballot.objects.none()
    )
    total_ballots = report_ballots.count()
    program_groups = defaultdict(lambda: {"eligible": 0, "ballots": 0})
    year_groups = defaultdict(lambda: {"eligible": 0, "ballots": 0})

    for voter in approved_voters.only("program", "program_other", "year_level"):
        program_key = (
            voter.program,
            voter.program_other.strip() if voter.program == "other" else "",
        )
        program_groups[program_key]["eligible"] += 1
        year_groups[voter.year_level or "Unspecified"]["eligible"] += 1

    if election:
        ballot_voters = report_ballots.select_related("voter").only(
            "voter__program", "voter__program_other", "voter__year_level"
        )
        for ballot in ballot_voters:
            voter = ballot.voter
            program_key = (
                voter.program,
                voter.program_other.strip() if voter.program == "other" else "",
            )
            program_groups[program_key]["ballots"] += 1
            year_groups[voter.year_level or "Unspecified"]["ballots"] += 1

    def report_rows(groups, label_for):
        rows = []
        suppressed = False
        for key, counts in sorted(groups.items(), key=lambda item: label_for(item[0]).casefold()):
            eligible = counts["eligible"]
            if eligible < 5:
                suppressed = True
                continue
            rows.append(
                {
                    "label": label_for(key),
                    "eligible": eligible,
                    "ballots": counts["ballots"],
                    "turnout": round(counts["ballots"] * 100 / eligible) if eligible else 0,
                }
            )
        return rows, suppressed

    programs, programs_suppressed = report_rows(
        program_groups,
        lambda key: (
            f"{program_labels.get(key[0], 'Unspecified')}: {key[1]}"
            if key[0] == "other" and key[1]
            else program_labels.get(key[0], "Unspecified")
        ),
    )
    years, years_suppressed = report_rows(year_groups, str)
    privacy_suppressed = total_eligible < 5
    context = {
        "elections": elections,
        "election": election,
        "total_eligible": total_eligible if not privacy_suppressed else None,
        "total_ballots": total_ballots if not privacy_suppressed else None,
        "overall_turnout": (
            round(total_ballots * 100 / total_eligible)
            if total_eligible and not privacy_suppressed
            else None
        ),
        "programs": [] if privacy_suppressed else programs,
        "years": [] if privacy_suppressed else years,
        "privacy_suppressed": privacy_suppressed
        or programs_suppressed
        or years_suppressed,
    }
    return render(request, "voting/turnout_report.html", context)


@login_required
@admin_required
def admin_accounts(request):
    if request.method == "POST":
        form = RoleAssignmentForm(request.POST)
        if not form.is_valid():
            messages.error(request, "Select a valid account and role.")
            return redirect("admin_accounts")
        target = get_object_or_404(User, pk=form.cleaned_data["user_id"])
        new_role = form.cleaned_data["role"]
        if target.pk == request.user.pk or target.is_superuser:
            messages.error(request, "You cannot change your own role or a superuser account.")
        elif new_role == User.Role.STUDENT and (
            not target.student_id
            or not target.program
            or not target.year_level
            or (target.program == "other" and not target.program_other.strip())
        ):
            messages.error(
                request,
                "Complete the student ID and academic profile before assigning the Student role.",
            )
        elif target.role == User.Role.ADMIN and new_role != User.Role.ADMIN:
            remaining_admins = User.objects.filter(
                Q(role=User.Role.ADMIN) | Q(is_superuser=True)
            ).exclude(pk=target.pk).count()
            if remaining_admins == 0:
                messages.error(request, "At least one administrator account must remain.")
            else:
                target.role = new_role
                target.save(update_fields=["role"])
                record_audit(
                    f"Changed account role for {target.username} to {target.get_role_display()}.",
                    request.user,
                )
                messages.success(request, "Account role updated.")
        else:
            target.role = new_role
            target.save(update_fields=["role"])
            record_audit(
                f"Changed account role for {target.username} to {target.get_role_display()}.",
                request.user,
            )
            messages.success(request, "Account role updated.")
        return redirect("admin_accounts")
    form = RoleAssignmentForm()

    users = User.objects.exclude(is_superuser=True).order_by(
        "role", "last_name", "first_name", "username"
    )
    query = request.GET.get("q", "").strip()
    if query:
        users = users.filter(
            Q(username__icontains=query)
            | Q(student_id__icontains=query)
            | Q(email__icontains=query)
            | Q(first_name__icontains=query)
            | Q(last_name__icontains=query)
        )
    return render(
        request,
        "voting/admin_accounts.html",
        {"users": users[:200], "query": query, "form": form},
    )


@login_required
def profile(request):
    form = ProfileForm(request.POST or None, instance=request.user)
    password_form = (
        PasswordChangeForm(request.user, request.POST or None)
        if request.user.can_manage_election
        else None
    )
    if request.method == "POST":
        if request.user.can_manage_election and "change_password" in request.POST:
            if password_form.is_valid():
                password_form.save()
                update_session_auth_hash(request, request.user)
                record_audit("Updated administration account password.", request.user)
                messages.success(request, "Your password has been changed.")
                return redirect("profile")
        elif form.is_valid():
            email = form.cleaned_data["email"].strip().lower()
            if User.objects.filter(email__iexact=email).exclude(pk=request.user.pk).exists():
                form.add_error("email", "Another account already uses this email.")
            else:
                form.save()
                record_audit("Updated account profile.", request.user)
                messages.success(request, "Profile updated.")
                return redirect("profile")
    return render(
        request,
        "voting/profile.html",
        {"form": form, "password_form": password_form},
    )
