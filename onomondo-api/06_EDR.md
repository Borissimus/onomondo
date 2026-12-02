# Onomondo eSIM IoT API: група EDR

Це шостий розділ послідовного пояснення Onomondo eSIM IoT API. Попередні групи
описували inventory, профілі та eIM configuration. **EDR** читає технічні дані
самої eUICC: capabilities, certificates, addresses, association metadata та
інші об'єкти, визначені SGP.32.

EDR є read-only операцією щодо профілів і конфігурації картки, але її результат
може містити чутливі ідентифікаційні та сертифікатні дані. Тому «read-only» не
означає «можна безпечно публікувати все отримане».

## Що таке EDR

**EDR — eUICC Data Request.** Це SGP.32 процедура запиту вибраних data objects
без зміни їхнього значення. OpenAPI посилається на GSMA SGP.32 section
2.11.1.2.

```text
listProfileInfo → які профілі встановлені
getRAT          → які policy rules діють
listEim         → яким eIM довіряє картка
EDR             → які технічні дані й capabilities має сама eUICC
```

## Endpoint для створення EDR order

```http
POST /api/orders/edr
```

Тіло запиту:

```json
{
  "eidValue": "<EID>",
  "order": {
    "edr": {
      "tagList": "80BF20BF228384A5A688A9BF2B"
    }
  }
}
```

На відміну від PSMO та eCO, поле `edr` не є масивом. Один EDR order містить
один `tagList`.

## Що таке `tagList`

`tagList` — конкатенація BER-TLV tags, що позначають потрібні eUICC data
objects. Документований приклад:

```text
80BF20BF228384A5A688A9BF2B
```

Це один uppercase hexadecimal рядок, а не JSON-масив або список із комами.

```text
правильно:   80BF20BF228384A5A688A9BF2B
неправильно: ["80", "BF20"]
неправильно: 80,BF20
неправильно: ZZ01
```

REST schema перевіряє синтаксис hex, але семантичну правильність комбінації
tags визначає eUICC procedure.

Backend повинен використовувати allowlisted named presets, а не дозволяти
device або звичайному користувачу передавати довільний hex:

```text
standard_euicc_diagnostics → 80BF20BF228384A5A688A9BF2B
```

Неправильний або надмірний список може повернути `incorrectTagList`, запросити
зайві sensitive data або створити завеликий result.

## Відповідь на створення

HTTP 201:

```json
{
  "resourceId": "8a901bd9-f203-4eae-bcba-12dee32f4444",
  "lookup": "/api/orders/edr/8a901bd9-f203-4eae-bcba-12dee32f4444"
}
```

Це означає лише, що order збережено. Дані eUICC ще не отримані.

## Асинхронний lifecycle і polling

```text
new → work → done
```

Також lookup може повернути `absent`.

- `new` — order очікує IPAe check-in;
- `work` — eUICC Data Request виконується;
- `done` — procedure завершена, потрібно перевірити outcome;
- `absent` — order невідомий або видалений.

EDR потребує реальної участі картки. Він не читає копію даних із dashboard або
локальної бази.

```http
GET /api/orders/edr/{resourceId}
```

```bash
curl -sS \
  -H "Authorization: Bearer $KEY" \
  "$API/orders/edr/$ORDER_ID" |
jq
```

Polling interval — 10–15 секунд із backoff за `Retry-After`.

## Успішний outcome

```json
{
  "status": "done",
  "outcome": [
    {
      "euiccDataResult": {
        "edrResult": "ok",
        "euiccData": {
          "defaultSmdpAddress": "rsp.example.com",
          "associationToken": 1,
          "euiccInfo1": "<ASN.1 HEX>",
          "euiccInfo2": "<ASN.1 HEX>"
        }
      }
    }
  ]
}
```

Критична перевірка:

```text
status = done
euiccDataResult.edrResult = ok
euiccData має очікувану форму
```

Наявність `done` без `edrResult=ok` не є успішним EDR.

## Можливі `edrResult`

OpenAPI визначає:

```text
ok
incorrectTagList
euiccCiPKIdNotFound
undefinedError
```

### `ok`

Запит оброблено, а `euiccData` містить повернуті objects. Не всі поля повинні
бути присутні: склад залежить від `tagList`, capabilities та конфігурації
конкретної eUICC.

### `incorrectTagList`

Картка або procedure не прийняла список tags. Це semantic protocol error, який
може виникнути навіть після успішної REST regex validation.

Правильна реакція:

- не повторювати request автоматично;
- перевірити preset і версію специфікації;
- не перебирати випадкові tags;
- передати resourceId та sanitized outcome Onomondo support.

### `euiccCiPKIdNotFound`

Не знайдено потрібний eUICC Certificate Issuer Public Key identifier. Це
trust/certificate проблема, а не відсутність мобільного сигналу. Перезапуск
модема не є достатнім recovery plan.

### `undefinedError`

Неспецифічна помилка. Потрібно зберегти resourceId, timestamp, outcome та
debuginfo і виконати support escalation.

## Поля `euiccData`

OpenAPI описує:

