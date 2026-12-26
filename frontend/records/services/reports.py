def class_report(students):
    rows = list(students)
    if not rows:
        return ""
    lines = ["STUDENT RESULT MANAGEMENT SYSTEM — CLASS REPORT", "=" * 64]
    for student in rows:
        lines.append(f"{student.student_id} | {student.name} | {student.total} | {student.percentage}% | {student.grade}")
    lines.append("=" * 64)
    lines.append(f"Total students: {len(rows)}")
    return "\n".join(lines) + "\n"
