import argparse
import csv
import sys
from collections import Counter
from collections.abc import Iterator
from functools import wraps
from itertools import islice
from pathlib import Path
from .model import FIELDS, Transaction, day, month, positive
from .store import Ledger, exclusive


def option(parser, name, **kwargs):
    parser.add_argument('-' + name, '--' + name, **kwargs)


def parser():
    root = argparse.ArgumentParser(prog='python -m budget_app', description='용돈 기입장')
    option(root, 'data-dir', default='data', help='저장 폴더')
    def commands(parent, dest):
        group = parent.add_subparsers(dest=dest, required=True)
        def command(name, help_text):
            p = group.add_parser(name, help=help_text, description=help_text)
            option(p, 'data-dir', default=argparse.SUPPRESS, help='저장 폴더')
            return p
        return command

    cmd = commands(root, 'command')
    cmd('add', '질문에 답해 거래 추가')
    listing = cmd('list', '최신 거래 출력')
    option(listing, 'limit', default='10', help='기본 10건')
    search = cmd('search', '모든 조건에 맞는 거래 검색')
    option(search, 'limit', help='출력 건수')
    for name in ('category', 'type', 'keyword', 'tag'):
        option(search, name)
    edit = cmd('update', '지정한 필드만 수정')
    for name in FIELDS:
        option(edit, name)
    for p in (edit, cmd('delete', '거래 삭제')):
        option(p, 'id', required=True)
    summary = cmd('summary', '월간 수입과 지출, 지출 상위 항목')
    option(summary, 'top', default='3')
    category = commands(cmd('category', '카테고리 관리'), 'action')
    category('list', '등록 이름 조회')
    for name in ('add', 'delete'):
        option(category(name, '카테고리 추가' if name == 'add' else '카테고리 삭제'),
               'name', required=True)
    budget = commands(cmd('budget', '월 예산 관리'), 'action')
    setting = budget('set', '월 지출 예산 설정')
    option(setting, 'amount', required=True)
    for p in (setting, budget('show', '월 예산 사용률 조회'), summary):
        option(p, 'month', required=True)
    export = cmd('export', '월 또는 기간 선택 후 새 CSV 파일에 저장')
    option(export, 'month')
    for p in (export, search):
        option(p, 'from', dest='start', help='시작일 포함')
        option(p, 'to', dest='end', help='종료일 포함')
    for p in (export, cmd('import', 'CSV 거래 일괄 추가')):
        option(p, 'file', required=True)
    return root


def period(a):
    if a.start is not None:
        day(a.start)
    if a.end is not None:
        day(a.end)
    if a.start and a.end and a.start > a.end:
        raise ValueError("시작일을 종료일 이전으로 지정하세요.")


