"""Install the confirmation-receipt table without rebuilding the education database."""
from pathlib import Path

from src.infrastructure.db import execute


if __name__ == "__main__":
    sql = Path(__file__).parent / "sql/migrations/support_task_receipt.sql"
    execute(sql.read_text(encoding="utf-8"))
