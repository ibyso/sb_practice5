"""KST 일시 유틸. API 일시 형식은 'YYYY-MM-DD HH:mm:ss' 만 허용한다."""

import re
from datetime import datetime
from zoneinfo import ZoneInfo

KST = ZoneInfo("Asia/Seoul")
KST_FORMAT = "%Y-%m-%d %H:%M:%S"
# re.ASCII: 유니코드 숫자(예: 아라비아-인도 숫자)를 조용히 받아들이지 않도록 ASCII 숫자만 허용
_KST_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}", re.ASCII)


def now_kst() -> datetime:
    """현재 KST 시각을 초 단위로 자른 naive datetime 으로 돌려준다(DB 저장용)."""
    return datetime.now(KST).replace(tzinfo=None, microsecond=0)


def parse_kst(value: str) -> datetime:
    """엄격한 형식 파싱. 형식이 다르거나 존재하지 않는 날짜면 ValueError."""
    if not isinstance(value, str) or not _KST_PATTERN.fullmatch(value):
        raise ValueError("invalid datetime format")
    return datetime.strptime(value, KST_FORMAT)


def format_kst(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is not None:
        value = value.astimezone(KST).replace(tzinfo=None)
    return value.strftime(KST_FORMAT)
