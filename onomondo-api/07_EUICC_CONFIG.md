# Onomondo eSIM IoT API: група eUICC config

Це сьомий розділ послідовного пояснення Onomondo eSIM IoT API. Попередня група
EDR читає дані безпосередньо з eUICC. Група **eUICC config** змінює master data,
які eIM зберігає для конкретної картки.

Endpoint цієї групи:

```text
/api/orders/euicc
```

Назва може вводити в оману: це не звичайне віддалене налаштування фізичної
картки. За описом Onomondo операція оновлює **eIM-local eUICC configuration** і
не потребує device interaction.

## Головна відмінність від інших facilities

```text
PSMO / eCO / EDR / Download
    → order має дочекатися IPAe/eUICC
    → new → work → done

eUICC config
    → змінює master data на стороні eIM
    → device interaction не потрібна
    → new → done практично одразу
```

Швидке завершення не робить операцію безпечною. Навпаки: сервер може відразу
прийняти значення, яке більше не відповідає фізичній eUICC. Наступна справжня
SGP.32 procedure тоді може завершитися counter, token або signature error.

## Не плутати два endpoints

### Inventory

```http
GET /api/euicc
```

Read-only список eUICC та поточних master-data values.

### Configuration orders

```http
POST /api/orders/euicc
```

Змінює master data конкретної eUICC.

```text
GET /api/euicc         → прочитати
POST /api/orders/euicc → змінити server-side configuration
```

## Endpoint для створення order

```http
POST /api/orders/euicc
```

Загальна форма:

```json
{
  "eidValue": "<EID>",
  "order": {
    "euicc": [
      {"<parameter>": "<value>"}
    ]
  }
}
```

OpenAPI дозволяє змінювати:

- `counterValue`;
- `consumerEuicc`;
- `associationToken`;
- `signAlgo`;
- `signPubKey`.

Кожен елемент масиву повинен містити одну parameter update.

Приклад із документації:

```json
{
  "eidValue": "89086030202200000022000027485428",
  "order": {
    "euicc": [
      {"counterValue": 1000},
      {"consumerEuicc": false},
      {"signAlgo": "prime256v1"},
      {
        "signPubKey": "04BD2C55B28B4E801CA0B14F195788FD86C7FF49764C88A2934C69594A26FF647549F3F16060BD9C8D793D95D0126FA429C94966FE7842967263795A73C498F1DB"
      }
    ]
  }
}
```

Це лише schema example, а не рекомендовані значення для наших карток.

## Відповідь на створення

HTTP 201:

```json
{
  "resourceId": "8a901bd9-f203-4eae-bcba-12dee32f4444",
  "lookup": "/api/orders/euicc/8a901bd9-f203-4eae-bcba-12dee32f4444"
}
```

Після створення order має перейти у `done` без очікування IPAe check-in.

## Lookup

```http
GET /api/orders/euicc/{resourceId}
```

Приклад відповіді:

```json
{
  "status": "done",
  "timestamp": "2026-07-18T14:04:04.117Z",
  "resource": {
    "eidValue": "<EID>",
    "order": {
      "euicc": [
        {"counterValue": 1000},
        {"consumerEuicc": false}
      ]
    }
  },
  "outcome": [
    {"euiccUpdateResult": "ok"}
  ],
  "debuginfo": null
}
```

## Результат update

Документовані значення:

```text
ok
badParamFormat
badParam
```

### `ok`

eIM прийняв і записав master-data update.

Це не підтверджує, що значення відповідає фізичній eUICC. Device не брав участі
у procedure.

```text
euiccUpdateResult=ok
≠
наступна підписана SGP.32 процедура гарантовано працюватиме
```

### `badParamFormat`

Значення має неправильний формат. Наприклад, key material не відповідає
очікуваному hex encoding.

### `badParam`

Назва або значення параметра неприйнятні для eIM configuration.

## `counterValue`

### Що це

Counter — частина replay protection підписаних SGP.32 packages. eIM та eUICC
повинні мати узгоджене уявлення про допустимий наступний counter.

Спрощено:

```text
eIM створює новий signed package із counter N
eUICC перевіряє, що package не старий і не повторений
```

### Що ми спостерігали

API-visible `counter_value` тестової картки виріс із 9 до 17 під час
контрольованих PSMO та eCO orders.

- успішні PSMO збільшували значення один раз на order;
- `listEim` eCO збільшив його на один;
- EDR не дав видимого increment;
- PSMO з двома operations однаково дав один increment.

Це observation, а не дозвіл установлювати counter вручну.

### Чому зміна небезпечна

Якщо eIM-local counter установити:

- занадто низько — eUICC може відхиляти packages як replay;
- занадто високо — можна пропустити допустимий діапазон або отримати
  `counterValueOutOfRange`;
- у випадкове значення — eIM та eUICC можуть повністю розсинхронізуватися.

