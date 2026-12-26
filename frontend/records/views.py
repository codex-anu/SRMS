from decimal import Decimal, InvalidOperation
from functools import wraps

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, HttpResponseForbidden
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .models import AcademicTerm, Student, StudentProfile, Subject, TermResult, TermResultEntry
from .services.results import calculate_result, next_student_id
from .services.audit import record_event
from .services.gpa import GRADE_POINTS, calculate_gpa, latest_course_attempts, round_rtu


def _role(user):
    if user.is_staff or user.is_superuser:
        return "admin"
    try:
        return user.srms_profile.role
    except StudentProfile.DoesNotExist:
        return ""


def staff_required(view):
    @login_required
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if _role(request.user) not in {"admin", "faculty"}:
            return HttpResponseForbidden("Faculty access is required.")
        return view(request, *args, **kwargs)
    return wrapped


def visible_students(user):
    role = _role(user)
    if role == "admin":
        return Student.objects.all()
    if role == "faculty":
        return Student.objects.filter(authorized_faculty__user=user).distinct()
    try:
        student = user.srms_profile.student
    except (StudentProfile.DoesNotExist, Student.DoesNotExist):
        return Student.objects.none()
    return Student.objects.filter(pk=student.pk)


def _legacy(student):
    return student.as_legacy_dict()


def _student_or_404(user, student_id):
    student = get_object_or_404(visible_students(user), student_id__iexact=student_id)
    return student


def _parse_form(request):
    name = request.POST.get("name", "").strip()
    if not name or len(name) > 160:
        raise ValueError("Enter a student name of 1–160 characters.")
    marks = []
    for i in range(1, 6):
        try:
            mark = Decimal(request.POST.get(f"subject_{i}", ""))
        except (InvalidOperation, TypeError):
            raise ValueError(f"Subject {i} marks are required and must be numeric.")
        if not mark.is_finite() or mark < 0 or mark > 100:
            raise ValueError("Marks should be between 0 and 100.")
        marks.append(float(mark))
    total, percentage, grade = calculate_result(marks)
    return name, marks, total, percentage, grade


def login_view(request):
    if request.user.is_authenticated:
        return redirect("records:dashboard")
    if request.method == "POST":
        user = authenticate(request, username=request.POST.get("username", ""), password=request.POST.get("password", ""))
        if user is not None and _role(user):
            login(request, user)
            next_url = request.GET.get("next", "")
            if url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
                return redirect(next_url)
            return redirect("records:dashboard")
        messages.error(request, "Invalid credentials or SRMS access is not assigned.")
    return render(request, "records/login.html")


@login_required
@require_POST
def logout_view(request):
    logout(request)
    return redirect("records:login")


@login_required
def dashboard(request):
    students = visible_students(request.user)
    total_students = students.count()
    avg_percentage = sum((s.percentage for s in students), Decimal("0")) / total_students if total_students else 0
    top = students.order_by("-percentage").first()
    grade_counts = {grade: students.filter(grade=grade).count() for grade in ("A+", "A", "B", "C", "D", "F")}
    grade_data = [{"grade": grade, "count": count, "percentage": round(count * 100 / total_students, 1) if total_students else 0} for grade, count in grade_counts.items()]
    return render(request, "records/dashboard.html", {
        "total_students": total_students, "avg_percentage": round(avg_percentage, 2),
        "top_student": _legacy(top) if top else None, "grade_data": grade_data,
        "pass_count": sum(v for g, v in grade_counts.items() if g != "F"), "fail_count": grade_counts["F"],
    })


@login_required
def list_students(request):
    return render(request, "records/list_students.html", {"students": [_legacy(s) for s in visible_students(request.user)]})


@staff_required
def add_student(request):
    if request.method == "POST":
        try:
            name, marks, total, percentage, grade = _parse_form(request)
            student = Student.objects.create(student_id=next_student_id(), name=name, marks=marks, total=total, percentage=percentage, grade=grade)
            if _role(request.user) == "faculty":
                request.user.srms_profile.authorized_students.add(student)
            record_event(request.user, "created", "student", student.student_id)
            messages.success(request, f"Student {name} (ID: {student.student_id}) added successfully!")
            return redirect("records:list_students")
        except ValueError as error:
            messages.error(request, str(error))
    return render(request, "records/add_student.html")