def monthly(book, a):
    m = month(a.month)
    setting = a.command == 'budget' and a.action == 'set'
    limit = book.budget(m, positive(a.amount) if setting else None)
    income = count = 0
    expenses = Counter()
    for tx in book.search(m + '-01', m + '-31'):
        count += 1
        if tx.type == 'income':
            income += tx.amount
        else:
            expenses[tx.category] += tx.amount
    spent = sum(expenses.values())
    if a.command == 'summary':
        top = positive(a.top)
        if not count:
            print('거래 없음')
        print(f'{m} 총수입 {income}원 / 총지출 {spent}원 / 잔액 {income-spent}원')
        for n, (category, value) in enumerate(expenses.most_common(top), 1):
            print(f'{n}. {category} {value}원')
    if limit is None:
        print('예산 미설정. budget set으로 등록하세요.')
    else:
        tenths = (spent * 1000 + limit // 2) // limit
        print(f'{m} 예산 {limit}원 / 사용 {spent}원 / 사용률 {tenths//10}.{tenths%10}%')
        if spent > limit:
            print(f'경고! 예산 {spent-limit}원 초과')


def transfer(book, a):
    path = Path(a.file)
    if a.command == 'import':
        batch = []
        with path.open(encoding='utf-8-sig', newline='') as source:
            reader = csv.DictReader(source, strict=True)
            if reader.fieldnames != FIELDS:
                raise ValueError('헤더를 확인하세요. ' + ','.join(FIELDS))
            for row in reader:
                try:
                    if None in row or None in row.values():
                        raise ValueError('열 6개가 필요합니다.')
                    batch.append(Transaction.create(row, book.categories))
                except ValueError as exc:
                    raise ValueError(f'CSV {reader.line_num}행 오류. {exc}') from exc
        book.save(batch)
        print(f'가져오기 {len(batch)}건')
        return
    period(a)
    if a.month is not None and a.start is None and a.end is None:
        m = month(a.month)
        a.start, a.end = m + '-01', m + '-31'
    elif a.month is not None or not (a.start and a.end):
        raise ValueError('--month 또는 --from과 --to를 함께 지정하세요.')
    count = 0
    with path.open('x', encoding='utf-8', newline='') as out:
        writer = csv.DictWriter(out, FIELDS, extrasaction='ignore')
        writer.writeheader()
        for tx in book.search(a.start, a.end):
            writer.writerow(tx.csv_row())
            count += 1
    print(f'내보내기 {count}건')


def friendly_errors(fn):
    @wraps(fn)
    def wrapped():
        try:
            fn()
            return 0
        except (ValueError, OSError, csv.Error, EOFError, TypeError, KeyError, AttributeError) as error:
            print(f'오류 | {error or "입력이 중단되었습니다."} 입력값과 파일을 확인하세요. 도움말은 -h', file=sys.stderr)
            return 1
    return wrapped


@friendly_errors
def main():
    a = parser().parse_args()
    with exclusive(a.data_dir):
        execute(a, Ledger(a.data_dir))


def validate_input(field: str, value: str, categories: set[str]) -> None:
    if field == 'date':
        day(value)
    elif field == 'amount':
        positive(value)
    elif field == 'type' and value not in ('income', 'expense'):
        raise ValueError('income 또는 expense를 선택하세요.')
    elif field == 'category' and value not in categories:
        raise ValueError('category list에서 등록된 이름을 선택하세요.')


def add_transaction(book: Ledger, args: argparse.Namespace) -> None:
    print('카테고리', ', '.join(sorted(book.categories)))
    prompts = ('날짜 YYYY-MM-DD', '유형 income/expense', '카테고리', '금액(원)', '메모(선택)', '태그(쉼표, 선택)')
    row = {}
    for field, prompt in zip(FIELDS, prompts):
        value = input(prompt + '> ')
        validate_input(field, value.strip(), book.categories)
        row[field] = value
    tx = Transaction.create(row, book.categories)
    book.save([tx])
    print('추가 ID', tx.id)


def print_transactions(rows: Iterator[Transaction], limit: str | None) -> None:
    count = 0
    for tx in islice(rows, positive(limit) if limit is not None else None):
        print(tx.id, tx.date, tx.type, tx.category, tx.amount, repr(tx.memo), ','.join(tx.tags))
        count += 1
    if not count:
        print('거래 없음')


def list_transactions(book: Ledger, args: argparse.Namespace) -> None:
    print_transactions(book.search(), args.limit)


def validate_search(args: argparse.Namespace, categories: set[str]) -> None:
    period(args)
    if args.type is not None and args.type not in ('income', 'expense'):
        raise ValueError('income 또는 expense를 선택하세요.')
    if args.category is not None and args.category not in categories:
        raise ValueError('category list에서 이름을 확인하세요.')


def search_transactions(book: Ledger, args: argparse.Namespace) -> None:
    validate_search(args, book.categories)
    rows = book.search(args.start, args.end, args.category, args.type, args.keyword or '', args.tag)
    print_transactions(rows, args.limit)


def update_transaction(book: Ledger, args: argparse.Namespace) -> None:
    old = book.get(args.id)
    fields = {k: getattr(args, k) for k in FIELDS if getattr(args, k) is not None}
    if not fields:
        raise ValueError('수정할 옵션을 지정하세요. 예: --amount 2000')
    updated = Transaction.create(old.csv_row() | fields, book.categories, old.id)
    book.save([updated], remove=old.id)
    print('수정 완료', old.id)


def delete_transaction(book: Ledger, args: argparse.Namespace) -> None:
    old = book.get(args.id)
    book.save([], remove=old.id)
    print('삭제 완료', old.id)


def manage_category(book: Ledger, args: argparse.Namespace) -> None:
    if args.action == 'list':
        print(*sorted(book.categories), sep='\n')
    else:
        book.category(args.action, args.name)
        print('카테고리 변경 완료', args.name)


HANDLERS = {
    'add': add_transaction,
    'list': list_transactions,
    'search': search_transactions,
    'update': update_transaction,
    'delete': delete_transaction,
    'category': manage_category,
    'budget': monthly,
    'summary': monthly,
    'import': transfer,
    'export': transfer,
}


def execute(a: argparse.Namespace, book: Ledger) -> None:
    handler = HANDLERS[a.command]
    handler(book, a)
