# Onomondo eSIM IoT API: група eCO

Це п'ятий розділ послідовного пояснення Onomondo eSIM IoT API. Попередня група
PSMO керує профілями. Група **eCO** керує іншим рівнем — конфігурацією систем
eIM, яким довіряє eUICC.

Це одна з найбільш recovery-sensitive частин SGP.32. Неправильна операція може
не просто вимкнути мобільний профіль, а позбавити поточний Onomondo eIM права
керувати карткою.

## Що таке eCO

**eCO — eIM Configuration Operation.** Це операція, яка читає або змінює список
eIM, сконфігурованих на eUICC.

Через eCO можна:

- прочитати список eIM;
- додати новий eIM;
- оновити конфігурацію eIM;
- видалити eIM.

Спрощена модель:

```text
операторський профіль → визначає доступ до мобільної мережі
eIM configuration    → визначає, хто має право керувати eUICC через SGP.32
```

PSMO працює з профілями. eCO працює з control plane довірою.

## Навіщо eUICC знати eIM

eUICC не повинна приймати керуючі пакети від довільного сервера. Вона зберігає
конфігурацію дозволених eIM та використовує її для:

- ідентифікації eIM;
- перевірки підписаних пакетів;
- вибору ESipa endpoint;
- association token;
- counter та replay protection;
- криптографічного trust chain.

```text
невідомий сервер → eUICC не повинна довіряти командам
налаштований eIM → може виконувати дозволені SGP.32 процедури
```

Поставлені Onomondo картки вже містять IPAe, спрямований на Onomondo eIM. Для
першого використання виконувати `addEim` не потрібно.

## Endpoint для створення eCO order

```http
POST /api/orders/eco
```

Загальна форма:

```json
{
  "eidValue": "<EID>",
  "order": {
    "eco": [
      {"<operation>": {}}
    ]
  }
}
```

Як і PSMO, eCO приймає масив із однієї або кількох операцій. Вони мають
виконуватися у заданому порядку, а `outcome` містить відповідні результати.

## Відповідь на створення

HTTP 201:

```json
{
  "resourceId": "8a901bd9-f203-4eae-bcba-12dee32f4444",
  "lookup": "/api/orders/eco/8a901bd9-f203-4eae-bcba-12dee32f4444"
}
```

Це підтверджує лише створення order, а не зміну eIM configuration на картці.

## Асинхронний lifecycle

```text
new → work → done
```

Значення:

- `new` — eCO очікує IPAe check-in;
- `work` — eIM configuration procedure виконується;
- `done` — процедура завершилася, потрібно перевірити `outcome`;
- `absent` — order невідомий або вже видалений.

Навіть `listEim` потребує фізичної взаємодії з карткою. Це не читання серверної
таблиці Onomondo, а SGP.32 запит до eUICC.

## Polling

```http
GET /api/orders/eco/{resourceId}
```

Приклад:

```bash
curl -sS \
  -H "Authorization: Bearer $KEY" \
  "$API/orders/eco/$ORDER_ID" |
jq
```

Рекомендовано pollити раз на 10–15 секунд і поважати `Retry-After`.

## Операція `listEim`

### Призначення

Read-only операція, яка читає список eIM, відомих eUICC.

```json
{
  "eidValue": "<EID>",
  "order": {
    "eco": [
      {"listEim": {}}
    ]
  }
}
```

### Результат

```json
{
  "listEimResult": {
    "finalResult": "successResult",
    "eimIdList": [
      {
        "eimId": "<EIM ID>",
        "eimIdType": "eimIdTypeFqdn"
      }
    ]
  }
}
```

Документовані типи eIM ID:

```text
eimIdTypeOid
eimIdTypeFqdn
eimIdTypeProprietary
```

### `eimId`

Ідентифікує конкретну систему eIM. Він використовується операцією `deleteEim`
і входить у eIM configuration data.

### `eimIdType`

Пояснює формат `eimId`:

- OID;
- FQDN;
- proprietary identifier.

У нашому live result Onomondo eIM був присутній, але `eimIdType` не мав явного
значення. Це може бути особливістю beta response або optional encoding, тому ми
просимо Onomondo уточнити семантику `null`/відсутнього поля.

