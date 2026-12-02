# Onomondo eSIM IoT API: група Download

Це третій розділ послідовного пояснення Onomondo eSIM IoT API. Перші два
розділи описують eIM та inventory eUICC. Група **Download** уперше переходить
від читання інформації до зміни стану картки: завантаження нового профілю на
eUICC.

## Що означає завантаження профілю

Download у цьому API не означає завантаження файла на VPS або модем. Це
SGP.32/SGP.22 процедура, під час якої eUICC отримує та встановлює операторський
профіль із сервера **SM-DP+**.

```text
Наш backend
    │ створює download order
    ▼
Onomondo REST API / eIM
    │ передає завдання через ESipa
    ▼
IPAe на картці
    │ виконує процедуру завантаження
    ▼
SM-DP+
    │ передає Bound Profile Package
    ▼
eUICC встановлює новий профіль
```

Після успішного download на тій самій фізичній eUICC з'являється ще один
профіль із власним ICCID, операторськими credentials, policy rules та іншими
параметрами.

EID картки при цьому не змінюється:

```text
EID   → ідентифікує фізичну eUICC
ICCID → ідентифікує встановлений профіль
```

## Що таке SM-DP+

**SM-DP+ — Subscription Manager Data Preparation Plus.** Це сервер, який
готує, захищає та видає eSIM-профіль конкретній eUICC.

Він виконує іншу роль, ніж eIM:

```text
eIM    → керує SGP.32 процедурами та eUICC
SM-DP+ → зберігає і видає операторські профілі
```

Onomondo eIM може наказати картці завантажити профіль, але сам профіль може
походити з Onomondo або іншого сумісного SM-DP+.

## Що таке activation code

Для download потрібний activation code. У типовому форматі він виглядає так:

```text
1$rsp.example.com$MATCHING-ID
```

Його складові:

```text
1               → версія/формат activation code
rsp.example.com → адреса SM-DP+
MATCHING-ID     → ідентифікатор підготовленого профілю
```

Activation code слід розглядати як секрет із правом отримати профіль, а не як
звичайний публічний ідентифікатор.

У нашій архітектурі він повинен:

- надходити лише в авторизований backend;
- зберігатися server-side;
- не передаватися пристрою через MQTT;
- не потрапляти в application logs;
- не зберігатися у відкритому JSON evidence;
- не повторюватися автоматично після невизначеної HTTP-помилки.

## Endpoint для створення download order

```http
POST /api/orders/download
```

Повна адреса:

```text
https://app.esim-iot.onomondo.com/api/orders/download
```

Тіло запиту:

```json
{
  "eidValue": "<EID>",
  "order": {
    "download": {
      "activationCode": "1$rsp.example.com$MATCHING-ID"
    }
  }
}
```

Тут:

- `eidValue` вибирає фізичну eUICC;
- `activationCode` вибирає SM-DP+ та підготовлений профіль;
- `download` визначає facility й тип процедури.

Приклад `curl`:

```bash
curl -sS -X POST \
  -H "Authorization: Bearer $KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "eidValue":"<EID>",
    "order":{
      "download":{
        "activationCode":"1$rsp.example.com$MATCHING-ID"
      }
    }
  }' \
  "$API/orders/download" |
jq
```

Цю команду не слід запускати з демонстраційним activation code. Потрібний
реальний disposable profile, наданий Onomondo або іншим SM-DP+.

## Відповідь на створення

Успішне прийняття order повертає HTTP 201:

```json
{
  "resourceId": "8a901bd9-f203-4eae-bcba-12dee32f4444",
  "lookup": "/api/orders/download/8a901bd9-f203-4eae-bcba-12dee32f4444"
}
```

Це означає лише:

```text
Onomondo прийняв і зберіг order
```

Це ще не означає:

- що картка забрала order;
- що SM-DP+ доступний;
- що activation code правильний;
- що профіль завантажено;
- що профіль установлено;
- що профіль увімкнено.

`resourceId` потрібно зберегти до будь-якого повторного HTTP-запиту. Якщо POST
пройшов на сервері, але клієнт не отримав відповідь, безпечна автоматична
повторна відправка не гарантована документацією.

## Асинхронний lifecycle

Download виконується як асинхронний order:

```text
POST → new → work → done
```

### `new`

Order збережено, але IPAe ще його не забрав. eIM не може довільно «pushнути»
команду в модем. Картка має підключитися й перевірити наявність роботи.

У наших read-only тестах pickup займав від кількох секунд приблизно до 15
хвилин. Для download слід очікувати таку саму асинхронну модель, але сама
процедура після pickup може тривати довше.

