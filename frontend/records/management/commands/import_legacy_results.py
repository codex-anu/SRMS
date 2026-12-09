from decimal import Decimal, InvalidOperation
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from records.models import Student
from records.services.results import calculate_result


class Command(BaseCommand):
    help = "Safely import legacy pipe-delimited results without overwriting database records."

    def add_arguments(self, parser):
        parser.add_argument("--source", default=str(Path(__file__).resolve().parents[4] / "backend" / "student_results.txt"))
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **options):
        source = Path(options["source"]).expanduser().resolve()
        if not source.is_file():
            raise CommandError(f"Source file not found: {source}")
        imported = skipped = 0
        pending = []
        with source.open(encoding="utf-8") as stream:
            for line_number, line in enumerate(stream, start=1):
                if not line.strip():
                    continue
                fields = line.rstrip("\r\n").split("|")
                try:
                    if len(fields) != 6:
                        raise ValueError("expected six fields")
                    student_id, name, raw_marks, _old_total, _old_percent, _old_grade = fields
                    decimal_marks = [Decimal(value) for value in raw_marks.split(",")]
                    if not student_id.strip() or not name.strip() or len(decimal_marks) != 5 or any(not m.is_finite() or not 0 <= m <= 100 for m in decimal_marks):
                        raise ValueError("invalid identity or marks")
                    marks = [float(value) for value in decimal_marks]
                    total, percentage, grade = calculate_result(marks)
                    if Student.objects.filter(student_id=student_id.strip()).exists() or any(s.student_id == student_id.strip() for s in pending):
                        skipped += 1
                        continue
                    pending.append(Student(student_id=student_id.strip(), name=name.strip(), marks=marks, total=total, percentage=percentage, grade=grade))
                except (ValueError, InvalidOperation, TypeError) as error:
                    raise CommandError(f"Invalid record at line {line_number}: {error}") from error
        if not options["dry_run"]:
            with transaction.atomic():
                Student.objects.bulk_create(pending, ignore_conflicts=True)
        imported = len(pending)
        label = "would import" if options["dry_run"] else "imported"
        self.stdout.write(self.style.SUCCESS(f"Validated {imported} records to {label}; skipped {skipped} existing records."))
