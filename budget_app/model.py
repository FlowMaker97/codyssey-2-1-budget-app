from dataclasses import dataclass
from datetime import date
import re
from uuid import uuid4

FIELDS = ['date', 'type', 'category', 'amount', 'memo', 'tags']


def day(value):
    try:
        if date.fromisoformat(value).isoformat() == value:
            return value
    except ValueError:
        pass
    raise ValueError(f"잘못된 날짜 {value!r}. 실제 날짜를 YYYY-MM-DD로 입력하세요.")


def month(value):
    try:
        day(value + '-01')
    except ValueError:
        raise ValueError("월은 YYYY-MM 형식으로 입력하세요.") from None
    return value


def positive(value: str | int) -> int:
    if not re.fullmatch('[0-9]+', str(value)) or int(value) <= 0:
        raise ValueError(f"{value!r} 대신 1 이상의 정수를 입력하세요.")
    return int(value)


def label(value):
    if not value.strip() or not value.isprintable():
        raise ValueError("비어 있지 않은 한 줄 이름을 입력하세요.")
    return value.strip()


@dataclass(frozen=True)
class Transaction:
    id: str
    date: str
    type: str
    category: str
    amount: int
    memo: str
    tags: list[str]

    @classmethod
    def create(cls, row: dict[str, str], categories: set[str],
               identifier: str | None = None) -> "Transaction":
        kind = row['type'].strip()
        if kind not in ('income', 'expense'):
            raise ValueError("유형은 income 또는 expense를 사용하세요.")
        category = label(row['category'])
        if category not in categories:
            raise ValueError(f"{category} 미등록. category add --name 으로 먼저 등록하세요.")
        tags = [label(tag) for tag in row['tags'].split(',') if tag.strip()]
        return cls(identifier or uuid4().hex, day(row['date'].strip()), kind,
                   category, positive(row['amount'].strip()), row['memo'], tags)

    def csv_row(self):
        return dict(vars(self), amount=str(self.amount), tags=','.join(self.tags))
