# 나만의 용돈 기입장 · 코디세이 2-1

Python 3.10 이상, 표준 라이브러리 전용 CLI. AI(Codex)가 구현과 테스트 작성을 지원했습니다.
저장소 루트에서 실행하세요. 외부 전송 기능은 없습니다.

## 첫 실행

budget_app 폴더가 보이는 위치에서 실행합니다. Windows에서 python이 없다면 py -3으로 바꿉니다.

```sh
python -m budget_app -h
python -m budget_app add
```

질문 순서대로 2024-02-29, expense, 식비, 3500, 가상 간식, 연습,간식을 입력하세요.
마지막 두 항목은 각각 한 줄이며 Enter로 생략할 수 있습니다. 출력된 ID를 복사하세요.

```sh
python -m budget_app list
python -m budget_app search --from 2024-02-01 --to 2024-02-29 --category 식비 --type expense --keyword 간식 --tag 연습
python -m budget_app budget set --month 2024-02 --amount 3000
python -m budget_app budget show --month 2024-02
python -m budget_app summary --month 2024-02 --top 3
```

시연 순서는 추가 후 프로세스 종료 → 목록에서 ID 확인 → 검색 → 예산과 월 요약 → 날짜 수정 후 정렬 확인 → 삭제입니다.
테스트는 `python -m unittest -v`로 실행합니다. 매번 임시 폴더를 사용합니다.

## 명령 참고

모든 명령 뒤에 -h 또는 --help를 붙일 수 있습니다. 모든 긴 옵션은 -limit과 --limit처럼 두 표기를 지원합니다.
저장 위치는 현재 폴더의 data이며 `python -m budget_app -data-dir demo list`로 분리할 수 있습니다.
정상 종료 0, 데이터·파일 오류 1, 인수 사용 오류 2입니다. 오류는 표준 오류로 출력합니다.

| 명령 | 동작 |
|---|---|
| add | 등록된 카테고리, 실제 날짜 YYYY-MM-DD, income 또는 expense, 양의 정수 원을 검사합니다. |
| list [--limit 10] | 거래일 최신순으로 기본 10건을 봅니다. |
| search | 위 예시의 조건을 각각 생략할 수 있습니다. 날짜 양끝 포함, 메모 부분 일치(대소문자 무시), 태그 정확 일치, 조건은 AND입니다. --limit 생략 시 전체 일치를 출력합니다. |
| update --id ID --amount 2000 | ID를 실제 값으로 바꿉니다. --date, --type, --category, --amount, --memo, --tags 중 하나 이상을 지정합니다. 빈 문자열로 메모와 태그를 지울 수 있습니다. |
| delete --id ID | 해당 거래를 즉시 삭제합니다. 없는 ID는 오류입니다. |
| category list / category add --name 도서 / category delete --name 도서 | 처음에 식비·교통·용돈·기타를 만듭니다. 같은 이름의 중복 등록과 사용 중인 이름 삭제를 막습니다. |
| summary --month 2024-02 [--top 3] | 총수입, 총지출, 월 잔액, 지출 상위 N개를 표시합니다. 거래가 없으면 0원으로 표시합니다. |
| budget set --month 2024-02 --amount 3000 / budget show --month 2024-02 | 월 지출 한도 설정·교체 및 조회. 지출÷예산을 백분율로 표시하고 초과액을 경고합니다. |

## CSV 교환

```sh
python -m budget_app import --file examples/fake.csv
python -m budget_app export --month 2024-02 --file feb.csv
python -m budget_app export --from 2024-02-01 --to 2024-02-29 --file period.csv
```

UTF-8 헤더 순서는 `date,type,category,amount,memo,tags`입니다. 메모나 태그가 없어도 빈 열을 유지합니다.
태그 여러 개는 한 칸에 "연습,간식"처럼 따옴표로 묶습니다. CSV는 ID를 포함하지 않습니다.
가져오기는 전 행 검증 후 새 ID로 추가하므로 같은 파일을 다시 가져오면 거래도 늘어납니다.
내보내기는 월 또는 시작일과 종료일 한 쌍만 허용하며 기존 파일을 덮어쓰지 않습니다. 각각 처리 건수를 출력합니다.

## 코드 따라가기

1. budget_app/__main__.py가 cli.main을 실행합니다. @friendly_errors 데코레이터는 오류 안내와 종료 코드 처리를 공유합니다.
2. model.py의 Transaction은 거래 한 건을 표현하는 dataclass입니다. create에서 추가·수정·가져오기에 같은 규칙을 적용합니다.
3. store.py의 Ledger는 UTF-8 JSONL 파일을 관리합니다. 한 줄에 JSON 객체 하나입니다.
   transactions.jsonl은 id(UUID4 hex), date, type, category, amount(정수), memo, tags(문자열 배열)를 저장합니다.
   categories.jsonl은 name, budgets.jsonl은 month와 amount를 저장합니다.
4. 거래일 내림차순, 같은 날은 ID 내림차순으로 저장합니다. 기존 거래를 한 줄씩 읽어 새 거래와 병합하고 수정 시 같은 ID의 기존 행을 제외한 뒤 재삽입합니다. 같은 폴더의 임시 파일을 완성한 뒤 교체합니다. 그래서 조회할 때 다시 정렬할 필요가 없습니다. list와 search는 Ledger.search가 yield로 넘기는 거래를 islice로 필요한 만큼만 소비합니다. 조건이 드물면 끝까지 읽을 수 있지만 거래 전체를 메모리에 담지 않습니다.

한 번에 한 프로세스가 쓰는 개인용 설계입니다. 쓰기는 거래 수에 비례하며 CSV 가져오기는 새 묶음을 메모리에 보관합니다. 동시 쓰기 잠금과 자동 백업은 제공하지 않습니다. 실제 개인정보는 연습용 파일에 넣지 마세요.