@login_required
def search_student(request):
    query = request.GET.get("query", "").strip()
    results = visible_students(request.user)
    if query:
        from django.db.models import Q
        results = results.filter(Q(student_id__iexact=query) | Q(name__icontains=query))
    return render(request, "records/search_student.html", {"query": query, "results": [_legacy(s) for s in results]})


@login_required
def student_details(request, student_id):
    return render(request, "records/student_details.html", {"student": _legacy(_student_or_404(request.user, student_id))})


@staff_required
def update_student(request, student_id):
    student = get_object_or_404(visible_students(request.user), student_id__iexact=student_id)
    if request.method == "POST":
        try:
            name, marks, total, percentage, grade = _parse_form(request)
            student.name, student.marks = name, marks
            student.total, student.percentage, student.grade = total, percentage, grade
            student.save(update_fields=("name", "marks", "total", "percentage", "grade", "updated_at"))
            record_event(request.user, "updated", "student", student.student_id)
            messages.success(request, f"Student {name} updated successfully!")
            return redirect("records:student_details", student_id=student.student_id)
        except ValueError as error:
            messages.error(request, str(error))
    return render(request, "records/update_student.html", {"student": _legacy(student)})


@staff_required
@require_POST
def delete_student(request, student_id):
    student = get_object_or_404(visible_students(request.user), student_id__iexact=student_id)
    name = student.name
    record_event(request.user, "deleted", "student", student.student_id)
    student.delete()
    messages.success(request, f"Student {name} deleted successfully!")
    return redirect("records:list_students")


@login_required
def result_summary(request):
    students = visible_students(request.user)
    count = students.count()
    if not count:
        return render(request, "records/result_summary.html", {"total_students": 0, "avg_percentage": 0, "pass_percentage": 0, "fail_percentage": 0, "grade_percentages": {}, "highest_student": None, "lowest_student": None})
    avg = sum((s.percentage for s in students), Decimal("0")) / count
    pass_count = students.exclude(grade="F").count()
    grade_counts = {g: students.filter(grade=g).count() for g in ("A+", "A", "B", "C", "D", "F")}
    return render(request, "records/result_summary.html", {
        "total_students": count, "avg_percentage": round(avg, 2),
        "pass_percentage": round(pass_count * 100 / count, 1), "fail_percentage": round((count-pass_count) * 100 / count, 1),
        "grade_counts": grade_counts, "grade_percentages": {g: round(v * 100 / count, 1) for g, v in grade_counts.items()},
        "highest_student": _legacy(students.order_by("-percentage").first()), "lowest_student": _legacy(students.order_by("percentage").first()),
    })


