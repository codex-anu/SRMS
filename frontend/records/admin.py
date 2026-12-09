from django.contrib import admin

from .models import AcademicTerm, AuditEvent, Student, StudentProfile, Subject, TermResult, TermResultEntry


@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = ("student_id", "name", "percentage", "grade", "updated_at")
    search_fields = ("student_id", "name")
    list_filter = ("grade",)
    readonly_fields = ("created_at", "updated_at")


@admin.register(StudentProfile)
class StudentProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "role", "student")
    list_filter = ("role",)
    search_fields = ("user__username", "user__email", "student__student_id")
    filter_horizontal = ("authorized_students",)


@admin.register(AcademicTerm)
class AcademicTermAdmin(admin.ModelAdmin):
    list_display = ("name", "academic_year", "semester_number", "scheme", "repeat_attempt_policy", "is_active")
    list_filter = ("scheme", "repeat_attempt_policy", "is_active")
    search_fields = ("name", "academic_year")


@admin.register(Subject)
class SubjectAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "term", "maximum_marks", "credits")
    list_filter = ("term",)
    search_fields = ("code", "name")


class TermResultEntryInline(admin.TabularInline):
    model = TermResultEntry
    extra = 0
    readonly_fields = ("subject", "raw_marks", "status", "grade", "grade_point", "attempt_number", "snapshot")
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(TermResult)
class TermResultAdmin(admin.ModelAdmin):
    list_display = ("student", "term", "calculated_at")
    list_filter = ("term",)
    search_fields = ("student__student_id", "student__name")
    readonly_fields = ("subject_marks", "legacy_subject_marks", "calculation_snapshot", "calculated_at")
    inlines = (TermResultEntryInline,)


@admin.register(AuditEvent)
class AuditEventAdmin(admin.ModelAdmin):
    list_display = ("created_at", "actor", "action", "object_type", "object_id")
    list_filter = ("action", "object_type", "created_at")
    search_fields = ("actor__username", "object_id")
    readonly_fields = ("actor", "action", "object_type", "object_id", "created_at")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
