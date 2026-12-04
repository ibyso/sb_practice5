"""원본 CSV 적재 테이블 (docs/04_raw_data.md 1절).

raw_bike_checkouts/raw_bike_returns.station_id 는 raw_stations.station_id 와 업무 키 관계이며 FK 는 두지 않는다.
"""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import CHAR, BigInteger, DateTime, ForeignKey, Integer, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class RawImportFile(Base):
    __tablename__ = "raw_import_files"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    file_kind: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    file_name: Mapped[str] = mapped_column(String(200), nullable=False)
    sha256: Mapped[str] = mapped_column(CHAR(64), nullable=False)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False)
    loaded_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)


class RawStation(Base):
    __tablename__ = "raw_stations"
    __table_args__ = (UniqueConstraint("import_file_id", "station_id", name="uq_raw_stations_file_station"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    import_file_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("raw_import_files.id"), nullable=False)
    source_row_no: Mapped[int] = mapped_column(Integer, nullable=False)
    loaded_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    station_id: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    station_name: Mapped[str] = mapped_column(String(100), nullable=False)
    region_id: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    region_name: Mapped[str] = mapped_column(String(50), nullable=False)
    capacity: Mapped[int] = mapped_column(Integer, nullable=False)
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(17, 15), nullable=True)
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(18, 15), nullable=True)


class _RawEventMixin:
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    source_row_no: Mapped[int] = mapped_column(Integer, nullable=False)
    loaded_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    event_id: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    station_id: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    event_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    event_type: Mapped[str] = mapped_column(String(10), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)


class RawBikeCheckout(_RawEventMixin, Base):
    __tablename__ = "raw_bike_checkouts"

    import_file_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("raw_import_files.id"), nullable=False)


class RawBikeReturn(_RawEventMixin, Base):
    __tablename__ = "raw_bike_returns"

    import_file_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("raw_import_files.id"), nullable=False)
