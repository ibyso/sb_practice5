"""원본 데이터 조회 DTO (docs/04_raw_data.md 3절)."""

from typing import Generic, TypeVar

from pydantic import BaseModel

from app.schemas.common import DecimalNumber, IdStr, KstDateTime

T = TypeVar("T")


class RawFileOut(BaseModel):
    id: IdStr
    file_kind: str
    file_name: str
    row_count: int
    loaded_at: KstDateTime


class RawFileInfo(BaseModel):
    file_name: str
    loaded_at: KstDateTime
    row_count: int


class RawStationOut(BaseModel):
    id: IdStr
    source_row_no: int
    loaded_at: KstDateTime
    station_id: str
    station_name: str
    region_id: str
    region_name: str
    capacity: int
    latitude: DecimalNumber | None
    longitude: DecimalNumber | None


class RawEventOut(BaseModel):
    id: IdStr
    source_row_no: int
    loaded_at: KstDateTime
    event_id: str
    station_id: str
    event_at: KstDateTime
    event_type: str
    updated_at: KstDateTime


class RawPage(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    size: int
    file: RawFileInfo | None
