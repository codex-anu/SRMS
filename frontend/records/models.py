from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class Student(models.Model):
    """Persistent result record; marks retain the existing five-subject rules."""

    student_id = models.CharField(max_length=32, unique=True, db_index=True)
    name = models.CharField(max_length=160, db_index=True)
    marks = models.JSONField(default=list)
    total = models.DecimalField(max_digits=6, decimal_places=2)
    percentage = models.DecimalField(max_digits=5, decimal_places=2, db_index=True)
    grade = models.CharField(max_length=3, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("student_id",)

    def __str__(self):
        return f"{self.student_id} — {self.name}"

    def as_legacy_dict(self):
        return {
            "id": self.student_id,
            "name": self.name,
            "marks": self.marks,
            "total": float(self.total),
            "percentage": float(self.percentage),
            "grade": self.grade,
        }


class StudentIdSequence(models.Model):
    """Database row lock serializes ID allocation across concurrent requests."""
    next_value = models.PositiveIntegerField(default=1)


class StudentProfile(models.Model):
    class Role(models.TextChoices):
        FACULTY = "faculty", "Faculty"
        STUDENT = "student", "Student"

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="srms_profile")
    role = models.CharField(max_length=12, choices=Role.choices)
    student = models.OneToOneField(Student, on_delete=models.SET_NULL, null=True, blank=True, related_name="profile")
    authorized_students = models.ManyToManyField(Student, blank=True, related_name="authorized_faculty")

    def __str__(self):
        return f"{self.user} ({self.role})"


class AcademicTerm(models.Model):
    name = models.CharField(max_length=80)
    academic_year = models.CharField(max_length=20)
    starts_on = models.DateField(null=True, blank=True)
    ends_on = models.DateField(null=True, blank=True)
    is_active = models.BooleanField(default=False)

    class Meta:
        ordering = ("-academic_year", "name")
        constraints = [models.UniqueConstraint(fields=("name", "academic_year"), name="unique_academic_term")]

    def __str__(self):
        return f"{self.name} ({self.academic_year})"


class Subject(models.Model):
    code = models.CharField(max_length=20, unique=True)
    name = models.CharField(max_length=120)
    term = models.ForeignKey(AcademicTerm, on_delete=models.PROTECT, related_name="subjects")
    maximum_marks = models.PositiveSmallIntegerField(default=100, validators=[MaxValueValidator(1000), MinValueValidator(1)])

    class Meta:
        ordering = ("code",)

    def __str__(self):
        return f"{self.code} — {self.name}"


class TermResult(models.Model):
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="term_results")
    term = models.ForeignKey(AcademicTerm, on_delete=models.PROTECT, related_name="results")
    subject_marks = models.JSONField(default=dict)
    calculated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=("student", "term"), name="unique_student_term_result")]


class AuditEvent(models.Model):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="srms_audit_events")
    action = models.CharField(max_length=32)
    object_type = models.CharField(max_length=64)
    object_id = models.CharField(max_length=64, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ("-created_at",)

    def __str__(self):
        return f"{self.created_at:%Y-%m-%d %H:%M} {self.action} {self.object_type} {self.object_id}"
