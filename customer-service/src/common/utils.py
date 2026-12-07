import uuid
from datetime import datetime, UTC


def get_uid(prefix: str):
    return f"{prefix}_{uuid.uuid4().hex}"

def get_utcnow():
    return datetime.now(tz=UTC)