## Що ми перевірили через `listEim`

На фізичній eUICC підтверджено:

- eCO order пройшов `new → work → done`;
- `listEimResult.finalResult=successResult`;
- eUICC містить сконфігурований Onomondo eIM;
- profile state не змінився;
- API-visible eUICC counter збільшився на один;
- результат був доступний через lookup та operational views.

Це доводить, що supplied IPAe/eUICC не просто має hardcoded network endpoint,
а коректно бере участь у документованій eCO procedure.

## Операція `addEim`

### Запит

```json
{
  "addEim": {
    "eimConfigurationData": "<ASN.1 HEX>"
  }
}
```

`eimConfigurationData` береться з інформації цільового eIM. Для поточного
Onomondo deployment воно доступне через:

```http
GET /api/eim
```

Це не hostname у звичайному текстовому полі, а DER/ASN.1 структура, закодована
hex-рядком.

### Приклад із документації

```json
{
  "eidValue": "<EID>",
  "order": {
    "eco": [
      {
        "addEim": {
          "eimConfigurationData": "3017800465494D32810F3132372E302E302E34323A39303030"
        }
      }
    ]
  }
}
```

Цей hex є лише прикладом формату. Його не можна використовувати як реальну
конфігурацію без перевірки.

### Результат `addEim`

```json
{
  "addEimResult": {
    "addEimResultCode": "ok",
    "associationToken": 2
  }
}
```

Документовані result codes:

```text
ok
insufficientMemory
ciPKUnknown
invalidAssociationToken
counterValueOutOfRange
commandError
undefinedError
malformedResult
```

### `associationToken`

Результат може повернути association token нової асоціації eUICC ↔ eIM.

Це не password і не API key. Це протокольний ідентифікатор зв'язку між
конкретною eUICC та eIM configuration.

Backend повинен зберігати token лише як protocol metadata й не дозволяти
пристрою довільно його змінювати.

### Ризики `addEim`

- додавання недовіреного eIM розширює control-plane trust;
- неправильний endpoint може бути недоступним;
- невідомий CI public key дає `ciPKUnknown`;
- неправильний counter або association token порушує процедуру;
- обмежена пам'ять eUICC може дати `insufficientMemory`;
- доданий eIM може отримати потенційно небезпечні права керування.

Ми `addEim` не виконували.

## Операція `updateEim`

### Запит

```json
{
  "updateEim": {
    "eimConfigurationData": "<ASN.1 HEX>"
  }
}
```

Вона оновлює конфігурацію вже відомого eIM.

Документовані результати:

```text
ok
eimNotFound
ciPKUnknown
counterValueOutOfRange
commandError
undefinedError
```

### Що може змінюватися

ASN.1 структура може містити або впливати на:

- eIM identifier;
- ESipa address/endpoint;
- сертифікати й trust parameters;
- association information;
- counter-related configuration;
- інші SGP.32 параметри eIM.

Точний набір полів залежить від `EimConfigurationData`, а не від окремих JSON
полів REST API.

### Ризики `updateEim`

Якщо оновити поточний Onomondo eIM неправильними даними, IPAe може більше не
знайти або не довіряти серверу. Наступна remote recovery команда тоді не дійде
до картки.

До виконання потрібні:

- read-before-write baseline через `listEim`;
- валідована ASN.1 configuration;
- підтвердження identity цільового eIM;
- recovery path;
- фізичний доступ до тестової картки;
- розуміння rollback semantics.

Ми `updateEim` не виконували.

## Операція `deleteEim`

### Запит

```json
{
  "deleteEim": {
    "eimId": "<EIM ID>"
  }
}
```

Документовані результати:

```text
ok
eimNotFound
lastEimDeleted
commandError
undefinedError
```

### `lastEimDeleted`

Це окремий результат для ситуації, пов'язаної з останнім eIM. Але сама назва
не пояснює, чи:

- видалення було заблоковано;
- останній eIM уже видалений;
- eUICC залишилася без eIM;
- потрібна локальна recovery procedure.