Наступні orders можуть переходити в `done`, але завершуватися signature або
counter errors.

### Безпечна політика

```text
counterValue не є звичайним editable setting
```

Його можна змінювати лише:

- за документованою recovery procedure;
- із відомим actual card-side counter;
- за участю Onomondo support;
- із повним audit trail;
- спочатку на фізично доступній canary eUICC.

## `consumerEuicc`

### Що це

Показує, чи eIM повинен працювати з consumer eUICC у режимі IoT emulation.

Наші картки мають:

```text
consumer_euicc: false
```

### Чому це не просто label

Consumer та IoT eUICC пов'язані з різними remote provisioning architectures.
Зміна flag може змінити protocol assumptions eIM щодо IPA, commands,
certificates або emulation behaviour.

Встановлення `true` не додає картці нових capabilities і не перетворює її на
consumer eSIM. Воно може лише зробити server-side модель несумісною з реальною
карткою.

### Безпечна політика

Для supplied Onomondo cards поле слід вважати immutable, доки Onomondo прямо не
вкаже інше.

## `associationToken`

### Що це

Protocol token, що ідентифікує association між eUICC та eIM.

Він може бути доступний у трьох контекстах:

- `/api/euicc` — eIM-local master data;
- EDR — значення, прочитане з eUICC;
- `addEimResult` — token створеної association.

### Чому зміна небезпечна

Якщо server-side token не збігається з card-side association:

- картка може не ідентифікувати eIM;
- signed package може бути відхилений;
- eCO/PSMO procedures можуть перестати працювати;
- remote repair через той самий eIM може бути неможливим.

### Безпечна політика

Перед будь-якою зміною потрібне підтвердження:

```text
current API value
current EDR/card value
expected eCO association result
documented recovery rule
```

Ми association token не змінювали.

## `signAlgo`

### Що це

Алгоритм перевірки підписаних eUICC package results.

Допустимі значення:

```text
prime256v1
brainpoolP256r1
```

Наш inventory показує:

```text
prime256v1
```

### Чому алгоритм не можна перемикати довільно

Алгоритм повинен відповідати:

- типу public key;
- signature encoding;
- capabilities eUICC;
- certificate/profile configuration;
- очікуванням eIM verifier.

Зміна лише рядка `signAlgo` без відповідного key migration може зробити всі
наступні results unverifiable.

## `signPubKey`

### Що це

Hex-encoded public key для перевірки eUICC package results.

Schema допускає парну кількість hex digits:

```text
^([0-9A-Fa-f]{2})*$
```

У наших `/api/euicc` records поле було порожнім.

Це не означає, що можна вставити довільний ключ. Beta deployment може
використовувати certificate-derived trust або інший configuration path.

### Основний ризик

Якщо eIM перевіряє result не тим public key:

```text
справжній result eUICC → euiccSignatureInvalid
```

Private key фізичної eUICC змінити через цей endpoint неможливо. Тому довільно
записаний public key не матиме відповідної private частини.

### Безпечна політика

`signPubKey` і `signAlgo` потрібно змінювати лише як одну узгоджену
cryptographic migration за процедурою Onomondo.

## Кілька updates в одному order

API приймає масив:

```json
{
  "euicc": [
    {"signAlgo": "prime256v1"},
    {"signPubKey": "<HEX>"}
  ]
}
```

Але OpenAPI не пояснює:

- чи updates atomic;
- чи всі параметри валідовуються до першого запису;
- чи можливий partial update;
- скільки outcome elements повертається для масиву;
- як виконати rollback.

До уточнення multi-parameter updates слід вважати potentially partial.

Небезпечно робити:

```text
counter + token + key + algorithm одним неперевіреним order
```

## Чому немає `work`

eUICC config update виконується в eIM-local storage. Тому:

- modem може бути вимкнений;
- картка може бути поза мережею;
- IPAe check-in не потрібний;
- результат з'являється швидко.

Це також означає, що `done` не є підтвердженням card-side synchronization.

Після update потрібна окрема реальна read-only SGP.32 operation. Але якщо update
був неправильним, саме ця перевірка може вже не пройти.

## Read-before-write і post-write validation

Мінімальний контрольований flow:

```text
1. GET /api/euicc і зберегти current master data.
2. EDR/listEim/getRAT для card-side baseline, де застосовно.
3. Перевірити відсутність active orders.
4. Створити рівно один approved config update.
5. Перевірити euiccUpdateResult=ok.
6. Повторити GET /api/euicc.
7. Виконати найменш ризиковий signed read-only order.
8. Переконатися, що signature/counter validation працює.
9. Зберегти evidence та recovery state.
```

Проблема: REST API не документує endpoint для автоматичного rollback master
data. Тому крок 4 не можна виконувати без точного попереднього значення та
підтвердженої recovery procedure.

## Список eUICC config orders

```http
GET /api/orders/euicc
```