### `work`

Order прив'язаний до активної device/eIM процедури. У цей момент IPAe та eUICC
можуть взаємодіяти з eIM і SM-DP+.

Поява у `work` не означає, що профіль уже встановлено.

### `done`

Процедура завершилася. `done` не означає успіх — потрібно обов'язково перевірити
`outcome`.

### `absent`

Order із таким `resourceId` не знайдено для організації. Причини можуть бути:

- неправильний UUID;
- order належить іншій організації;
- completed order уже видалено;
- запис більше не доступний за політикою retention.

API повертає для цього HTTP 200 та `status: absent`, а не HTTP 404.

## Polling download order

```http
GET /api/orders/download/{resourceId}
```

Приклад:

```bash
curl -sS \
  -H "Authorization: Bearer $KEY" \
  "$API/orders/download/$ORDER_ID" |
jq
```

Рекомендований інтервал polling:

```text
10–15 секунд
```

При HTTP 429 потрібно використовувати `Retry-After`, а не продовжувати tight
loop.

## Успішний результат

Документована успішна відповідь має такий зміст:

```json
{
  "status": "done",
  "timestamp": "2026-06-20T11:07:38.998Z",
  "resource": {
    "eidValue": "<EID>",
    "order": {
      "download": {
        "activationCode": "<redacted>"
      }
    }
  },
  "outcome": [
    {
      "profileInstallationResult": {
        "finalResult": "successResult",
        "iccid": "8944478600003770170"
      }
    }
  ],
  "debuginfo": null
}
```

Критична перевірка:

```text
status = done
profileInstallationResult.finalResult = successResult
iccid присутній і валідний
```

Повернений ICCID потрібно зберегти. Саме він використовується наступними PSMO:

- `listProfileInfo` для перевірки;
- `getRAT` для policy rules;
- `enable`;
- `disable`;
- `delete`;
- fallback operations.

За OpenAPI ICCID повертається у звичайному друкованому decimal order, а не у
nibble-swapped EF_ICCID представленні.

## Чому після download потрібна окрема перевірка

Навіть після `successResult` безпечний backend не повинен одразу виконувати
`enable`.

Рекомендована послідовність:

```text
1. Отримати successResult та ICCID.
2. Виконати listProfileInfo для цього ICCID.
3. Переконатися, що профіль реально присутній.
4. Прочитати його profileState і profileClass.
5. Виконати getRAT та перевірити PPR.
6. Лише після цього окремо дозволити enable.
```

Причина: результат download підтверджує завершення installation procedure, але
керування активністю профілю є окремою PSMO процедурою з окремими ризиками.

Документація не дає підстав автоматично вважати, що щойно завантажений профіль
уже активний або має робочу мережу. Реальний стан потрібно прочитати з картки.

## Інші можливі outcome

### `profileInstallationResult`

Містить:

```text
finalResult: successResult | errorResult
iccid: установлений ICCID, якщо він доступний
```

При `errorResult` не можна переходити до enable. Потрібно зберегти повний
санітизований outcome та виконати read-only reconciliation.

### `notificationResult`

OpenAPI допускає:

```text
otherSignedNotification
```

Це означає, що в межах download flow була оброблена підписана notification.
Клієнт не повинен трактувати її як еквівалент успішної установки профілю.

### `cancelSessionResult`

Документовані значення:

```text
ok
undefinedError
```

Цей outcome пов'язаний із завершенням або скасуванням download session. Навіть
`cancelSessionResult: ok` не є підтвердженням установленого профілю — потрібен
`profileInstallationResult` або подальша reconciliation через
`listProfileInfo`.

### `procedureError`

Download може завершитися з procedure error, зокрема:

- `initiateAuthenticationError`;
- `authenticateResponseError`;
- `authenticateClientError`;
- `downloadResponseError`;
- `getBoundProfilePackageError`;
- `cancelSessionResponseError`;
- `handleNotificationError`;
- `euiccSignatureInvalid`;
- `badOrder`;
- `abortedOrder`;
- `stuckOrder`;
- `noshowOrder`;
- `undefinedError`.

У такому випадку `status` однаково може бути `done`. Тому правильна логіка:

```text
done + procedureError = завершена невдала процедура
```

а не:

```text
done = профіль установлено
```

## `resource`, `timestamp` і `debuginfo`

### `resource`

Відтворює тіло створеного order. Воно корисне для audit і reconciliation, але
містить activation code. Перед логуванням його необхідно редагувати або
повністю вилучати.

