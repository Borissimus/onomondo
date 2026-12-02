# Onomondo eSIM IoT API: група Operations

Це восьмий розділ послідовного пояснення Onomondo eSIM IoT API. Попередні
розділи описують окремі facilities: Download, PSMO, eCO, EDR та eUICC config.
Група **Operations** дає спільний operational view поверх orders усіх
facilities.

Вона містить два endpoints:

```http
GET /api/rest
GET /api/work
```

Назва `/rest` тут не означає «весь REST API». Це конкретний endpoint зі
зведеним списком збережених orders.

## Загальна роль Operations

Facility endpoints відповідають на питання:

```text
Які PSMO orders існують?
Які EDR orders існують?
Які eCO orders існують?
```

Operations endpoints відповідають:

```text
/rest → які orders організації існують у всіх facilities?
/work → які orders зараз прив'язані до активного device exchange?
```

```text
facility list → один тип orders
/rest         → спільний журнал усіх типів
/work         → короткочасна активна робота
```

## Важлива термінологія

Не слід плутати:

- REST як архітектурний стиль API;
- endpoint `/api/rest`;
- order resource;
- work item;
- наш власний VPS REST API.

У цьому документі `/rest` завжди означає саме Onomondo endpoint:

```text
https://app.esim-iot.onomondo.com/api/rest
```

## Endpoint `/rest`

```http
GET /api/rest
```

Повертає orders організації з усіх facilities:

- `download`;
- `psmo`;
- `eco`;
- `edr`;
- `euicc`.

На відміну від `GET /api/orders/{facility}`, який повертає лише resource IDs,
`/rest` показує збережені columns кожного order.

## Приклад `/rest`

```bash
curl -sS \
  -H "Authorization: Bearer $KEY" \
  "$API/rest?limit=20" |
jq
```

Узагальнена відповідь:

```json
{
  "data": [
    {
      "resource_id": "8a901bd9-f203-4eae-bcba-12dee32f4444",
      "facility": "psmo",
      "eid_value": "<EID>",
      "order": {
        "psmo": [
          {"listProfileInfo": {}}
        ]
      },
      "status": "done",
      "outcome": [
        {
          "listProfileInfoResult": {
            "finalResult": "successResult",
            "profileInfoList": []
          }
        }
      ],
      "debuginfo": null,
      "created_at": "2026-10-08T10:00:00Z",
      "updated_at": "2026-10-08T10:05:00Z"
    }
  ],
  "pagination": {
    "has_more": false,
    "next_page": null
  }
}
```

## Поля `OrderRow`

### `resource_id`

UUID order. Це той самий ID, який повертається після POST та використовується у
facility lookup:

```text
/api/orders/{facility}/{resourceId}
```

Він є основним correlation key між:

- нашим backend operation;
- Onomondo order;
- worker logs;
- support request;
- `/rest`;
- `/work`.

### `facility`

Тип order:

```text
download
psmo
eco
edr
euicc
```

Саме facility визначає schema поля `order` та `outcome`.

### `eid_value`

Цільова eUICC. У shared logs та UI його варто маскувати, залишаючи лише
достатню кількість останніх цифр для операційної ідентифікації.

### `order`

Повне збережене тіло order у facility-specific формі.

Воно може містити sensitive data:

- activation code у Download;
- ICCID;
- eIM configuration data;
- public key material;
- association token або counter updates;
- default SM-DP+ address.

Тому `/rest` не можна без redaction проксувати в device API або загальний UI.

### `status`

Stored status:

```text
new
work
done
```

`absent` тут не зберігається. Це synthetic lookup result, коли конкретний order
не знайдено.

### `outcome`

Facility-specific результати після виконання.

`done` не достатньо — потрібно декодувати outcome відповідно до `facility` та
початкового `order`.

Наприклад:

