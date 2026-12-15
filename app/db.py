import os
from collections.abc import Generator
from pathlib import Path

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./e5.db")
_es_sqlite = DATABASE_URL.startswith("sqlite")
_url = make_url(DATABASE_URL)
_db_file = _url.database if _es_sqlite else None
DATABASE_PATH = (
    Path(_db_file).resolve()
    if _db_file and _db_file != ":memory:"
    else Path.cwd() / "e5.db"
)

if _db_file and _db_file != ":memory:":
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False} if _es_sqlite else {},
)


if _es_sqlite:
    @event.listens_for(engine, "connect")
    def _configurar_sqlite(connection, _record):
        cursor = connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA synchronous=NORMAL")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA wal_autocheckpoint=1000")
        cursor.execute("PRAGMA journal_size_limit=8388608")
        cursor.close()


class Base(DeclarativeBase):
    pass


SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    with SessionLocal() as session:
        yield session


# Columnas agregadas a tablas que ya existían. create_all crea las tablas que
# faltan, pero no agrega columnas a una tabla existente (como la base de la Pi).
COLUMNAS_AGREGADAS: dict[str, dict[str, str]] = {
    "fruta": {"e2_descartada": "BOOLEAN NOT NULL DEFAULT FALSE"},
}


def agregar_columnas_faltantes(motor=engine) -> list[str]:
    """Agrega las columnas de COLUMNAS_AGREGADAS que no estén. Devuelve las agregadas."""
    inspector = inspect(motor)
    agregadas = []
    with motor.begin() as conexion:
        for tabla, columnas in COLUMNAS_AGREGADAS.items():
            if not inspector.has_table(tabla):
                continue
            existentes = {columna["name"] for columna in inspector.get_columns(tabla)}
            for nombre, definicion in columnas.items():
                if nombre not in existentes:
                    conexion.execute(text(f"ALTER TABLE {tabla} ADD COLUMN {nombre} {definicion}"))
                    agregadas.append(f"{tabla}.{nombre}")
    return agregadas


def crear_tablas() -> None:
    from app import models

    Base.metadata.create_all(bind=engine)
    agregar_columnas_faltantes(engine)
