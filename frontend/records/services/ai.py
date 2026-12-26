"""Optional AI provider boundary. No student identifiers or names leave SRMS."""
import json
import os
import re
from urllib.error import URLError
from urllib.request import Request, urlopen


def academic_summary(students):
    rows = list(students)
    count = len(rows)
    if not count:
        return {"students": 0, "average": 0, "grades": {}, "subject_averages": []}
    grade_counts = {}
    for student in rows:
        grade_counts[student.grade] = grade_counts.get(student.grade, 0) + 1
    subject_averages = [round(sum(float(s.marks[i]) for s in rows) / count, 2) for i in range(5)]
    return {
        "students": count,
        "average": round(sum(float(s.percentage) for s in rows) / count, 2),
        "grades": grade_counts,
        "subject_averages": subject_averages,
    }


def sanitize_question(question, private_terms=()):
    safe = question[:1000]
    for term in sorted((str(value) for value in private_terms if value), key=len, reverse=True):
        safe = re.sub(re.escape(term), "[redacted]", safe, flags=re.IGNORECASE)
    return re.sub(r"\b[A-Z]{1,4}\d{2,}\b", "[redacted]", safe, flags=re.IGNORECASE)


def answer(question, summary, private_terms=()):
    # Local aggregate-only insight is always available and keeps core operation independent of AI.
    averages = summary["subject_averages"]
    weakest = min(enumerate(averages, 1), key=lambda item: item[1]) if averages else (None, None)
    fallback = f"The current group average is {summary['average']}% across {summary['students']} record(s)."
    if weakest[0] is not None:
        fallback += f" Subject {weakest[0]} has the lowest average ({weakest[1]}%). Consider reviewing the topics assessed there."
    if os.environ.get("SRMS_AI_PROVIDER", "disabled").lower() != "openai-compatible":
        return fallback, "local"
    if os.environ.get("SRMS_AI_DATA_SHARING_ALLOWED", "false").lower() not in {"1", "true", "yes"}:
        return fallback, "privacy fallback"
    endpoint = os.environ.get("SRMS_AI_BASE_URL", "").rstrip("/")
    api_key = os.environ.get("SRMS_AI_API_KEY", "")
    model = os.environ.get("SRMS_AI_MODEL", "")
    if not (endpoint and api_key and model):
        return fallback, "configuration fallback"
    # The payload contains the user's question and class aggregates only; no names or IDs.
    safe_question = sanitize_question(question, private_terms)
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": "Give cautious educational guidance based only on aggregate academic data. Never infer individual student facts."},
            {"role": "user", "content": json.dumps({"question": safe_question, "aggregate": summary})},
        ],
        "temperature": 0.2,
    }
    request = Request(endpoint + "/chat/completions", data=json.dumps(payload).encode(), headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}, method="POST")
    try:
        with urlopen(request, timeout=8) as response:
            data = json.loads(response.read())
        content = data["choices"][0]["message"]["content"].strip()
        return (content[:4000] or fallback), "AI provider"
    except (URLError, TimeoutError, ValueError, KeyError, IndexError):
        return fallback, "graceful fallback"
