import json
import os
import shutil
from collections.abc import Iterator, Iterable
from contextlib import contextmanager
from time import time_ns
from uuid import uuid4
from pathlib import Path
from tempfile import NamedTemporaryFile
from .model import Transaction, label


@contextmanager
def exclusive(folder: str) -> Iterator[None]:
    root = Path(folder)
    root.mkdir(parents=True, exist_ok=True)
    lock = root / '.budget.lock'
    try:
        handle = lock.open('x', encoding='ascii')
    except FileExistsError:
        raise ValueError("저장소 잠금 중입니다. 다른 실행 종료 후 재시도하거나 README의 복구 절차를 확인하세요.") from None
    try:
        with handle:
            print(os.getpid(), file=handle)
        yield
    finally:
        lock.unlink(missing_ok=True)


def backup(path: Path) -> None:
    folder = path.parent / 'backups'
    folder.mkdir(mode=0o700, exist_ok=True)
    target = folder / f'{path.name}.{time_ns()}-{uuid4().hex}.bak'
    with NamedTemporaryFile(dir=folder, delete=False) as out:
        temp = Path(out.name)
        try:
            with path.open('rb') as source:
                shutil.copyfileobj(source, out)
            out.flush()
            os.fsync(out.fileno())
            out.close()
            temp.replace(target)
        finally:
            temp.unlink(missing_ok=True)


def read(path: Path) -> Iterator[dict]:
    with path.open(encoding='utf-8') as source:
        for number, line in enumerate(source, 1):
            try:
                yield json.loads(line)
            except ValueError:
                raise ValueError(f"{path.name} {number}행 오류. JSON을 확인하세요.") from None


def replace(path: Path, rows: Iterable[dict]) -> None:
    # 같은 디렉터리에서 모두 기록한 뒤 교체한다.
    with NamedTemporaryFile('w', prefix='.budget-tmp-', dir=path.parent, encoding='utf-8', delete=False) as out:
        temp = Path(out.name)
        try:
            for row in rows:
                print(json.dumps(row, ensure_ascii=False), file=out)
            out.flush()
            os.fsync(out.fileno())
            out.close()
            if path.exists():
                backup(path)
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)


class Ledger:
    def __init__(self, folder):
        root = Path(folder)
        root.mkdir(exist_ok=True, parents=True)
        self.tx, self.cat, self.bud = [root / (name + '.jsonl')
                                      for name in ('transactions', 'categories', 'budgets')]
        if not self.cat.exists():
            replace(self.cat, ({'name': n} for n in ('식비', '교통', '용돈', '기타')))
        for path in (self.tx, self.bud):
            if not path.exists():
                replace(path, [])
        self.categories = {r['name'] for r in read(self.cat)}

    def category(self, action, name):
        name = label(name)
        if action == 'add':
            if name in self.categories:
                raise ValueError("이미 등록된 이름입니다. 다른 이름을 선택하세요.")
            self.categories.add(name)
        else:
            if name not in self.categories:
                raise ValueError("category list에서 이름을 확인하세요.")
            if any(self.search(category=name)):
                raise ValueError("사용 중입니다. 거래 카테고리를 먼저 변경하세요.")
            self.categories.remove(name)
        replace(self.cat, ({'name': n} for n in sorted(self.categories)))

    def budget(self, month, amount=None):
        values = {r['month']: r['amount'] for r in read(self.bud)}
        if amount is not None:
            values[month] = amount
            replace(self.bud, ({'month': m, 'amount': a} for m, a in values.items()))
        return values.get(month)

    def search(self, start: str | None = None, end: str | None = None,
               category: str | None = None, kind: str | None = None,
               keyword: str = '', tag: str | None = None) -> Iterator[Transaction]:
        for row in read(self.tx):
            tx = Transaction(**row)
            if end and tx.date > end:
                continue
            if start and tx.date < start:
                break
            if category and tx.category != category:
                continue
            if kind and tx.type != kind:
                continue
            if tag and tag not in tx.tags:
                continue
            if keyword.casefold() in tx.memo.casefold():
                yield tx

    def get(self, identifier: str) -> Transaction:
        for tx in self.search():
            if tx.id == identifier:
                return tx
        raise ValueError("없는 ID입니다. list에서 전체 ID를 확인하세요.")

    def save(self, additions: Iterable[Transaction], remove: str | None = None) -> None:
        # 날짜와 ID 내림차순인 두 흐름을 병합한다.
        from heapq import merge
        def key(tx):
            return tx.date, tx.id

        old = (tx for tx in self.search() if tx.id != remove)
        new = sorted(additions, key=key, reverse=True)
        combined = merge(old, new, key=key, reverse=True)
        replace(self.tx, (vars(tx) for tx in combined))
