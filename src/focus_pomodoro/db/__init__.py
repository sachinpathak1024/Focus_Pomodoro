"""Storage layer: a local SQLite database (one file, no server)."""
from .database import SCHEMA_VERSION, Database

__all__ = ["Database", "SCHEMA_VERSION"]
