"""
Re-export Base from the root database module.
All ORM models must use the SAME Base instance so SQLAlchemy can track
all tables in one metadata registry.

core/models/*           → from database import Base          (root database.py)
modules/catalogue/models/* → from models.base_model import Base  (this file)
Both resolve to the same object.
"""
from database import Base  # single source of truth

__all__ = ["Base"]
