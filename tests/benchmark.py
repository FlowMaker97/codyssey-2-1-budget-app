"""Run from the repository root with python -m tests.benchmark."""
from tempfile import TemporaryDirectory
from time import perf_counter
import subprocess
import sys

from budget_app.store import Ledger, replace


def run():
    with TemporaryDirectory() as folder:
        book = Ledger(folder)
        replace(book.tx, (dict(id=f'{i:032x}', date='2024-02-29', type='expense',
                               category='식비', amount=100, memo='가상', tags=[])
                          for i in range(100000, 0, -1)))
        print(sys.version.split()[0], book.tx.stat().st_size, 'bytes')
        for command in ('list --limit 10', 'search --keyword 없음',
                        'update --id ' + f'{1:032x}' + ' --amount 101'):
            start = perf_counter()
            subprocess.run([sys.executable, '-m', 'budget_app', '--data-dir', folder,
                            *command.split()], stdout=subprocess.DEVNULL, check=True)
            print(command.split()[0], round(perf_counter() - start, 3), 's')


if __name__ == '__main__':
    run()
