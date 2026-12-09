from decimal import Decimal, InvalidOperation
from functools import wraps

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .models import Student, StudentProfile
from .services.results import calculate_result, next_student_id
from .services.audit import record_event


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
