"""In-memory/JSON-backed professor store (no database required)."""
import os, json, threading
from werkzeug.security import generate_password_hash, check_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_FILE = os.path.join(BASE_DIR, "data", "professors.json")

_lock = threading.Lock()
_professors = None


def _load():
    global _professors
    if _professors is not None:
        return _professors
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            _professors = json.load(f)
    except Exception:
        _professors = []
    # seed a default professor if empty
    if not _professors:
        _professors = [{
            "user_id": 1,
            "name": "Professor MANIT",
            "email": "professor@manit.ac.in",
            "password": generate_password_hash("professor123", method="pbkdf2:sha256"),
            "role": "professor",
            "department": "Computer Science & Engineering",
            "professor_id_code": "PROF-MANIT-1",
        }]
        _save()
    return _professors


def _save():
    global _professors
    try:
        os.makedirs(os.path.dirname(DATA_FILE), exist_ok=True)
        with open(DATA_FILE, "w", encoding="utf-8") as f:
            json.dump(_professors or [], f, indent=2)
    except Exception:
        pass


def find_professor(email):
    email = (email or "").strip().lower()
    for p in _load():
        if str(p.get("email", "")).lower() == email:
            return p
    return None


def add_professor(name, email, department, password):
    with _lock:
        profs = _load()
        for p in profs:
            if str(p.get("email", "")).lower() == email.lower():
                return False, "Email already registered"
        import uuid
        new_id = (profs[-1]["user_id"] + 1) if profs else 1
        profs.append({
            "user_id": new_id,
            "name": name,
            "email": email,
            "password": generate_password_hash(password, method="pbkdf2:sha256"),
            "role": "professor",
            "department": department,
            "professor_id_code": f"PROF-MANIT-{new_id}",
        })
        _professors = profs
        _save()
        return True, profs[-1]["professor_id_code"]