Повертає keyset-paginated список `resourceId`.

У наших тестах список був порожнім, оскільки ми не виконували жодного valid
configuration update.

Ми перевірили:

- endpoint доступний;
- pagination envelope правильний;
- `limit=1` traversal працює;
- facility коректно присутня в загальній API structure.

## Lookup

```http
GET /api/orders/euicc/{resourceId}
```

Повертає status, timestamp, submitted resource, outcome і debuginfo.

Lookup невідомого UUID використовує спільну semantics:

```json
{"status":"absent"}
```

з HTTP 200.

## Видалення eUICC config order record

```http
DELETE /api/orders/euicc/{resourceId}
```

Це видаляє order record, але не відновлює попередню master-data configuration.

```text
DELETE order record ≠ rollback configuration
```

Тому order не слід видаляти до:

- архівування submitted values;
- перевірки outcome;
- перевірки current `/api/euicc`;
- успішної реальної SGP.32 procedure;
- завершення recovery window.

## HTTP-відповіді

### HTTP 201

Config order створено. Оскільки update eIM-local, він має швидко завершитися.

### HTTP 400

Невалідний body, параметр або порожній update array. Ми перевірили, що порожній
`euicc` array відхиляється до створення order.

### HTTP 401

API key відсутній або неправильний.

### HTTP 403

Key не є organization-owned.

### HTTP 404

EID не закріплений за організацією.

### HTTP 429

Перевищено organization-wide rate limit.

## Що ми реально протестували

Без зміни master data перевірено:

- `GET /api/orders/euicc`;
- pagination envelope;
- correlation із `/rest`;
- порожній facility list;
- rejection порожнього config array;
- загальні authentication, absent-order і validation semantics;
- читання current values через `GET /api/euicc`;
- counter progression через реальні read-only SGP.32 orders;
- EDR association token presence;
- signature-protected PSMO/eCO results у поточній конфігурації.

Не змінювалися:

- `counterValue`;
- `consumerEuicc`;
- `associationToken`;
- `signAlgo`;
- `signPubKey`.

Це свідома safety boundary, а не відсутність API implementation.

## Безпечна модель доступу

Ця facility не повинна бути доступна:

- device MQTT client;
- звичайному fleet operator;
- automation rule;
- bulk action без canary;
- generic JSON endpoint;
- automatic self-healing process без documented recovery.

Рекомендований рівень доступу:

```text
restricted break-glass administrative operation
```

Вимоги:

- окрема strong authentication;
- role-based permission;
- explicit EID;
- показ old/new values;
- reason і ticket;
- second-person approval;
- dry-run validation;
- encrypted audit log;
- per-EID lock;
- заборона bulk update за замовчуванням;
- Onomondo support contact для counter/key changes.

## Чого не слід робити з IoT-пристрою

Мікроконтролер або device agent не повинен отримувати можливість:

```text
set_counter
set_association_token
set_signing_key
toggle_consumer_euicc
```

Навіть якщо device має secure MQTT credential, компрометація одного пристрою не
повинна давати можливість змінити eIM master data його eUICC.

Device може лише повідомляти diagnostics, а рішення про master-data recovery
має приймати server-side administrator.

## Питання до Onomondo

Перед будь-яким valid update потрібно підтвердити:

1. Які поля tenant взагалі повинен змінювати самостійно?
2. Чи слід вважати всі п'ять полів immutable для supplied cards?
3. Як визначити правильний card-side counter?
4. Чи можна відновити counter після занадто великого значення?
5. Чи існує safe counter resynchronization procedure?
6. Чи `associationToken` з EDR має точно збігатися з master data?
7. Як відновити неправильний association token?
8. Звідки отримати правильний `signPubKey`, якщо inventory повертає порожнє
   значення?
9. Чи eIM перевіряє відповідність public key, algorithm і eUICC certificate до
   commit?
10. Чи multi-parameter update atomic?
11. Чи є history/rollback server-side master data?
12. Чи DELETE order record будь-яким чином впливає на applied configuration?
13. Який мінімальний read-only order рекомендується для post-change validation?
14. Чи support може відновити factory registration values?

Ці питання вже включені до `QUESTIONS.md`.

## Короткий підсумок

eUICC config facility відповідає на питання:

> Які server-side параметри eIM використовує для підписаного зв'язку з
> конкретною eUICC і як змінити ці параметри?

На відміну від EDR, ця група не читає фізичну картку. Вона відразу змінює
eIM-local master data. Саме тому швидке `done` не є доказом безпечної зміни.

Неправильний counter, association token, algorithm або public key може
заблокувати наступні SGP.32 procedures. У нашій архітектурі ця facility має
залишатися break-glass функцією, вимкненою до отримання recovery guidance від
Onomondo.

Наступна група — Operations (`/rest` і `/work`) — дає загальний огляд усіх
orders та активної роботи незалежно від facility.
