from django.contrib import admin

from .models import AcademicTerm, AuditEvent, Student, StudentProfile, Subject, TermResult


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


admin.site.register(AcademicTerm)
admin.site.register(Subject)
admin.site.register(TermResult)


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