### `timestamp`

ISO 8601 час останньої зміни стану order. Це не обов'язково момент створення
профілю на SM-DP+ або перша реєстрація нового профілю в мережі.

### `debuginfo`

Непрозора діагностична інформація device exchange. Її формат може змінюватися.

Практична політика:

- зберігати для support investigation;
- не будувати business logic на її внутрішньому форматі;
- не публікувати без перевірки на sensitive data.

## Список download orders

```http
GET /api/orders/download
```

Endpoint повертає не повні order objects, а сторінку `resourceId`:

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

Для отримання стану кожного order потрібний окремий lookup.

Параметри pagination:

```text
limit      — 1..100
next_page  — UUID cursor із попередньої сторінки
```

## Видалення download order

```http
DELETE /api/orders/download/{resourceId}
```

Документовані відповіді:

```json
{"status":"deleted"}
```

або:

```json
{"status":"absent"}
```

Видалення order — не те саме, що видалення встановленого профілю:

```text
DELETE /orders/download/{id} → видаляє API/eIM order record
PSMO delete                → видаляє профіль з eUICC
```

Ми перевірили deletion semantics на completed read-only order:

```text
deleted → lookup absent → repeated delete absent
```

DELETE completed download order не є частиною profile lifecycle і не потрібний
для звільнення профілю. DELETE у станах `new`/`work` ми не використовуємо. За
уточненням Onomondo, DELETE безпечно скасовує `new`, але під час `work` зміна
може вже відбутися, а результат буде втрачено. Наша політика:

```text
видаляти лише після done, перевірки outcome та локального архівування результату
```

## HTTP-відповіді

### HTTP 201

Order створено. Це не підтвердження завантаження профілю.

### HTTP 400

Невалідний request body, наприклад відсутній `activationCode`. Ми перевірили,
що такий malformed request відхиляється до створення order.

### HTTP 401

API key відсутній або неправильний.

### HTTP 403

API key не є organization-owned. Tenant-scoped order endpoints потребують key,
який належить активній організації.

### HTTP 404

EID не закріплений за організацією. Ми перевірили цей захист на read-only PSMO
request із невідомим EID.

### HTTP 429

Перевищено спільний rate limit організації. Потрібно виконати backoff відповідно
до `Retry-After`.

## Основні ризики download

### Повторне використання activation code

Onomondo підтвердив, і ми перевірили фізично: activation code можна повторно
використати після того, як профіль видалено з eUICC та відв'язано від EID.
Кілька orders можуть бути створені, але SM-DP+ блокує duplicate download, а
eUICC відхиляє ICCID, який уже встановлений. Після неясного результату спочатку
потрібно виконати `listProfileInfo`: ICCID присутній — download завершено;
відсутній — дозволений повтор із тим самим кодом. Автоматичний blind retry без
reconciliation все одно заборонений.

### Частково завершена установка

За уточненням Onomondo, failed load не залишає частково встановлений профіль:
eUICC його прибирає. Якщо результат неясний, джерелом істини залишається
`listProfileInfo`, а за потреби — EDR та Onomondo support data.

### Недостатньо пам'яті

eUICC має обмежену пам'ять. OpenAPI показує errorResult, але не описує в цьому
контракті окремий preflight endpoint для гарантованої перевірки доступного
місця.

### Невідомі policy rules

Новий профіль може містити PPR, які забороняють disable або delete. Їх потрібно
читати через `getRAT` до enable та до планування rollback/recovery.

### Втрата connectivity після enable

Download сам по собі не повинен автоматично означати безпечне перемикання.
Ризик з'являється на наступному кроці — enable. Саме тому download і enable
мають бути двома окремими керованими операціями.

## Безпечна модель у нашому backend

Пристрій не повинен сам надсилати activation code в Onomondo.

Рекомендована модель:

```text
1. Авторизований оператор додає activation code у backend.
2. Backend перевіряє, що EID належить дозволеному device.
3. Backend перевіряє, що для EID немає state-changing operation.
4. Activation code шифрується або зберігається як короткоживучий secret.
5. Backend створює рівно один download order.
6. resourceId негайно зберігається у PostgreSQL.
7. Worker pollить той самий resourceId без повторного POST.
8. Після done backend перевіряє outcome.
9. Activation code вилучається із logs та API responses.
10. Backend виконує listProfileInfo і getRAT.
11. Enable потребує окремого рішення та окремої авторизації.
```

Device-facing MQTT/API може повідомляти лише безпечний нормалізований стан:

```text
queued
in_progress
installed
failed
```

Він не повинен передавати:

- activation code;
- Onomondo API key;
- raw `debuginfo`;
- довільне тіло PSMO або APDU;
- необмежену команду download для будь-якого EID.

## Що ми вже перевірили

Для Download facility ми перевірили:

- доступність `GET /api/orders/download`;
- правильний pagination envelope;
- реальні download orders для трьох disposable test profiles;
- `profileInstallationResult.finalResult=successResult` і повернений ICCID;
- повторне завантаження тим самим activation code після delete/unbind;
- щонайменше чотири одночасно встановлені профілі на одній eUICC;
- HTTP 400 для request без activation code;
- authentication і organization-scoping поведінку на спільних API paths;
- загальний lifecycle, polling, `absent`, retention та completed-order deletion
  на read-only facilities;
- роботу фізичної IPAe/eUICC та асинхронного order delivery.

Повний lifecycle `download → verify → enable(rollback=true) → rollback →
delete → download again` виконано на disposable profile. Baseline Onomondo
profile залишився enabled. Абсолютну місткість eUICC не визначено: вона залежить
від розмірів профілів і доступної пам'яті.

Після реєстрації test profiles у Connectivity Management Platform усі три
профілі також були по черзі успішно enabled, зареєструвалися в мережі й
відновили packet data; потім baseline profile було успішно ввімкнено назад.

## Що ще не визначено

- точна місткість eUICC для профілів різного розміру;
- повний mapping outcome для expired/invalid activation code, memory shortage
  та несумісного profile package;
- поведінка interrupted download на кожній можливій межі протоколу.

## Перевірений state-changing flow

Саме цей порядок використано для disposable profiles:

```text
1. Взяти одну фізично доступну тестову eUICC.
2. Зберегти baseline listProfileInfo, getRAT, EDR і counter_value.
3. Переконатися, що модем online і доступний локально.
4. Використати disposable activation code.
5. Створити один download order.
6. Pollити тільки його resourceId.
7. Перевірити profileInstallationResult.
8. Повторити listProfileInfo за поверненим ICCID.
9. Прочитати getRAT нового профілю.
10. Не виконувати enable автоматично.
11. Порівняти inventory та зберегти evidence.
12. Enable виконувати окремим тестом із rollback=true та recovery plan.
```

## Короткий підсумок

Download facility відповідає на питання:

> Як наказати конкретній eUICC отримати й установити новий операторський профіль
> із SM-DP+ та як відстежити результат цієї асинхронної процедури?

Це перша state-changing група API. Вона встановлює профіль, але не повинна
автоматично ототожнюватися з його безпечним увімкненням. Наступна група — PSMO —
працює зі станом уже встановлених профілів і містить як безпечні read-only, так
і потенційно небезпечні операції.

## Практичний локальний скрипт

Усі чотири HTTP-операції Download facility реалізовані одним скриптом:

```text
onomondo-api/scripts/download.sh
```

Безпечні режими:

```bash
onomondo-api/run.sh download list \
  --base-url https://app.esim-iot.onomondo.com/api \
  --api-key-file .local/sgp32-live/onomondo_api_key \
  --limit 20

onomondo-api/run.sh download lookup \
  --base-url https://app.esim-iot.onomondo.com/api \
  --api-key-file .local/sgp32-live/onomondo_api_key \
  --resource-id <UUID>
```

`list` підтримує `--limit` і `--next-page`. `lookup` не змінює order або
картку, але його відповідь може повторювати activation code всередині
`resource`, тому log такого запиту потрібно захищати.

State-changing create реалізований і перевірений із disposable activation code.
Запускати його слід лише з recovery plan:

```bash
onomondo-api/run.sh download create \
  --base-url https://app.esim-iot.onomondo.com/api \
  --api-key-file .local/sgp32-live/onomondo_api_key \
  --eid <EID> \
  --activation-code-file /path/to/activation_code
```

Для короткого ручного тесту також існує `--activation-code <CODE>`, але він
залишає secret у shell history та process arguments. Файл є кращим варіантом.

DELETE видаляє лише order record, а не встановлений профіль. Команда
реалізована, але має виконуватися лише після `done`, перевірки `outcome` та
збереження evidence:

```bash
# onomondo-api/run.sh download delete \
#   --base-url https://app.esim-iot.onomondo.com/api \
#   --api-key-file .local/sgp32-live/onomondo_api_key \
#   --resource-id <COMPLETED_ORDER_UUID>
```
