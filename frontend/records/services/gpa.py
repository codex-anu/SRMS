from decimal import Decimal, ROUND_CEILING


# RTU B.Tech CBCS Guidelines, effective 2020-21 onward, Table 10.3.
GRADE_POINTS = {
    "A++": Decimal("10"), "A+": Decimal("9"), "A": Decimal("8.5"),
    "B+": Decimal("8"), "B": Decimal("7.5"), "C+": Decimal("7"),
    "C": Decimal("6.5"), "D+": Decimal("6"), "D": Decimal("5.5"),
    "E+": Decimal("5"), "E": Decimal("4"), "F": Decimal("0"),
}
PASS_POINT = Decimal("4")


def round_rtu(value):
    """RTU says round upward to two decimal places (ceiling, not half-up)."""
    return Decimal(value).quantize(Decimal("0.01"), rounding=ROUND_CEILING)


def calculate_gpa(courses, *, cumulative=False):
    """Calculate with (credits, grade_point) rows; incomplete rows invalidate result."""
    courses = list(courses)
    if any(row.get("status") == "incomplete" for row in courses):
        return {"value": None, "numerator": None, "denominator": None, "pending": True}
    numerator = Decimal("0")
    denominator = Decimal("0")
    for row in courses:
        credits = Decimal(str(row["credits"]))
        point = Decimal(str(row["grade_point"]))
        if credits < 0:
            raise ValueError("Credits cannot be negative.")
        if cumulative and point < PASS_POINT:
            continue
        numerator += credits * point
        denominator += credits
    value = round_rtu(numerator / denominator) if denominator else None
    return {"value": value, "numerator": numerator, "denominator": denominator, "pending": False}


def latest_course_attempts(entries):
    """Keep only the latest appearance of each course code for cumulative work."""
    latest = {}
    for entry in entries:
        term = entry.result.term
        order = (term.academic_year, term.semester_number or 0, entry.result.calculated_at, entry.pk or 0)
        code = entry.snapshot.get("subject_code", entry.subject.code)
        if code not in latest or order >= latest[code][0]:
            latest[code] = (order, entry)
    return [item[1] for item in latest.values()]
