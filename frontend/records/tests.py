from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import AcademicTerm, Student, StudentProfile, Subject, TermResultEntry
from .models import AuditEvent
from .services.gpa import GRADE_POINTS, calculate_gpa
from decimal import Decimal


class StudentResultSystemTests(TestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_user("admin", password="test-password", is_staff=True)
        self.student = Student.objects.create(student_id="S001", name="Test Student", marks=[80, 85, 90, 80, 85], total=420, percentage=84, grade="A")
        self.client.force_login(self.admin)

    def test_login_required_for_student_records(self):
        self.client.logout()
        response = self.client.get(reverse("records:list_students"))
        self.assertRedirects(response, f"{reverse('records:login')}?next={reverse('records:list_students')}")

    def test_login_rejects_external_redirect_target(self):
        self.client.logout()
        response = self.client.post(f"{reverse('records:login')}?next=https://example.invalid/", {"username": "admin", "password": "test-password"})
        self.assertRedirects(response, reverse("records:dashboard"))

    def test_login_rejects_account_without_srms_role(self):
        self.client.logout()
        get_user_model().objects.create_user("unassigned", password="test-password")
        response = self.client.post(reverse("records:login"), {"username": "unassigned", "password": "test-password"})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.wsgi_request.user.is_authenticated)

    def test_new_authenticated_routes_require_login(self):
        self.client.logout()
        for route in ("records:gpa_calculator", "records:semester_results"):
            response = self.client.get(reverse(route))
            self.assertEqual(response.status_code, 302)
            self.assertTrue(response["Location"].startswith(reverse("records:login")))

    def test_dashboard_and_database_backed_list(self):
        self.assertEqual(self.client.get(reverse("records:dashboard")).status_code, 200)
        response = self.client.get(reverse("records:list_students"))
        self.assertContains(response, "Test Student")
        self.assertContains(response, "S001")

    def test_dashboard_metric_is_readable_without_javascript(self):
        Student.objects.create(student_id="S002", name="Second Student", marks=[52] * 5, total=260, percentage=52, grade="D")
        self.assertContains(self.client.get(reverse("records:dashboard")), "68.00%")

    def test_add_student_uses_database_and_original_grading(self):
        response = self.client.post(reverse("records:add_student"), {"name": "New Student", **{f"subject_{i}": value for i, value in enumerate([95, 90, 95, 100, 90], 1)}})
        self.assertRedirects(response, reverse("records:list_students"))
        new_student = Student.objects.get(name="New Student")
        self.assertEqual(new_student.total, 470)
        self.assertEqual(new_student.grade, "A+")
        self.assertTrue(AuditEvent.objects.filter(actor=self.admin, action="created", object_id=new_student.student_id).exists())

    def test_invalid_marks_are_rejected(self):
        response = self.client.post(reverse("records:add_student"), {"name": "Invalid", **{f"subject_{i}": 105 if i == 1 else 70 for i in range(1, 6)}})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Student.objects.filter(name="Invalid").exists())

    def test_student_scope_only_shows_linked_record(self):
        other = Student.objects.create(student_id="S002", name="Other Student", marks=[60] * 5, total=300, percentage=60, grade="C")
        user = get_user_model().objects.create_user("learner", password="test-password")
        StudentProfile.objects.create(user=user, role=StudentProfile.Role.STUDENT, student=self.student)
        self.client.force_login(user)
        self.assertContains(self.client.get(reverse("records:list_students")), "Test Student")
        self.assertNotContains(self.client.get(reverse("records:list_students")), "Other Student")
        details = self.client.get(reverse("records:student_details", args=[self.student.student_id]))
        self.assertEqual(details.status_code, 200)
        self.assertContains(details, "Subject Breakdown")
        self.assertNotContains(details, "Edit")
        self.assertEqual(self.client.get(reverse("records:student_details", args=[other.student_id])).status_code, 404)

    def test_faculty_can_manage_but_cannot_access_admin(self):
        user = get_user_model().objects.create_user("faculty", password="test-password")
        profile = StudentProfile.objects.create(user=user, role=StudentProfile.Role.FACULTY)
        profile.authorized_students.add(self.student)
        self.client.force_login(user)
        self.assertEqual(self.client.get(reverse("records:add_student")).status_code, 200)
        self.assertContains(self.client.get(reverse("records:list_students")), "Test Student")
        self.assertEqual(self.client.get("/admin/").status_code, 302)

    def test_faculty_scope_applies_to_mutations_and_new_records(self):
        unassigned = Student.objects.create(student_id="S009", name="Unassigned", marks=[60] * 5, total=300, percentage=60, grade="C")
        user = get_user_model().objects.create_user("limited-faculty", password="test-password")
        profile = StudentProfile.objects.create(user=user, role=StudentProfile.Role.FACULTY)
        profile.authorized_students.add(self.student)
        self.client.force_login(user)
        self.assertEqual(self.client.get(reverse("records:update_student", args=[unassigned.student_id])).status_code, 404)
        self.assertEqual(self.client.post(reverse("records:delete_student", args=[unassigned.student_id])).status_code, 404)
        self.client.post(reverse("records:add_student"), {"name": "Faculty Student", **{f"subject_{i}": 75 for i in range(1, 6)}})
        created = Student.objects.get(name="Faculty Student")
        self.assertTrue(profile.authorized_students.filter(pk=created.pk).exists())

    def test_update_persists_calculated_values(self):
        response = self.client.post(reverse("records:update_student", args=[self.student.student_id]), {"name": "Updated", **{f"subject_{i}": 90 for i in range(1, 6)}})
        self.assertRedirects(response, reverse("records:student_details", args=[self.student.student_id]))
        self.student.refresh_from_db()
        self.assertEqual((self.student.name, self.student.total, self.student.percentage, self.student.grade), ("Updated", 450, 90, "A+"))

    def test_delete_requires_post(self):
        url = reverse("records:delete_student", args=[self.student.student_id])
        self.assertEqual(self.client.get(url).status_code, 405)
        self.assertEqual(self.client.post(url).status_code, 302)
        self.assertFalse(Student.objects.filter(pk=self.student.pk).exists())

    def test_search_and_report(self):
        self.assertContains(self.client.get(reverse("records:search_student"), {"query": "test"}), "Test Student")
        response = self.client.get(reverse("records:export_results"))
        self.assertEqual(response["Content-Type"], "text/plain; charset=utf-8")
        self.assertIn("attachment; filename=\"class_report.txt\"", response["Content-Disposition"])

    def test_csv_export_is_additive_and_audited(self):
        response = self.client.get(reverse("records:export_results_csv"))
        self.assertEqual(response["Content-Type"], "text/csv; charset=utf-8")
        self.assertContains(response, "Student ID,Name,Subject 1")
        self.assertTrue(AuditEvent.objects.filter(action="exported", object_type="student_csv").exists())

    def test_ai_assistant_works_without_provider_and_uses_aggregate_data(self):
        response = self.client.post(reverse("records:ai_assistant"), {"question": "What should we review?"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "lowest average")
        self.assertContains(response, "local")

    def test_ai_question_redacts_record_identifiers_and_names(self):
        from .services.ai import sanitize_question
        self.assertEqual(sanitize_question("Why did Anuj in S001 score 84?", ["Anuj", "S001", "84"]), "Why did [redacted] in [redacted] score [redacted]?")

    def test_legacy_import_command_is_idempotent_and_non_destructive(self):
        from django.core.management import call_command
        from io import StringIO
        import tempfile
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", delete=False) as source:
            source.write("S099|Imported|75,75,75,75,75|375|75.0|B\n")
            path = source.name
        try:
            call_command("import_legacy_results", source=path, stdout=StringIO())
            call_command("import_legacy_results", source=path, stdout=StringIO())
            self.assertEqual(Student.objects.filter(student_id="S099").count(), 1)
            self.assertTrue(Student.objects.filter(student_id="S001").exists())
        finally:
            import os
            os.unlink(path)


class RTUGPACalculationTests(TestCase):
    def setUp(self):
        self.student = Student.objects.create(student_id="RTU001", name="Policy Test", marks=[1, 2, 3, 4, 5], total=15, percentage=3, grade="F")
        self.admin = get_user_model().objects.create_user("gpa-admin", password="test-password", is_staff=True)
        self.client.force_login(self.admin)

    def test_official_grade_mapping(self):
        self.assertEqual(GRADE_POINTS["A"], Decimal("8.5"))
        self.assertEqual(GRADE_POINTS["E"], Decimal("4"))
        self.assertEqual(GRADE_POINTS["F"], Decimal("0"))

    def test_sgpa_includes_fail_grade_in_registered_credit_denominator(self):
        result = calculate_gpa([
            {"credits": "3", "grade_point": "8"},
            {"credits": "1", "grade_point": "0"},
        ])
        self.assertEqual(result["value"], Decimal("6.00"))
        self.assertEqual(result["numerator"], Decimal("24"))
        self.assertEqual(result["denominator"], Decimal("4"))

    def test_cgpa_excludes_backlog_grade_below_e(self):
        result = calculate_gpa([
            {"credits": "3", "grade_point": "8"},
            {"credits": "4", "grade_point": "0"},
        ], cumulative=True)
        self.assertEqual(result["value"], Decimal("8.00"))
        self.assertEqual(result["denominator"], Decimal("3"))

    def test_incomplete_course_keeps_sgpa_pending(self):
        result = calculate_gpa([
            {"credits": "3", "grade_point": "8"},
            {"credits": "2", "grade_point": "0", "status": "incomplete"},
        ])
        self.assertIsNone(result["value"])
        self.assertTrue(result["pending"])

    def test_zero_credit_courses_do_not_create_divide_by_zero(self):
        result = calculate_gpa([{"credits": "0", "grade_point": "10"}])
        self.assertIsNone(result["value"])
        self.assertEqual(result["denominator"], Decimal("0"))

    def test_rounding_is_upward_at_two_decimal_places(self):
        result = calculate_gpa([
            {"credits": "1", "grade_point": "8"},
            {"credits": "2", "grade_point": "7"},
        ])
        self.assertEqual(result["value"], Decimal("7.34"))

    def test_calculator_available_to_student_and_not_saved(self):
        learner = get_user_model().objects.create_user("calculator-student", password="test-password")
        StudentProfile.objects.create(user=learner, role=StudentProfile.Role.STUDENT, student=self.student)
        self.client.force_login(learner)
        response = self.client.post(reverse("records:gpa_calculator"), {
            "course_count": "2", "course_0": "Math", "credits_0": "3", "grade_0": "A",
            "course_1": "Lab", "credits_1": "1", "grade_1": "E",
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "SGPA: 7.38")
        self.assertEqual(self.student.term_results.count(), 0)

    def test_variable_subject_semester_results_are_saved_with_audit_snapshot(self):
        term = AcademicTerm.objects.create(name="Semester 1", academic_year="2026-27", semester_number=1)
        subjects = [Subject.objects.create(term=term, code=f"C{i}", name=f"Course {i}", maximum_marks=100, credits=2) for i in range(7)]
        response = self.client.post(reverse("records:term_results"), {
            "term": str(term.pk), "student": str(self.student.pk),
            **{f"grade_{subject.pk}": "B" for subject in subjects},
            **{f"marks_{subject.pk}": "73.5" for subject in subjects},
            **{f"status_{subject.pk}": "graded" for subject in subjects},
        })
        self.assertEqual(response.status_code, 302)
        result = self.student.term_results.get(term=term)
        self.assertEqual(result.entries.count(), 7)
        self.assertEqual(result.entries.first().raw_marks, Decimal("73.50"))
        self.assertEqual(result.entries.first().grade_point, Decimal("7.5"))
        self.assertEqual(result.calculation_snapshot["sgpa"], "7.50")
        self.assertEqual(self.client.get(reverse("records:semester_results")).status_code, 200)

    def test_incomplete_term_result_is_preserved_and_has_pending_snapshot(self):
        term = AcademicTerm.objects.create(name="Semester 2", academic_year="2026-27")
        subject = Subject.objects.create(term=term, code="IC1", name="Pending", maximum_marks=100, credits=3)
        response = self.client.post(reverse("records:term_results"), {
            "term": str(term.pk), "student": str(self.student.pk), f"status_{subject.pk}": "incomplete",
        })
        self.assertEqual(response.status_code, 302)
        entry = TermResultEntry.objects.get(result__term=term)
        self.assertEqual(entry.grade, "IC")
        self.assertIsNone(entry.grade_point)
        self.assertIsNone(entry.result.calculation_snapshot["sgpa"])

    def test_invalid_result_submission_does_not_create_or_overwrite(self):
        term = AcademicTerm.objects.create(name="Semester 5", academic_year="2026-27", semester_number=5)
        subject = Subject.objects.create(term=term, code="SAFE", name="Safe", credits=3)
        existing = self.student.term_results.create(term=term, subject_marks={"old": "77"}, calculation_snapshot={"sgpa": "8.00"})
        TermResultEntry.objects.create(result=existing, subject=subject, raw_marks=77, grade="A", grade_point=8.5, snapshot={"subject_code": "SAFE", "credits": "3"})
        self.client.post(reverse("records:term_results"), {
            "term": str(term.pk), "student": str(self.student.pk), f"status_{subject.pk}": "graded", f"grade_{subject.pk}": "invalid",
        })
        existing.refresh_from_db()
        self.assertEqual(existing.subject_marks, {"old": "77"})
        self.assertEqual(existing.entries.get().grade, "A")

    def test_faculty_cannot_enter_results_for_unassigned_student(self):
        term = AcademicTerm.objects.create(name="Semester 3", academic_year="2026-27")
        subject = Subject.objects.create(term=term, code="T1", name="Test", credits=1)
        faculty = get_user_model().objects.create_user("term-faculty", password="test-password")
        StudentProfile.objects.create(user=faculty, role=StudentProfile.Role.FACULTY)
        self.client.force_login(faculty)
        response = self.client.post(reverse("records:term_results"), {
            "term": str(term.pk), "student": str(self.student.pk), f"status_{subject.pk}": "graded", f"grade_{subject.pk}": "A",
        })
        self.assertEqual(response.status_code, 404)
        self.assertEqual(term.results.count(), 0)

    def test_faculty_term_result_list_is_scoped_to_assignments(self):
        other = Student.objects.create(student_id="RTU999", name="Private Result", marks=[1, 1, 1, 1, 1], total=5, percentage=1, grade="F")
        term = AcademicTerm.objects.create(name="Semester 7", academic_year="2026-27", semester_number=7)
        self.student.term_results.create(term=term)
        other.term_results.create(term=term)
        faculty = get_user_model().objects.create_user("scoped-term-faculty", password="test-password")
        profile = StudentProfile.objects.create(user=faculty, role=StudentProfile.Role.FACULTY)
        profile.authorized_students.add(self.student)
        self.client.force_login(faculty)
        response = self.client.get(reverse("records:term_results"), {"term": term.pk})
        self.assertContains(response, self.student.name)
        self.assertNotContains(response, other.name)

    def test_term_setup_allows_unbounded_subject_rows_and_is_role_protected(self):
        self.assertEqual(self.client.get(reverse("records:academic_setup")).status_code, 200)
        self.client.post(reverse("records:academic_setup"), {
            "action": "term", "name": "Semester 4", "academic_year": "2026-27",
            "semester_number": "4", "scheme": AcademicTerm.RTU_CBCS_2020,
            "repeat_attempt_policy": AcademicTerm.REPEAT_LATEST,
        })
        term = AcademicTerm.objects.get(name="Semester 4")
        for i in range(12):
            self.client.post(reverse("records:academic_setup"), {
                "action": "subject", "term": str(term.pk), "code": f"SUB{i}",
                "subject_name": f"Subject {i}", "maximum_marks": "100", "credits": "3",
            })
        self.assertEqual(term.subjects.count(), 12)
        learner = get_user_model().objects.create_user("setup-learner", password="test-password")
        StudentProfile.objects.create(user=learner, role=StudentProfile.Role.STUDENT, student=self.student)
        self.client.force_login(learner)
        self.assertEqual(self.client.get(reverse("records:academic_setup")).status_code, 403)
        self.assertEqual(self.client.get(reverse("records:term_results")).status_code, 403)

    def test_legacy_five_mark_record_remains_unmodified_by_term_setup(self):
        marks_before = list(self.student.marks)
        term = AcademicTerm.objects.create(name="Legacy-safe", academic_year="2026-27", semester_number=1)
        Subject.objects.create(term=term, code="NEW1", name="New course", credits=3)
        self.student.refresh_from_db()
        self.assertEqual(self.student.marks, marks_before)

    def test_migration_archives_legacy_term_mark_payload_without_reinterpreting_it(self):
        from importlib import import_module
        from django.apps import apps
        from django.db import connection
        term = AcademicTerm.objects.create(name="Legacy mapping", academic_year="2024-25")
        result = self.student.term_results.create(term=term, subject_marks={"opaque-subject-key": "73"})
        migration = import_module("records.migrations.0007_termresult_legacy_subject_marks")
        migration.preserve_legacy_marks(apps, type("Editor", (), {"connection": connection})())
        result.refresh_from_db()
        self.assertEqual(result.legacy_subject_marks, {"opaque-subject-key": "73"})
        self.assertEqual(result.subject_marks, {"opaque-subject-key": "73"})

    def test_latest_attempt_is_an_explicit_deduplication_policy(self):
        from .services.gpa import latest_course_attempts
        older = AcademicTerm.objects.create(name="Semester 1", academic_year="2025-26", semester_number=1)
        newer = AcademicTerm.objects.create(name="Semester 2", academic_year="2025-26", semester_number=2)
        course1 = Subject.objects.create(term=older, code="SAME", name="Attempt 1", credits=3)
        course2 = Subject.objects.create(term=newer, code="SAME", name="Attempt 2", credits=3)
        first = self.student.term_results.create(term=older)
        second = self.student.term_results.create(term=newer)
        TermResultEntry.objects.create(result=first, subject=course1, grade="F", grade_point=0, snapshot={"subject_code": "SAME"})
        last = TermResultEntry.objects.create(result=second, subject=course2, grade="E", grade_point=4, snapshot={"subject_code": "SAME"})
        self.assertEqual(latest_course_attempts(TermResultEntry.objects.select_related("result__term", "subject")), [last])

    def test_variable_subject_csv_export_uses_saved_course_rows(self):
        term = AcademicTerm.objects.create(name="Semester 6", academic_year="2026-27", semester_number=6)
        subject = Subject.objects.create(term=term, code="DYN7", name="Dynamic Seven", credits=1)
        result = self.student.term_results.create(term=term, calculation_snapshot={"sgpa": "9.00", "cgpa": "9.00"})
        TermResultEntry.objects.create(result=result, subject=subject, raw_marks=95, grade="A++", grade_point=10, snapshot={"subject_code": "DYN7", "subject_name": "Dynamic Seven", "credits": "1", "maximum_marks": 100})
        response = self.client.get(reverse("records:export_term_results_csv"))
        self.assertContains(response, "DYN7")
        self.assertContains(response, "Dynamic Seven")

    def test_ai_provider_falls_back_and_remains_consent_gated(self):
        from unittest.mock import patch
        from .services.ai import answer
        summary = {"students": 0, "average": 0, "grades": {}, "subject_averages": []}
        with patch.dict("os.environ", {"SRMS_AI_PROVIDER": "openai-compatible", "SRMS_AI_DATA_SHARING_ALLOWED": "false", "SRMS_AI_BASE_URL": "https://invalid.example", "SRMS_AI_API_KEY": "not-a-real-key", "SRMS_AI_MODEL": "test"}):
            self.assertEqual(answer("help", summary)[1], "privacy fallback")
        with patch.dict("os.environ", {"SRMS_AI_PROVIDER": "openai-compatible", "SRMS_AI_DATA_SHARING_ALLOWED": "true", "SRMS_AI_BASE_URL": "https://invalid.example", "SRMS_AI_API_KEY": "not-a-real-key", "SRMS_AI_MODEL": "test"}), patch("records.services.ai.urlopen", side_effect=TimeoutError):
            self.assertEqual(answer("help", summary)[1], "graceful fallback")