```text
psmo/listProfileInfo → listProfileInfoResult
psmo/getRAT          → getRATResult
eco/listEim          → listEimResult
edr                  → euiccDataResult
download             → profileInstallationResult
euicc config         → euiccUpdateResult
```

### `debuginfo`

Непрозорий diagnostic artifact. Його формат не є частиною стабільного API
contract і може змінюватися.

Правила:

- зберігати лише в restricted diagnostics;
- не використовувати як business-state parser;
- не показувати пристрою;
- перевіряти на sensitive identifiers;
- передавати Onomondo support разом із resourceId за потреби.

### `created_at`

Час створення order на сервері.

### `updated_at`

Час останнього оновлення stored row, наприклад переходу status або запису
outcome.

Це не обов'язково точний час кожного protocol round trip.

## Tenant scoping `/rest`

Order видимий лише якщо:

1. Цільова eUICC зараз призначена організації.
2. Order був створений у межах відповідного assignment.

Це важливіше за просту фільтрацію EID. Зміна assignment може впливати на
видимість історичних rows.

API key іншої організації не повинен бачити наші orders.

## Для чого використовувати `/rest`

### Reconciliation

Якщо наш worker перезапустився або локальний стан неповний, `/rest` допомагає
зіставити відомі resource IDs зі stored upstream state.

### Audit

Можна отримати хронологію orders незалежно від facility.

### Inventory consistency

Можна перевірити, що facility lists і загальний view містять ті самі orders.

### Monitoring

Можна рахувати:

- кількість `new`;
- кількість `work`;
- кількість `done`;
- distribution за facility;
- старі `new` або `work`;
- terminal errors після безпечної normalization.

### Support investigation

За resourceId, EID та timestamp Onomondo може знайти internal procedure details.

## Чого `/rest` не гарантує

`/rest` не є:

- webhook;
- event stream;
- immutable audit ledger;
- гарантією вічного retention;
- заміною facility-specific lookup;
- підтвердженням success лише через `status=done`;
- способом cancel order;
- способом retry order.

Для authoritative interpretation конкретного order слід знати його facility,
request shape і exact outcome.

## Endpoint `/work`

```http
GET /api/work
```

Повертає orders, які зараз прив'язані до device connection.

Work item з'являється між моментом pickup карткою та завершенням procedure.

```text
order status=new  → зазвичай ще немає `/work` item
order status=work → має бути active `/work` item
order status=done → `/work` item зникає
```

Вікно може бути дуже коротким, тому polling раз на 10 секунд іноді його не
помітить.

## Приклад `/work`

```bash
curl -sS \
  -H "Authorization: Bearer $KEY" \
  "$API/work?limit=20" |
jq
```

Узагальнена відповідь:

```json
{
  "data": [
    {
      "id": "<WORK UUID>",
      "pid": "<OPAQUE EIM PROCESS ID>",
      "resource_id": "<ORDER UUID>",
      "transaction_id": "<ESIPA TRANSACTION ID>",
      "eid_value": "<EID>",
      "order": {
        "psmo": [
          {"listProfileInfo": {}}
        ]
      },
      "state": {},
      "created_at": "2026-10-08T10:05:00Z",
      "updated_at": "2026-10-08T10:05:01Z"
    }
  ],
  "pagination": {
    "has_more": false,
    "next_page": null
  }
}
```

## Поля `WorkRow`

### `id`

Внутрішній UUID work item. Це не resourceId order. Він також використовується
як pagination cursor у `/work`.

### `pid`

Opaque identifier виду `<eim instance>/<process>` для active device
connection.

Він корисний Onomondo для diagnostics, але наш backend не повинен парсити його
внутрішню структуру або використовувати як стабільний device ID.

### `resource_id`

ID order, для якого виконується робота. Це головний correlation key із `/rest`
і facility lookup.

### `transaction_id`

ESipa transaction ID після початку protocol exchange. Може бути `null`, якщо
exchange ще не дійшов до етапу створення transaction.