До прямого підтвердження Onomondo не можна вважати цей код гарантованим
запобіжником.

### Чому `deleteEim` найбільш небезпечний

Якщо видалити Onomondo eIM, через який картка зараз отримує orders:

```text
REST API може продовжувати приймати order
але eUICC більше не довірятиме або не знаходитиме цей eIM
```

Це control-plane lockout. На відміну від невдалого профілю, інший мобільний
зв'язок сам по собі не відновить довіру до eIM.

Ми `deleteEim` не виконували й не плануємо виконувати без disposable eIM
configuration та підтвердженого recovery process.

## ASN.1 та hex encoding

`eimConfigurationData` має pattern:

```text
^[0-9A-F]+$
```

Тобто API очікує uppercase hexadecimal ASN.1 bytes.

Це важливо:

```text
JSON string ≠ людське ім'я сервера
JSON string = serialized protocol structure
```

Клієнт не повинен:

- редагувати hex вручну;
- будувати ASN.1 конкатенацією рядків;
- приймати довільний hex від device MQTT;
- використовувати `eimConfigurationData` з іншого environment;
- припускати, що production і staging мають однакові certificates/counters.

Безпечне джерело configuration data — автентифікований endpoint самого eIM або
підтверджений Onomondo artifact.

## Кілька eCO в одному order

API дозволяє масив, наприклад:

```json
{
  "eco": [
    {"addEim": {"eimConfigurationData": "<HEX>"}},
    {"deleteEim": {"eimId": "<OLD EIM>"}}
  ]
}
```

Такий migration order виглядає зручним, але документація не заявляє, що масив
є атомарною транзакцією.

Можливий сценарій:

```text
addEim succeeded
deleteEim failed
```

або гірший порядок:

```text
delete old eIM succeeded
add/update new eIM failed
```

Тому до уточнення atomicity та rollback кожна state-changing eCO повинна бути
окремим контрольованим кроком із `listEim` між кроками.

## `processingTerminated`

eCO outcome може містити:

```text
resultSizeOverflow
unknownOrDamagedCommand
interruption
undefinedError
```

Це terminal failure package processing. Якщо order містив кілька eCO, попередні
команди могли вже змінити картку. Потрібен `listEim` reconciliation, а не
автоматичний повтор усього масиву.

## `procedureError`

Для eCO можливі спільні procedure errors, зокрема:

- `badEco`;
- `badOrder`;
- `abortedOrder`;
- `stuckOrder`;
- `noshowOrder`;
- `euiccSignatureInvalid`;
- `undefinedError`.

`status=done` із `procedureError` означає завершену невдалу procedure.

Automatic retry особливо небезпечний для eCO, тому що невідомо, чи картка вже
застосувала частину configuration до втрати response.

## Counter behaviour

Після успішного `listEim` API-visible `counter_value` нашої eUICC збільшився на
один.

Це узгоджується з підписаною eCO package procedure. Але формальне правило для:

- успішної state-changing eCO;
- error result;
- interrupted multi-operation order;
- повторного package;

потребує підтвердження Onomondo.

Counter не можна виправляти довільною зміною `/orders/euicc counterValue`, якщо
eCO завершилася неоднозначно.

## Список eCO orders

```http
GET /api/orders/eco
```

Повертає keyset-paginated список `resourceId`:

```json
{
  "data": [
    "2100f52e-83e1-4fed-9d30-f309daf3391a"
  ],
  "pagination": {
    "has_more": false,
    "next_page": null
  }
}
```

Ми перевірили endpoint і cursor traversal. Для повної інформації потрібен
lookup конкретного order.

## Видалення eCO order record

```http
DELETE /api/orders/eco/{resourceId}
```

Це видаляє API/eIM order record, а не eIM configuration з картки.

Не плутати:

```text
DELETE /orders/eco/{resourceId} → видалити запис order
eCO deleteEim                  → змінити eUICC trust configuration
```

Наша policy така сама, як для інших facilities:

- спочатку `done`;
- потім перевірка outcome;
- локальне архівування;
- лише після цього optional DELETE order record.

## HTTP-відповіді

