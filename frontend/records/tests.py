from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import Student, StudentProfile
from .models import AuditEvent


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
