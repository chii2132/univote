from django.contrib.auth import views as auth_views
from django.urls import path

from . import views
from .forms import LoginForm


urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("login/", auth_views.LoginView.as_view(template_name="voting/login.html", authentication_form=LoginForm), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("register/", views.register, name="register"),
    path("candidates/", views.candidates, name="candidates"),
    path("candidates/<int:candidate_id>/edit/", views.edit_candidate, name="edit_candidate"),
    path("candidates/<int:candidate_id>/delete/", views.delete_candidate, name="delete_candidate"),
    path("registrations/", views.registrations, name="registrations"),
    path("registrations/<int:user_id>/<str:status>/", views.update_voter_status, name="update_voter_status"),
    path("election/", views.election_settings, name="election_settings"),
    path("election/transition/<str:action>/", views.election_transition, name="election_transition"),
    path("elections/archive/", views.election_archive, name="election_archive"),
    path("ballot/", views.ballot, name="ballot"),
    path("results/", views.results, name="results"),
    path("results/<int:election_id>/", views.results, name="election_results"),
    path("reports/turnout/", views.turnout_report, name="turnout_report"),
    path("audit/", views.audit_logs, name="audit_logs"),
    path("access/", views.admin_accounts, name="admin_accounts"),
    path("profile/", views.profile, name="profile"),
]
