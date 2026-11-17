"""JSON-backed subject store (no database required)."""
import os, json, threading

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_FILE = os.path.join(BASE_DIR, "data", "subjects.json")

_lock = threading.Lock()
_subjects = None


def _load():
    global _subjects
    if _subjects is not None:
        return _subjects
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            _subjects = json.load(f)
    except Exception:
        _subjects = []
    return _subjects


def _save():
    global _subjects
    try:
        os.makedirs(os.path.dirname(DATA_FILE), exist_ok=True)
        with open(DATA_FILE, "w", encoding="utf-8") as f:
            json.dump(_subjects or [], f, indent=2)
    except Exception:
        pass


def list_subjects(prof_id):
    return [s for s in _load() if s.get("professor_id") == prof_id]


def add_subject(prof_id, code, name, semester, section):
    with _lock:
        subjects = _load()
        for s in subjects:
            if (s.get("professor_id") == prof_id and s.get("subject_code") == code
                    and s.get("section") == section):
                return False, f"Subject code {code} with Section {section} already exists"
        new_id = (max((s.get("subject_id", 0) for s in subjects), default=0) + 1)
        subjects.append({
            "subject_id": new_id,
            "subject_code": code,
            "subject_name": name,
            "semester": semester,
            "section": section,
            "professor_id": prof_id,
        })
        _subjects = subjects
        _save()
        return True, "Subject created successfully"


def delete_subject(subject_id, prof_id):
    with _lock:
        subjects = _load()
        for i, s in enumerate(subjects):
            if s.get("subject_id") == subject_id and s.get("professor_id") == prof_id:
                del subjects[i]
                _subjects = subjects
                _save()
                return True
    return False