Його варто зберігати для support diagnostics, але не використовувати замість
resourceId у нашій domain model.

### `eid_value`

eUICC, яка виконує procedure.

### `order`

Order, що виконується. Як і в `/rest`, може містити sensitive parameters.

### `state`

Internal procedure state між ESipa round trips.

OpenAPI прямо визначає його як opaque й не включає shape у стабільний contract.

Backend не повинен:

- залежати від внутрішніх keys;
- редагувати state;
- відтворювати його у власному protocol engine;
- показувати device user;
- вважати конкретну форму стабільною між beta releases.

### `created_at` і `updated_at`

Час створення й останньої зміни work item.

Вони корисні для оцінки, як довго procedure перебуває у `work`.

## Для чого використовувати `/work`

### Виявлення stuck work

Якщо item довго не зникає, procedure могла зависнути або чекати protocol round
trip.

### Спостереження concurrency

Можна перевірити, скільки одночасних work items існує для одного EID.

У наших bounded concurrency tests для одного EID одночасно спостерігався лише
один item.

### Support correlation

Корисні поля:

```text
resource_id
transaction_id
pid
eid_value
created_at
updated_at
```

### Operational metrics

Можна вимірювати:

- active work count;
- work age;
- work за facility;
- work за EID;
- pickup latency;
- procedure duration.

## Чого `/work` не слід робити

`/work` не повинен бути primary source of truth для completed operations.

Причини:

- item короткочасний;
- може зникнути між двома poll cycles;
- порожній `/work` не означає, що черга `new` порожня;
- зникнення item саме по собі не доводить success;
- final result знаходиться у facility lookup або `/rest` outcome.

Правильна модель:

```text
/work      → live diagnostic view
lookup     → authoritative order status/outcome
our DB     → application workflow state та audit
```

## Перевірена concurrency behaviour

Ми створили дві read-only PSMO orders для одного EID майже одночасно.

Спостереження:

1. Обидва POST повернули resource IDs.
2. Обидва orders спочатку були `new`.
3. У `/work` з'явився лише перший resourceId.
4. Після його завершення `/work` знову став порожнім.
5. Другий order завершився після першого.
6. Обидва outcomes були успішними.

У другій хвилі поведінка повторилася.

Це свідчить про serialized processing для однієї eUICC в нашому deployment,
але не є формальною гарантією atomicity або взаємодії різних facilities.

## Pickup latency і work duration

Два різні інтервали:

```text
pickup latency  = created_at order → перехід new/work
work duration   = поява work item → terminal result
```

У наших тестах:

- pickup іноді займав секунди;
- іноді приблизно 6 хвилин;
- іноді приблизно 15 хвилин;
- сам work interval часто був коротким.

Це пояснює, чому order довго залишається `new`, а потім швидко переходить у
`done`.

Довгий `new` не є stuck work, тому що IPAe ще не забрав order. Довгий `work`
має інше operational значення й потребує окремої escalation policy.

## Пагінація

Обидва endpoints використовують keyset pagination:

```text
limit      — 1..100
next_page  — UUID cursor
```

Приклад:

```bash
curl -sS \
  -H "Authorization: Bearer $KEY" \
  "$API/rest?limit=1" |
jq
```

Наступна сторінка:

```bash
curl -sS \
  -H "Authorization: Bearer $KEY" \
  "$API/rest?limit=1&next_page=<CURSOR>" |
jq
```

Cursor — ID останнього row, а не offset або page number.

API IDs є UUIDv7, тому порядок oldest-first, але клієнт не повинен декодувати
timestamp із cursor. Гарантується ordering, а не public timestamp semantics UUID.

## Наші pagination tests

Ми пройшли з `limit=1`:

- `/api/euicc`;
- `/api/rest`;
- `/api/work`;
- усі `/api/orders/{facility}`.

На момент expanded contract test:

```text
/api/euicc: 5 pages, 5 rows
/api/orders/download: 1 page, 0 rows
/api/orders/eco: 1 page, 1 row
/api/orders/edr: 1 page, 1 row
/api/orders/euicc: 1 page, 0 rows
/api/orders/psmo: 10 pages, 10 rows
/api/rest: 12 pages, 12 rows
/api/work: 1 page, 0 rows
```

Не було duplicate IDs, repeated cursors або pagination loops.

Counts змінюються після створення чи видалення orders, тому це test snapshot, а
не постійно очікувана кількість.

## Consistency між views

Для кожного order можна перевірити:

```text
facility list містить resourceId
/rest містить row із правильним facility
facility lookup повертає той самий request/status/outcome
/work тимчасово містить resourceId під час active procedure
```

Після completed-order DELETE:

```text
facility lookup → absent
order зникає з facility list
order зникає з /rest
/work не змінюється, бо procedure вже завершена
```

Ми перевірили completed deletion і повторний `absent` result.

## Retention

Ми спостерігали completed order, доступний більше 24 годин із тим самим
terminal timestamp і структурою outcome.

Водночас існує розбіжність документації:

- ранній beta guide говорив про periodic sweep completed orders;
- API 2.0.0 говорить, що completed orders не reaped автоматично від імені
  caller і cleanup є відповідальністю API user.

Поки Onomondo не підтвердить current policy, наш backend повинен:

- архівувати terminal result одразу;
- не вважати upstream API довічним audit storage;
- не залежати від того, що result завжди залишиться;
- очищати лише archived `done` orders;
- не видаляти `new` або `work`.

## Tenant scoping та assignment

`/rest` і `/work` повертають лише rows організації.

За OpenAPI scoping враховує не тільки current EID ownership, а й assignment, у
межах якого order був створений або picked up.

Практичний наслідок: перед передачею eUICC іншій організації потрібно локально
архівувати потрібну історію. Не можна вважати, що старі rows залишаться видимими
після reassignment.

## HTTP-відповіді

### HTTP 200

Успішна paginated response.

### HTTP 400

Invalid `limit` або `next_page`.

Ми перевірили:

- `limit=0`;
- `limit=101`;
- non-integer limit;
- malformed UUID cursor.

Усі повернули HTTP 400.

### HTTP 401

API key відсутній або неправильний.

### HTTP 403

Key не є organization-owned.

### HTTP 429

Organization-wide rate limit. Потрібно використовувати `Retry-After`.

Ми навмисно не провокували 429, щоб не погіршити роботу інших keys.

## Безпечне логування

Operations views агрегують найбільшу кількість potentially sensitive data.

Не можна бездумно логувати повні rows, оскільки `order` або `outcome` можуть
містити:

- activation code;
- full EID і ICCID;
- certificates;
- eIM configuration data;
- deviceInfo;
- association token;
- public keys;
- infrastructure addresses;
- debuginfo.

Рекомендований operational log:

```json
{
  "resourceId": "<UUID>",
  "facility": "psmo",
  "eid": "***876379",
  "status": "done",
  "outcomeType": "listProfileInfoResult",
  "success": true,
  "createdAt": "<timestamp>",
  "updatedAt": "<timestamp>"
}
```

Raw upstream payload потрібно зберігати окремо, encrypted і з обмеженим
retention/access.

## Monitoring model для нашого VPS

Наш worker повинен pollити конкретні resource IDs, а не сканувати `/rest` як
основний scheduler.

```text
POST accepted
→ resourceId записаний у PostgreSQL
→ worker pollить facility lookup
→ /work використовується для diagnostics
→ /rest використовується для reconciliation та audit
```

### Метрики

Корисні metrics:

- `orders_created_total{facility}`;
- `orders_completed_total{facility,result}`;
- `order_pickup_latency_seconds`;
- `order_work_duration_seconds`;
- `orders_new_age_seconds`;
- `orders_work_age_seconds`;
- `procedure_errors_total{error}`;
- `upstream_rate_limits_total`;
- `reconciliation_mismatches_total`.

