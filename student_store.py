"""In-memory/JSON-backed student store (no database required)."""
import os, json, threading

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_FILE = os.path.join(BASE_DIR, "data", "students.json")

_lock = threading.Lock()
_students = None


def _load():
    global _students
    if _students is not None:
        return _students
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            _students = json.load(f)
    except Exception:
        _students = []
    return _students


def _save():
    global _students
    try:
        os.makedirs(os.path.dirname(DATA_FILE), exist_ok=True)
        with open(DATA_FILE, "w", encoding="utf-8") as f:
            json.dump(_students or [], f, indent=2)
    except Exception:
        pass


def find_student(identifier):
    """Find a student by scholar number, roll number, or email."""
    ident = (identifier or "").strip().lower()
    for s in _load():
        if (str(s.get("scholar_number", "")).lower() == ident
                or str(s.get("roll_number", "")).lower() == ident
                or str(s.get("email", "")).lower() == ident):
            s = dict(s)
            s["user_id"] = s.get("scholar_number") or s.get("roll_number")
            if "verified" not in s:
                s["verified"] = False
            return s
    return None


def update_password(identifier, new_password):
    """Update a student's password."""
    ident = (identifier or "").strip().lower()
    with _lock:
        students = _load()
        for s in students:
            if (str(s.get("scholar_number", "")).lower() == ident
                    or str(s.get("roll_number", "")).lower() == ident
                    or str(s.get("email", "")).lower() == ident):
                s["password"] = new_password
                _save()
                return True
    return False

def set_verified(identifier, value=True):
    """Mark a student as verified."""
    ident = (identifier or "").strip().lower()
    with _lock:
        students = _load()
        for s in students:
            if (str(s.get("scholar_number", "")).lower() == ident
                    or str(s.get("roll_number", "")).lower() == ident
                    or str(s.get("email", "")).lower() == ident):
                s["verified"] = value
                _save()
                return True
    return False


def add_student(name, scholar_number, email, department, section, password, roll_number=None):
    with _lock:
        students = _load()
        # duplicate check
        for s in students:
            if str(s.get("scholar_number", "")).lower() == str(scholar_number).lower():
                return False, "Scholar number already registered"
            if str(s.get("email", "")).lower() == str(email).lower():
                return False, "Email already registered"
        if not roll_number:
            roll_number = scholar_number[-3:] if len(scholar_number) >= 3 else scholar_number
        students.append({
            "name": name,
            "email": email,
            "scholar_number": scholar_number,
            "roll_number": roll_number,
            "department": department,
            "section": section,
            "password": password,
            "role": "student",
            "verified": False,
        })
        _students = students
        _save()
        return True, "Registration successful"