### HTTP 201

Order створено, але ще не виконано.

### HTTP 400

Невалідне тіло, порожній eCO array або malformed configuration. Ми перевірили,
що порожній array відхиляється до створення order.

### HTTP 401

API key відсутній або неправильний.

### HTTP 403

Key не є organization-owned.

### HTTP 404

EID не закріплений за організацією.

### HTTP 429

Перевищено organization-wide rate limit. Потрібно використати `Retry-After`.

## Що ми реально протестували

На фізичній eUICC виконано:

- `listEim`;
- повний create/poll/outcome flow;
- `successResult` validation;
- наявність Onomondo eIM;
- counter progression;
- facility listing;
- `/rest` і `/work` integration;
- pagination;
- absent-order semantics;
- malformed empty-array rejection;
- збереження активного профілю та connectivity після read-only procedure.

Не виконувалися:

- `addEim`;
- `updateEim`;
- `deleteEim`.

Причина — можливість втратити довіру або маршрут до поточного Onomondo eIM.

## Безпечна модель backend API

Device-facing API не повинен дозволяти:

```text
arbitrary eimConfigurationData
arbitrary eimId deletion
raw eCO JSON
```

Допустимий read-only command:

```text
refresh_eim_inventory
```

State-changing eCO мають бути доступні лише адміністративному control plane з:

- окремою сильною authorization;
- change ticket/reason;
- approval щонайменше двох сторін для production fleet;
- allowlist цільового eIM;
- cryptographic fingerprint verification;
- per-EID lock;
- baseline `listEim`;
- recovery artifact;
- фізично доступною canary eUICC;
- post-change `listEim`;
- забороною automatic retry;
- audit log без raw private material.

Onomondo API key сам по собі не повинен бути достатнім UI-рішенням для
`deleteEim`.

## Можливий безпечний migration flow

Лише після документації та recovery validation:

```text
1. Вибрати фізично доступну disposable/canary eUICC.
2. Виконати listEim і зберегти baseline.
3. Отримати автентичну configuration нового eIM.
4. Перевірити eIM ID, endpoint, certificate chain і environment.
5. Виконати addEim як окремий order.
6. Перевірити addEimResult та associationToken.
7. Виконати listEim через старий eIM.
8. Довести, що новий eIM реально може керувати карткою.
9. Перевірити profile inventory і connectivity з обох recovery paths.
10. Не видаляти старий eIM до окремого approval.
11. Видалення старого eIM тестувати лише після доведеного rollback path.
```

Наявність нового eIM у `listEim` ще не доводить, що він правильно налаштований,
має актуальні counters і може виконати end-to-end procedure.

## Питання до Onomondo перед state-changing eCO

1. Чи можна видалити поточний Onomondo eIM?
2. Чи `lastEimDeleted` блокує видалення останнього eIM або лише повідомляє про
   вже виконану зміну?
3. Чи є automatic rollback для неправильного `eimConfigurationData`?
4. Як синхронізуються association token і counter під час add/update?
5. Чи можна відновити preconfigured Onomondo eIM адміністративно?
6. Чи існує factory/local recovery через ES10b?
7. Чи multi-operation eCO atomic?
8. Як reconciliation визначає частково виконаний eCO order?
9. Що означає відсутній `eimIdType` у нашому `listEimResult`?
10. Чи є максимальна кількість eIM та preflight memory check?
11. Які certificates і CI keys потрібно перевірити до add/update?
12. Чи може новий eIM бути доданий без права видаляти старий?

Ці питання включені до локального `QUESTIONS.md`.

## Короткий підсумок

eCO відповідає на питання:

> Яким eIM довіряє eUICC і як прочитати або змінити цей список?

`listEim` є корисною read-only inventory операцією й уже перевірений нами.
`addEim`, `updateEim` та особливо `deleteEim` змінюють control-plane trust. Їхня
помилка може зробити картку недоступною для поточного Onomondo eIM навіть тоді,
коли мобільна мережа та операторський профіль продовжують працювати.

Наступна група — EDR — читає технічні дані самої eUICC, її capabilities,
сертифікати, addresses та notification state.