- `defaultSmdpAddress`;
- `euiccInfo1`;
- `euiccInfo2`;
- `rootSmdsAddress`;
- `associationToken`;
- `eumCertificate`;
- `euiccCertificate`;
- `ipaCapabilities`;
- `deviceInfo`;
- `notificationsList`.

Поле повертається лише тоді, коли воно запитане, підтримується та доступне в
конкретній procedure.

## `defaultSmdpAddress`

Default SM-DP+ address, збережена на eUICC. Вона може використовуватися для
майбутніх profile download procedures.

EDR лише читає значення. PSMO `setDefaultDpAddress` його змінює і є окремою
state-changing операцією.

Практичне застосування:

- read-before-write baseline;
- діагностика download routing;
- перевірка після дозволеної зміни;
- recovery documentation.

## `euiccInfo1` та `euiccInfo2`

Це ASN.1 encoded структури, визначені SGP.22/SGP.32. Вони описують параметри,
версії, algorithms і capabilities eUICC, потрібні remote provisioning
procedures.

REST API повертає їх як hex strings:

```text
ASN.1 bytes → hexadecimal JSON string
```

Backend не повинен інтерпретувати їх через довільні offsets або substring.
Потрібний version-aware ASN.1 decoder із відповідною schema.

Безпечна політика:

- зберігати як opaque protocol artifact;
- декодувати стандартною schema;
- не будувати business logic на випадковому hex fragment;
- не публікувати без redaction review.

## `rootSmdsAddress`

Root SM-DS address.

**SM-DS — Subscription Manager Discovery Service.** Це discovery-компонент,
який допомагає знаходити profile-related events або відповідний subscription
manager.

```text
eIM    → керування IoT eUICC
SM-DP+ → підготовка та видача профілю
SM-DS  → discovery service
```

## `associationToken`

Association token, пов'язаний із eIM/eUICC relationship.

EDR читає token із картки, тоді як `/api/euicc` показує server-side master-data
value. Порівняння може бути корисним для діагностики розсинхронізації.

Token не є application password і не повинен передаватися device user.

## `eumCertificate`

ASN.1 encoded certificate виробника eUICC.

```text
Root CI → EUM certificate → eUICC certificate
```

Сертифікат публічний у криптографічному сенсі, але може містити стабільні
ідентифікатори та виробничу інформацію. Його не потрібно публікувати у
загальних logs.

## `euiccCertificate`

Сертифікат конкретної eUICC. Він використовується для криптографічної
ідентифікації картки й є стабільним device artifact.

Наша політика:

- зберігати лише в restricted diagnostic storage;
- не відправляти через MQTT;
- не повертати звичайному UI;
- у shared evidence записувати факт наявності та довжину.

## `ipaCapabilities`

ASN.1 encoded capabilities IPA. Поле корисне для feature negotiation,
сумісності firmware та пояснення unsupported commands.

Це не capabilities радіомодема. LTE bands, Cat-1, LTE-M або NB-IoT потрібно
читати через modem specification та AT-команди.

## `deviceInfo`

ASN.1 encoded device information у контексті SGP.32. Його не слід
ототожнювати з:

- Linux host inventory;
- GPS position;
- modem radio diagnostics;
- application telemetry.

Це protocol-defined structure, яку формує IPA/device side.

## `notificationsList`

ASN.1 encoded список eUICC notifications. Notification тут — protocol object,
а не webhook для нашого backend.

Onomondo API beta не надає зовнішніх completion webhooks, тому service
продовжує polling незалежно від наявності цього поля.

## Чутливість EDR-результату

EDR не змінює картку, але може повернути:

- стабільні identifiers;
- certificates;
- association token;
- device information;
- infrastructure addresses;
- capabilities та notification state.

```text
read-only ≠ public
```

У shared logs варто зберігати:

- resourceId;
- masked EID;
- status і `edrResult`;
- список назв полів;
- довжини opaque values;
- timestamp;
- факт наявності debuginfo.

Не варто відкрито логувати raw certificates, `deviceInfo`,
`notificationsList`, association token або повний debuginfo без security
review.

## Що ми отримали у live-тесті

Документований tag list успішно повернув такі field names:

```text
associationToken
deviceInfo
euiccCertificate
euiccInfo1
euiccInfo2
eumCertificate
rootSmdsAddress
```

Ми зафіксували:

- `edrResult=ok`;
- назви полів;
- довжини значень;
- terminal status і resourceId;
- відсутність profile-state change.

Raw values не були внесені до repository evidence.

У конкретному result не було `defaultSmdpAddress`, `ipaCapabilities` та
`notificationsList`. Це не доводить відсутність підтримки: причиною може бути
tag selection, optional-field behaviour або device configuration.

## Counter observation

Після успішного EDR API-visible `counter_value` не змінився, тоді як успішні
PSMO та `listEim` eCO у нашій серії збільшували його.

```text
EDR success → видимого counter increment не було
```

Це implementation observation, а не invariant без підтвердження Onomondo.

## `procedureError`

EDR outcome може замість `euiccDataResult` містити `procedureError`, зокрема:

