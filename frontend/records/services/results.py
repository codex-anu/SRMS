from django.db import transaction

from records.models import Student, StudentIdSequence
import student_result_management_system as legacy


def calculate_result(marks):
    """Keep the original five-subject total, percentage and grade policy."""
    return legacy.calculate_result(marks)


@transaction.atomic
def next_student_id():
    # Bootstrap from persisted records on first use, then serialize allocation.
    highest = 0
    for value in Student.objects.values_list("student_id", flat=True):
        if value.startswith("S") and value[1:].isdigit():
            highest = max(highest, int(value[1:]))
    sequence, _ = StudentIdSequence.objects.get_or_create(pk=1, defaults={"next_value": highest + 1})
    sequence = StudentIdSequence.objects.select_for_update().get(pk=sequence.pk)
    number = max(sequence.next_value, highest + 1)
    while Student.objects.filter(student_id=f"S{number:03d}").exists():
        number += 1
    sequence.next_value = number + 1
    sequence.save(update_fields=("next_value",))
    return f"S{number:03d}"
