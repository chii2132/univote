from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import AuditLog, Ballot, Candidate, Election, User, VoteChoice


@admin.register(User)
class VotingUserAdmin(UserAdmin):
    fieldsets = UserAdmin.fieldsets + (
        ("Voting profile", {"fields": ("role", "student_id", "program", "program_other", "year_level", "enrollment_proof", "voter_status")}),
    )
    list_display = ("username", "email", "role", "voter_status", "is_staff")
    list_filter = ("role", "voter_status", "is_staff")


@admin.register(Election)
class ElectionAdmin(admin.ModelAdmin):
    list_display = ("title", "status", "starts_at", "ends_at")
    list_filter = ("status",)


admin.site.register(Candidate)
admin.site.register(Ballot)
admin.site.register(VoteChoice)
admin.site.register(AuditLog)