### Alerts

Доцільні alerts:

- order у `new` довше очікуваного check-in window;
- order у `work` довше procedure deadline;
- `procedureError`;
- `euiccSignatureInvalid`;
- counter mismatch;
- unknown resourceId для активної локальної operation;
- `/rest` не містить expected order;
- один EID має кілька state-changing operations;
- різке зростання 401, 403 або 429.

## Reconciliation після worker restart

Безпечний flow:

```text
1. Worker читає незавершені local operations із PostgreSQL.
2. Для operations із resourceId виконує тільки GET lookup.
3. Не повторює POST.
4. Якщо lookup=done — валідовує outcome.
5. Якщо lookup=new/work — продовжує polling.
6. Якщо lookup=absent — позначає reconciliation_required.
7. /rest використовується як додаткова cross-check view.
```

Ми перевірили локальне припинення poller і resume з тим самим resourceId без
створення duplicate upstream order.

Повний restart VPS worker/container є окремим integration test нашої системи,
але upstream API semantics для такого resume вже підтверджено.

## Чого не слід автоматизувати через `/rest`

Не слід:

- повторювати всі `new` orders;
- вважати всі `done` успішними;
- видаляти всі старі rows без архівування;
- retry state-changing request, якщо outcome неясний;
- будувати device identity з `pid`;
- декодувати opaque `state`;
- пересилати raw rows у MQTT;
- використовувати `/work` disappearance як success signal.

## Що ми реально протестували

Перевірено:

- `/api/rest`;
- `/api/work`;
- усі facility lists;
- pagination envelopes;
- multi-page traversal з `limit=1` і `limit=2`;
- відсутність duplicate IDs;
- malformed cursor rejection;
- invalid limits;
- correlation resourceId/facility/status;
- live appearance й disappearance work item;
- bounded concurrent PSMO observation;
- completed order retention понад 24 години;
- completed-order DELETE;
- `absent` після DELETE;
- зміна counts після cleanup та нових orders;
- polling resume без duplicate POST.

Не тестувалися навмисно:

- примусове створення stuck `work`;
- DELETE для `new` або `work`;
- rate-limit exhaustion;
- reassignment eUICC між організаціями;
- змішана concurrency state-changing facilities;
- скасування active procedure, бо cancellation endpoint не документований.

## Питання до Onomondo

1. Який гарантований retention для `/rest` rows?
2. Чи periodic sweep із раннього guide ще існує?
3. Як scoping поводиться після eUICC reassignment?
4. Який recommended maximum age для `new`?
5. Який recommended maximum age для `work`?
6. Чи per-EID serialization є гарантованою поведінкою?
7. Чи `/work` може містити більше одного item для одного EID?
8. Чи `state`, `pid` або `transaction_id` слід включати в support reports?
9. Чи є cancellation mechanism для `new` або `work`?
10. Чи DELETE active order скасовує procedure або лише видаляє row?
11. Чи planned webhooks/event stream?
12. Чи є endpoint для lookup за client idempotency key?
13. Чи можна отримати proactive rate-limit budget без провокування 429?
14. Чи існує server-side audit після того, як tenant бачить `absent`?

## Короткий підсумок

Operations group відповідає на два питання:

> Які orders нашої організації збережені в усіх facilities?

і:

> Які з них прямо зараз виконуються через активну device/eIM procedure?

`/rest` потрібний для inventory, audit і reconciliation. `/work` — для
короткочасної live diagnostics. Жоден із них не замінює facility-specific
outcome validation або нашу власну durable database.

Цим розділом завершено огляд основних груп Onomondo eSIM IoT API 2.0.0:

1. eIM;
2. eUICCs;
3. Download;
4. PSMO;
5. eCO;
6. EDR;
7. eUICC config;
8. Operations.