@staff_required
def export_results(request):
    from .services.reports import class_report
    report = class_report(visible_students(request.user))
    if not report:
        messages.error(request, "No student records available to export.")
        return redirect("records:dashboard")
    response = HttpResponse(report, content_type="text/plain; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="class_report.txt"'
    return response


@staff_required
def export_results_csv(request):
    import csv
    from io import StringIO
    students = visible_students(request.user)
    output = StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(("Student ID", "Name", "Subject 1", "Subject 2", "Subject 3", "Subject 4", "Subject 5", "Total", "Percentage", "Grade"))
    for student in students:
        writer.writerow((student.student_id, student.name, *student.marks, student.total, student.percentage, student.grade))
    response = HttpResponse(output.getvalue(), content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="student_results.csv"'
    record_event(request.user, "exported", "student_csv", students.count())
    return response


@staff_required
def export_term_results_csv(request):
    import csv
    from io import StringIO
    results = TermResult.objects.filter(student__in=visible_students(request.user)).select_related("student", "term").prefetch_related("entries__subject")
    if request.GET.get("term"):
        results = results.filter(term_id=request.GET["term"])
    output = StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(("Student ID", "Name", "Term", "Academic year", "Scheme", "Subject code", "Subject", "Attempt", "Marks", "Maximum", "Credits", "Status", "Grade", "Grade points", "SGPA", "CGPA"))
    for result in results:
        for entry in result.entries.all():
            writer.writerow((result.student.student_id, result.student.name, result.term.name,
                result.term.academic_year, result.term.get_scheme_display(), entry.snapshot.get("subject_code", ""),
                entry.snapshot.get("subject_name", ""), entry.attempt_number, entry.raw_marks if entry.raw_marks is not None else "",
                entry.snapshot.get("maximum_marks", ""), entry.snapshot.get("credits", ""), entry.status,
                entry.grade, entry.grade_point if entry.grade_point is not None else "",
                result.calculation_snapshot.get("sgpa", ""), result.calculation_snapshot.get("cgpa", "")))
    response = HttpResponse(output.getvalue(), content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="semester_results.csv"'
    record_event(request.user, "exported", "term_result_csv", results.count())
    return response


@login_required
def ai_assistant(request):
    answer_text = source = None
    if request.method == "POST":
        question = request.POST.get("question", "").strip()
        if not question or len(question) > 1000:
            messages.error(request, "Enter a question up to 1,000 characters.")
        else:
            from .services.ai import academic_summary, answer
            scoped_students = list(visible_students(request.user))
            private_terms = [value for student in scoped_students for value in (student.student_id, student.name, str(student.total), str(student.percentage), *student.marks)]
            answer_text, source = answer(question, academic_summary(scoped_students), private_terms)
    return render(request, "records/ai_assistant.html", {"answer": answer_text, "answer_source": source})


@staff_required
def academic_setup(request):
    """Staff-managed terms and unlimited term-specific subject rows."""
    if request.method == "POST":
        action = request.POST.get("action")
        try:
            if action == "term":
                name = request.POST.get("name", "").strip()
                academic_year = request.POST.get("academic_year", "").strip()
                semester_number = int(request.POST.get("semester_number", ""))
                scheme = request.POST.get("scheme", AcademicTerm.RTU_CBCS_2020)
                repeat_policy = request.POST.get("repeat_attempt_policy", AcademicTerm.REPEAT_LATEST)
                if not name or len(name) > 80 or not academic_year or len(academic_year) > 20 or not 1 <= semester_number <= 12:
                    raise ValueError("Term details are invalid.")
                if scheme not in dict(AcademicTerm.SCHEME_CHOICES) or repeat_policy not in dict(AcademicTerm.REPEAT_CHOICES):
                    raise ValueError("Select a supported RTU policy.")
                term = AcademicTerm.objects.create(
                    name=name, academic_year=academic_year, semester_number=semester_number,
                    scheme=scheme, repeat_attempt_policy=repeat_policy,
                )
                record_event(request.user, "created", "academic_term", term.pk)
                messages.success(request, "Academic term created.")
            elif action == "subject":
                term = get_object_or_404(AcademicTerm, pk=request.POST.get("term"))
                code = request.POST.get("code", "").strip().upper()
                name = request.POST.get("subject_name", "").strip()
                maximum = Decimal(request.POST.get("maximum_marks", "100"))
                credits = Decimal(request.POST.get("credits", "0"))
                if not code or len(code) > 20 or not name or len(name) > 120 or maximum != maximum.to_integral_value() or maximum <= 0 or maximum > 1000 or credits < 0 or credits > 99:
                    raise ValueError("Enter a code, name, maximum marks up to 1000, and non-negative credits.")
                Subject.objects.create(term=term, code=code, name=name, maximum_marks=maximum, credits=credits)
                record_event(request.user, "created", "subject", code)
                messages.success(request, "Subject added to the term.")
        except (ValueError, ArithmeticError, IntegrityError):
            messages.error(request, "Please enter valid term or subject details. Subject codes must be unique within a term.")
        return redirect("records:academic_setup")
    return render(request, "records/academic_setup.html", {"terms": AcademicTerm.objects.prefetch_related("subjects"),
        "scheme_choices": AcademicTerm.SCHEME_CHOICES, "default_scheme": AcademicTerm.RTU_CBCS_2020,
        "repeat_policy_choices": AcademicTerm.REPEAT_CHOICES, "default_repeat_policy": AcademicTerm.REPEAT_LATEST})


@staff_required
@transaction.atomic
def term_results(request):
    terms = AcademicTerm.objects.prefetch_related("subjects").all()
    selected_term = None
    students = visible_students(request.user)
    term_id = request.GET.get("term") or request.POST.get("term")
    if term_id:
        selected_term = get_object_or_404(terms, pk=term_id)
    if request.method == "POST" and selected_term:
        student = get_object_or_404(students, pk=request.POST.get("student"))
        subjects = list(selected_term.subjects.all())
        if not subjects:
            messages.error(request, "Add subjects to this term before entering results.")
            return redirect("records:term_results")
        result = TermResult.objects.filter(student=student, term=selected_term).first()
        rows = []
        try:
            for subject in subjects:
                raw = request.POST.get(f"marks_{subject.pk}", "").strip()
                status = request.POST.get(f"status_{subject.pk}", "graded")
                grade = request.POST.get(f"grade_{subject.pk}", "").upper()
                if status not in TermResultEntry.Status.values:
                    raise ValueError("Choose a valid course status.")
                if status == "incomplete":
                    point = None
                    grade = "IC"
                    raw_value = None
                elif status == "absent":
                    point = GRADE_POINTS["F"]
                    grade = "F"
                    raw_value = None
                else:
                    if grade not in GRADE_POINTS:
                        raise ValueError("Choose the official RTU grade for every graded course.")
                    point = GRADE_POINTS[grade]
                    raw_value = Decimal(raw) if raw else None
                    if raw_value is not None and (raw_value < 0 or raw_value > subject.maximum_marks):
                        raise ValueError("A mark is outside the subject maximum.")
                attempt_number = TermResultEntry.objects.filter(
                    result__student=student, subject__code=subject.code
                ).exclude(result__term=selected_term).count() + 1
                rows.append({"subject": subject, "raw_marks": raw_value,
                    "status": status, "grade": grade, "grade_point": point,
                    "attempt_number": attempt_number,
                    "snapshot": {"subject_code": subject.code, "subject_name": subject.name,
                              "credits": str(subject.credits), "maximum_marks": subject.maximum_marks,
                              "scheme": selected_term.scheme, "attempt_number": attempt_number}})
            if result is None:
                result = TermResult.objects.create(student=student, term=selected_term)
            result.entries.all().delete()
            rows = [TermResultEntry(result=result, **row) for row in rows]
            for row in rows:
                row.save()
            sgpa = calculate_gpa([{"credits": row.subject.credits,
                "grade_point": row.grade_point or 0,
                "status": "incomplete" if row.status == "incomplete" else row.status} for row in rows])
            prior_terms = Q(result__term__academic_year__lt=selected_term.academic_year)
            if selected_term.semester_number:
                prior_terms |= Q(result__term__academic_year=selected_term.academic_year,
                                 result__term__semester_number__lte=selected_term.semester_number)
            else:
                prior_terms |= Q(result__term=selected_term)
            attempts = latest_course_attempts(TermResultEntry.objects.filter(result__student=student).filter(prior_terms).select_related("result__term", "subject"))
            if selected_term.repeat_attempt_policy == AcademicTerm.REPEAT_ALL_PASSED:
                attempts = list(TermResultEntry.objects.filter(result__student=student).filter(prior_terms).select_related("result__term", "subject"))
            cgpa = calculate_gpa([{"credits": row.snapshot.get("credits", row.subject.credits),
                "grade_point": row.grade_point or 0,
                "status": "incomplete" if row.status == "incomplete" else row.status}
                for row in attempts], cumulative=True)
            if not result.legacy_subject_marks:
                result.subject_marks = {str(row.subject_id): str(row.raw_marks) if row.raw_marks is not None else row.status for row in rows}
            result.calculation_snapshot = {"scheme": selected_term.scheme,
                "formula": "sum(credits × grade points) / sum(registered course credits)",
                "sgpa": str(sgpa["value"]) if sgpa["value"] is not None else None,
                "cgpa": str(cgpa["value"]) if cgpa["value"] is not None else None,
                "numerator": str(sgpa["numerator"]) if sgpa["numerator"] is not None else None,
                "denominator": str(sgpa["denominator"]) if sgpa["denominator"] is not None else None,
                "cgpa_numerator": str(cgpa["numerator"]) if cgpa["numerator"] is not None else None,
                "cgpa_denominator": str(cgpa["denominator"]) if cgpa["denominator"] is not None else None,
                "rounding": "ceiling to 2 decimal places", "calculation_policy": selected_term.get_scheme_display()}
            result.calculation_snapshot["repeat_attempt_policy"] = selected_term.repeat_attempt_policy
            result.save()
            record_event(request.user, "updated", "term_result", result.pk)
            messages.success(request, "Semester result and calculation snapshot saved.")
            return redirect(f"{reverse('records:term_results')}?term={selected_term.pk}")
        except (ValueError, ArithmeticError):
            messages.error(request, "Review marks, course statuses, and RTU grades; no partial semester result was saved.")
    return render(request, "records/term_results.html", {"terms": terms, "selected_term": selected_term,
        "students": students, "grade_choices": GRADE_POINTS.keys(),
        "results": selected_term.results.filter(student__in=students).select_related("student").prefetch_related("entries__subject") if selected_term else []})


@login_required
def semester_results(request):
    students = visible_students(request.user)
    results = TermResult.objects.filter(student__in=students).select_related("term", "student").prefetch_related("entries__subject")
    return render(request, "records/semester_results.html", {"results": results})


@login_required
def gpa_calculator(request):
    result = None
    courses = []
    if request.method == "POST":
        try:
            count = int(request.POST.get("course_count", "0"))
            if count < 1 or count > 100:
                raise ValueError
            for i in range(count):
                credits = Decimal(request.POST.get(f"credits_{i}", ""))
                grade = request.POST.get(f"grade_{i}", "").upper()
                if not credits.is_finite() or credits < 0 or credits > 99 or grade not in GRADE_POINTS:
                    raise ValueError
                courses.append({"name": request.POST.get(f"course_{i}", "").strip() or f"Course {i+1}",
                    "credits": credits, "grade": grade, "grade_point": GRADE_POINTS[grade]})
            result = calculate_gpa(courses)
            previous = request.POST.get("previous_cgpa", "").strip()
            previous_credits = request.POST.get("previous_credits", "").strip()
            if previous or previous_credits:
                old_gpa, old_credits = Decimal(previous), Decimal(previous_credits)
                if not old_gpa.is_finite() or not old_credits.is_finite() or not Decimal("0") <= old_gpa <= 10 or old_credits <= 0:
                    raise ValueError
                earned = sum((c["credits"] for c in courses if c["grade_point"] >= 4), Decimal("0"))
                passed_points = sum((c["credits"] * c["grade_point"] for c in courses if c["grade_point"] >= 4), Decimal("0"))
                result["cgpa"] = round_rtu((old_gpa * old_credits + passed_points) / (old_credits + earned))
                result["prior_credits"] = old_credits
                result["earned_credits"] = earned
        except (ValueError, ArithmeticError, InvalidOperation, KeyError):
            messages.error(request, "Enter 1–100 courses, valid grades and non-negative credits. Prior CGPA and credits must be supplied together.")
    posted_count = int(request.POST.get("course_count", "5")) if request.method == "POST" and request.POST.get("course_count", "5").isdigit() else 5
    count = min(100, max(len(courses), posted_count, 1))
    course_rows = [{"index": i, "course": courses[i] if i < len(courses) else None} for i in range(count)]
    return render(request, "records/gpa_calculator.html", {"result": result, "courses": courses,
        "grade_choices": GRADE_POINTS.keys(), "grade_point_rows": GRADE_POINTS.items(),
        "course_rows": course_rows, "course_count": count})
