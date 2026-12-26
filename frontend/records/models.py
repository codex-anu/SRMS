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
    RTU_CBCS_2018 = "rtu_btech_cbcs_2018"
    RTU_CBCS_2020 = "rtu_btech_cbcs_2020"
    SCHEME_CHOICES = ((RTU_CBCS_2018, "RTU B.Tech CBCS 2018-19 scheme"),
                      (RTU_CBCS_2020, "RTU B.Tech CBCS 2020-21 scheme"))
    REPEAT_LATEST = "latest_attempt"
    REPEAT_ALL_PASSED = "all_passed_attempts"
    REPEAT_CHOICES = ((REPEAT_LATEST, "Use latest appearance per course (application policy)"),
                      (REPEAT_ALL_PASSED, "Count all passing appearances (application policy)"))
    name = models.CharField(max_length=80)
    academic_year = models.CharField(max_length=20)
    starts_on = models.DateField(null=True, blank=True)
    ends_on = models.DateField(null=True, blank=True)
    is_active = models.BooleanField(default=False)
    semester_number = models.PositiveSmallIntegerField(null=True, blank=True)
    scheme = models.CharField(max_length=40, choices=SCHEME_CHOICES, default=RTU_CBCS_2020)
    repeat_attempt_policy = models.CharField(max_length=24, choices=REPEAT_CHOICES, default=REPEAT_LATEST)

    class Meta:
        ordering = ("-academic_year", "name")
        constraints = [models.UniqueConstraint(fields=("name", "academic_year"), name="unique_academic_term")]

    def __str__(self):
        return f"{self.name} ({self.academic_year})"


class Subject(models.Model):
    code = models.CharField(max_length=20)
    name = models.CharField(max_length=120)
    term = models.ForeignKey(AcademicTerm, on_delete=models.PROTECT, related_name="subjects")
    maximum_marks = models.PositiveSmallIntegerField(default=100, validators=[MaxValueValidator(1000), MinValueValidator(1)])
    credits = models.DecimalField(max_digits=4, decimal_places=1, default=0, validators=[MinValueValidator(0)])

    class Meta:
        ordering = ("code",)
        constraints = [models.UniqueConstraint(fields=("term", "code"), name="unique_subject_code_per_term")]

    def __str__(self):
        return f"{self.code} — {self.name}"


class TermResult(models.Model):
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="term_results")
    term = models.ForeignKey(AcademicTerm, on_delete=models.PROTECT, related_name="results")
    subject_marks = models.JSONField(default=dict)
    legacy_subject_marks = models.JSONField(default=dict, blank=True)
    calculated_at = models.DateTimeField(auto_now=True)
    calculation_snapshot = models.JSONField(default=dict, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=("student", "term"), name="unique_student_term_result")]


class TermResultEntry(models.Model):
    class Status(models.TextChoices):
        GRADED = "graded", "Graded"
        ABSENT = "absent", "Absent"
        INCOMPLETE = "incomplete", "Incomplete"

    result = models.ForeignKey(TermResult, on_delete=models.CASCADE, related_name="entries")
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT, related_name="result_entries")
    raw_marks = models.DecimalField(max_digits=7, decimal_places=2, null=True, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.GRADED)
    grade = models.CharField(max_length=4, blank=True)
    grade_point = models.DecimalField(max_digits=4, decimal_places=1, null=True, blank=True)
    attempt_number = models.PositiveSmallIntegerField(default=1)
    snapshot = models.JSONField(default=dict, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=("result", "subject"), name="unique_result_subject_entry")]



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
