"""Generate identifiers (ULID, DEC-019)."""
from ulid import default_generator


def new_id() -> str:
    return str(default_generator.generate())
