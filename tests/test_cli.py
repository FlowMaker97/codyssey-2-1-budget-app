import csv
import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory


class CLI(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.tx = self.root / 'transactions.jsonl'

    def call(self, args, data='', fail=False):
        result = subprocess.run([sys.executable, '-m', 'budget_app', '-data-dir',
                                 str(self.root), *args.split()], input=data,
                                capture_output=True, text=True, timeout=8)
        self.assertNotIn('Traceback', result.stderr)
        self.assertEqual(result.returncode != 0, fail, result.stderr)
        if fail:
            self.assertTrue(result.stderr)
        return result.stdout

    def add(self, date='2024-02-29', amount=3500, fail=False):
        out = self.call('add', f'{date}\nexpense\n식비\n{amount}\n가상 간식\n연습,간식\n', fail)
        return out.split()[-1]

    def test_help(self):
        for name in ['', 'add', 'update', 'list', 'search', 'delete', 'summary',
                     'category', 'category add', 'category delete', 'category list',
                     'budget', 'budget set', 'budget show', 'import', 'export']:
            self.assertIn('usage:', self.call(name + ' --help'))

    def test_validation(self):
        key = self.add()
        self.assertIn(key, self.call('list'))
        self.add('2025-02-29', fail=True)
        self.add(amount=0, fail=True)
        self.call(f'update -id {key} -category 미등록', fail=True)
        self.assertEqual(len(self.tx.read_text().splitlines()), 1)
        self.assertEqual(json.loads(self.tx.read_text())['amount'], 3500)

    def test_crud(self):
        key = self.add('2024-01-01')
        other = self.add()
        self.call(f'update --id {key} --date 2024-03-01')
        self.assertTrue(self.call('list -limit 1').startswith(key))
        query = 'search -from 2024-02-01 --to 2024-02-29 -type expense -category 식비 -keyword 가상 -tag 연습'
        self.assertTrue(self.call(query).startswith(other))
        self.assertNotIn(key, self.call(query))
        self.call('category delete --name 식비', fail=True)
        self.call('category add -name 도서')
        self.assertIn('도서', self.call('category list'))
        self.call('category delete -name 도서')
        self.call(f'delete --id {key}')
        self.call(f'delete --id {key}', fail=True)
        self.call(f'update --id {key} --amount 10', fail=True)

    def test_month(self):
        self.add()
        self.call('add', '2024-02-01\nincome\n용돈\n5000\n\n\n')
        self.assertIn('거래 없음', self.call('summary --month 2024-03'))
        self.call('budget set --month 2024-02 --amount 2000')
        self.assertIn('175.0%', self.call('budget show -month 2024-02'))
        out = self.call('summary --month 2024-02 --top 1')
        for part in ['총수입 5000원', '총지출 3500원', '잔액 1500원', '1. 식비', '초과']:
            self.assertIn(part, out)

    def test_csv(self):
        self.assertIn('1건', self.call('import --file examples/fake.csv'))
        path = self.root / 'out.csv'
        self.call(f'export --file {path}', fail=True)
        self.assertIn('1건', self.call(f'export --file {path} --month 2024-02'))
        with path.open(encoding='utf-8') as source:
            self.assertEqual(next(csv.DictReader(source))['tags'], '연습,간식')
        self.call(f'export -file {path}.csv -from 2024-01-01 -to 2024-03-01')
        with path.open('a', encoding='utf-8') as out:
            out.write('2024-02-30,expense,식비,1,,\n')
        self.call(f'import -file {path}', fail=True)
        self.assertEqual(len(self.tx.read_text().splitlines()), 1)

    def test_stream(self):
        self.call('list')
        one = Path('examples/fake.csv').read_text(encoding='utf-8').splitlines()
        path = self.root / 'batch.csv'
        path.write_text('\n'.join(one + one[1:] * 10), encoding='utf-8')
        self.call(f'import -file {path}')
        with self.tx.open('a') as out:
            out.write('broken\n')
        rows = self.call('list').splitlines()
        self.assertEqual(len(rows), 10)
        self.assertEqual(rows, sorted(rows, reverse=True))
        self.assertEqual(len(self.call('search --limit 1').splitlines()), 1)
        self.call('list --limit 12', fail=True)