- `badEdr`;
- `badOrder`;
- `abortedOrder`;
- `stuckOrder`;
- `noshowOrder`;
- `euiccSignatureInvalid`;
- `undefinedError`.

```text
status=done + edrResult=ok → validated success
status=done + procedureError → terminal failure
```

## Result-size ризик

Запит великої кількості ASN.1 objects збільшує protocol package та API
response. Практична політика:

- використовувати мінімальний preset;
- не запитувати всі tags без причини;
- установити backend response-size limit;
- не пересилати raw result у MQTT;
- зберігати великі artifacts окремо від operational database.

## Список EDR orders

```http
GET /api/orders/edr
```

Повертає keyset-paginated список `resourceId`. Для повного результату потрібний
окремий lookup.

Ми перевірили facility listing, pagination envelope і correlation із `/rest`.

## Видалення EDR order record

```http
DELETE /api/orders/edr/{resourceId}
```

Це видаляє лише order record. Воно не видаляє certificates, capabilities або
інші дані з eUICC.

```text
done → validated outcome → restricted archive → optional DELETE
```

Загальні completed-order deletion semantics перевірені на PSMO order, але
конкретний live EDR order ми не видаляли.

## HTTP-відповіді

### HTTP 201

EDR order прийнятий, але дані ще не отримані.

### HTTP 400

Невалідний body або відсутній `tagList`. Missing tag list у нашому тесті був
відхилений до створення order.

### HTTP 401

API key відсутній або неправильний.

### HTTP 403

Key не є organization-owned.

### HTTP 404

EID не закріплений за організацією.

### HTTP 429

Перевищено organization-wide rate limit. Потрібно використати `Retry-After`.

## Що ми реально протестували

На фізичній eUICC перевірено:

- створення EDR order;
- документований `tagList`;
- `new → work → done`;
- `euiccDataResult.edrResult=ok`;
- наявність очікуваних field names;
- sanitization без raw certificate disclosure;
- facility listing та `/rest` correlation;
- pagination;
- missing tag-list rejection;
- profile state persistence;
- counter observation.

Не тестувалися:

- syntactically valid, але неправильний tag list;
- `incorrectTagList` live outcome;
- `euiccCiPKIdNotFound`;
- максимальний result size;
- усі можливі комбінації tags;
- повне ASN.1 decoding кожного поля.

Ми не провокуємо protocol errors без окремої діагностичної потреби.

## Безпечна модель backend API

Device-facing API повинен надавати named operation:

```text
request_euicc_diagnostics
```

а не:

```text
send_arbitrary_edr_tag_list
```

Backend flow:

```text
1. Перевірити device-to-EID mapping.
2. Вибрати allowlisted tag preset.
3. Створити один EDR order.
4. Зберегти resourceId.
5. Pollити без повторного POST.
6. Вимагати edrResult=ok.
7. Розділити safe summary та restricted raw artifact.
8. Повернути пристрою лише мінімальний нормалізований результат.
```

Приклад safe summary:

```json
{
  "status": "succeeded",
  "returnedFields": [
    "euiccInfo1",
    "euiccInfo2",
    "euiccCertificate"
  ],
  "certificatePresent": true,
  "rawValuesIncluded": false
}
```

## Використання для діагностики

EDR корисний для:

- первинної інвентаризації eUICC;
- перевірки certificate material;
- діагностики trust failure;
- визначення IPA/eUICC capabilities;
- read-before-write для default SM-DP+;
- порівняння association token із eIM master data;
- збору evidence для Onomondo support;
- перевірки після firmware або eIM migration.

EDR не замінює AT-команди радіомодема, network logs, profile inventory,
`getRAT`, GPS diagnostics або application telemetry.

## Питання, що залишаються

1. Яка точна таблиця BER-TLV tag → `euiccData` field для API 2.0.0?
2. Які tags гарантовано read-only у всіх supported eUICC?
3. Чому preset не повернув `ipaCapabilities` і `notificationsList`?
4. Чи відсутнє поле означає unsupported, empty, not requested або redacted?
5. Який максимальний EDR result size?
6. Чи є рекомендовані presets для inventory, certificates, capabilities і
   notifications?
7. Які raw EDR fields Onomondo вважає sensitive?
8. Чи token з EDR має завжди дорівнювати `/api/euicc` master-data value?
9. Чи EDR формально не змінює `counter_value`?
10. Який recovery flow для `euiccCiPKIdNotFound`?

## Короткий підсумок

EDR відповідає на питання:

> Які технічні data objects, capabilities, addresses і certificates може
> повідомити конкретна eUICC?

Операція read-only і вже успішно перевірена нами. Її основний ризик — не зміна
картки, а витік стабільних identifiers та certificate/device artifacts.
Production implementation має поєднувати allowlisted tags, строгий outcome
validation і розділення safe summary від restricted raw data.

Наступна група — eUICC config — змінює master data eIM для конкретної картки й
не потребує device interaction. Попри швидке виконання, вона є однією з
найнебезпечніших через counters, association token та signature keys.
