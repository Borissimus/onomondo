# Onomondo eSIM IoT API: група PSMO

Це четвертий розділ послідовного пояснення Onomondo eSIM IoT API. Після eIM,
eUICC inventory та Download переходимо до **PSMO** — основної групи операцій
над уже встановленими профілями.

PSMO поєднує два дуже різні класи команд:

- безпечне читання стану та policy rules;
- операції, здатні змінити профіль, зв'язок або recovery path пристрою.

Тому доступ до PSMO не слід реалізовувати як довільний JSON passthrough.

## Що таке PSMO

**PSMO — Profile State Management Operation.** Це SGP.32 операція керування
профілями на eUICC.

Через PSMO можна:

- переглянути встановлені профілі;
- прочитати Profile Policy Rules;
- увімкнути профіль;
- вимкнути профіль;
- видалити профіль;
- налаштувати automatic enable;
- призначити або прибрати fallback attribute;
- установити default SM-DP+ address.

Спрощено:

```text
Download → додає новий профіль на eUICC
PSMO     → читає або змінює стан установлених профілів
```

PSMO не конфігурує APN, PDP context, LTE/GSM/NB-IoT mode або ручний вибір
PLMN. Це параметри модема, активного subscription і мобільної мережі.

## Повна карта operations та полів

| Operation | Поля запиту | Що робить | Тип |
| --- | --- | --- | --- |
| `listProfileInfo` | `searchCriteria`, `tagList` | Читає встановлені профілі | Read-only |
| `getRAT` | немає | Читає Rules Authorisation Table | Read-only |
| `enable` | `iccid`, `rollback` | Вмикає встановлений профіль | Зміна стану |
| `disable` | `iccid` | Вимикає активний профіль | Зміна стану |
| `delete` | `iccid` | Видаляє профіль з eUICC | Незворотна без нового download |
| `configureAutoEnable` | `autoEnableFlag`, `smdpOid`, `smdpAddress` | Налаштовує automatic profile enabling | Зміна конфігурації |
| `setFallbackAttribute` | `iccid` | Позначає профіль як fallback | Зміна recovery policy |
| `unsetFallbackAttribute` | немає | Прибирає fallback attribute | Зміна recovery policy |
| `setDefaultDpAddress` | `defaultDpAddress` | Задає default SM-DP+ | Зміна download configuration |

Тут `getRAT` означає **Rules Authorisation Table**, а не Radio Access
Technology. Воно не читає LTE/GSM/NB-IoT capability і не вибирає мобільного
оператора.

## Endpoint для створення PSMO order

```http
POST /api/orders/psmo
```

Загальна форма:

```json
{
  "eidValue": "<EID>",
  "order": {
    "psmo": [
      {"<operation>": {}}
    ]
  }
}
```

`eidValue` вибирає фізичну eUICC, а масив `psmo` містить одну або кілька
операцій, які картка повинна виконати послідовно.

## Кілька операцій в одному order

OpenAPI дозволяє передати кілька PSMO:

```json
{
  "eidValue": "<EID>",
  "order": {
    "psmo": [
      {"listProfileInfo": {}},
      {"getRAT": {}}
    ]
  }
}
```

Кожній операції відповідає один елемент `outcome` у тому самому порядку:

```text
psmo[0] → outcome[0]
psmo[1] → outcome[1]
```

Ми перевірили це на фізичній eUICC: `listProfileInfo` і `getRAT` в одному order
успішно повернули два результати у правильному порядку.

Для state-changing команд об'єднання кількох PSMO збільшує ризик. Наприклад:

```text
disable old profile → enable new profile
```

може залишити незрозумілий проміжний стан, якщо друга команда не виконається.
До уточнення atomicity та rollback semantics наш backend повинен дозволяти
multi-operation orders лише для явно allowlisted read-only комбінацій.

## Відповідь на створення

Успішний POST повертає HTTP 201:

```json
{
  "resourceId": "8a901bd9-f203-4eae-bcba-12dee32f4444",
  "lookup": "/api/orders/psmo/8a901bd9-f203-4eae-bcba-12dee32f4444"
}
```

Це означає, що order прийнятий сервером. Воно не підтверджує виконання жодної
PSMO.

## Polling

```http
GET /api/orders/psmo/{resourceId}
```

Lifecycle:

```text
new → work → done
```

Також lookup може повернути:

```text
absent
```

Значення:

- `new` — order у черзі, IPAe його ще не забрав;
- `work` — device procedure виконується;
- `done` — процедура завершилася, потрібно перевірити `outcome`;
- `absent` — order не існує, не належить організації або вже видалений.

Рекомендований polling interval — 10–15 секунд із дотриманням `Retry-After` при
HTTP 429.

## Спільна форма PSMO response

```json
{
  "status": "done",
  "timestamp": "2026-06-20T11:07:38.998Z",
  "resource": {
    "eidValue": "<EID>",
    "order": {
      "psmo": [
        {"listProfileInfo": {}}
      ]
    }
  },
  "outcome": [
    {
      "listProfileInfoResult": {
        "finalResult": "successResult",
        "profileInfoList": []
      }
    }
  ],
  "debuginfo": null
}
```

Перевіряти потрібно не тільки `status`, а й тип та значення кожного outcome.

## Операція `listProfileInfo`

### Призначення

Повертає інформацію про профілі, установлені на eUICC.

Найпростіший запит:

```json
{
  "eidValue": "<EID>",
  "order": {
    "psmo": [
      {"listProfileInfo": {}}
    ]
  }
}
```

Це read-only операція. Вона не змінює профілі та стала основним способом
reconciliation у наших тестах.

### Результат

```json
{
  "listProfileInfoResult": {
    "finalResult": "successResult",
    "profileInfoList": [
      {
        "iccid": "89457300000045623769",
        "isdpAid": "A0000005591010FFFFFFFF8900001200",
        "profileName": "Onomondo",
        "profileClass": "operational",
        "profileState": "enabled",
        "serviceProviderName": "Onomondo"
      }
    ]
  }
}
```

### `iccid`

Ідентифікатор конкретного профілю. API використовує звичайну друковану форму:

```text
89...
```

а не nibble-swapped EF_ICCID representation.

OpenAPI перевіряє:

- 19 або 20 decimal digits;
- telecom prefix `89`;
- Luhn check digit;
- необов'язковий filler `F` для 19-значного ICCID.

### `isdpAid`

AID профільного security domain — ISD-P. Це технічний ідентифікатор профілю
всередині eUICC.

```text
ICCID   → операторський ідентифікатор профілю
ISD-P AID → внутрішній application/security-domain identifier
```

### `profileState`

Документовані значення:

```text
enabled
disabled
```

`enabled` означає активний профіль eUICC. Це не гарантує, що модем саме зараз
зареєстрований у мережі або має working PDP context.

### `profileClass`

Документовані значення:

```text
test
provisioning
operational
```

У search criteria вони кодуються числами:

```text
0 = test
1 = provisioning
2 = operational
```

### Інші поля

- `profileNickname` — локальна зрозуміла назва профілю;
- `serviceProviderName` — назва постачальника мобільної послуги;
- `profileName` — назва профілю;
- `iconType` — формат іконки;
- `icon` — hex-encoded graphic. Для headless IoT ці два icon fields зазвичай
  не потрібні.

Клієнт повинен толерантно ставитися до відсутніх необов'язкових полів.

## Фільтри `listProfileInfo`

### За ICCID

```json
{
  "eidValue": "<EID>",
  "order": {
    "psmo": [
      {
        "listProfileInfo": {
          "searchCriteria": {
            "iccid": "89457300000045623769"
          }
        }
      }
    ]
  }
}
```

Ми перевірили:

- точний ICCID повертає очікуваний профіль;
- валідний, але відсутній ICCID повертає `successResult` і порожній список;
- malformed ICCID відхиляється HTTP 400 до створення order.

### За ISD-P AID

```json
{
  "eidValue": "<EID>",
  "order": {
    "psmo": [
      {
        "listProfileInfo": {
          "searchCriteria": {
            "isdpAid": "<UPPERCASE_HEX_AID>"
          }
        }
      }
    ]
  }
}
```

Ми перевірили точний AID установленого профілю. Malformed AID відхиляється до
створення order.

### За profile class

```json
{
  "eidValue": "<EID>",
  "order": {
    "psmo": [
      {
        "listProfileInfo": {
          "searchCriteria": {
            "profileClass": 2
          }
        }
      }
    ]
  }
}
```

Ми перевірили фільтр `operational`, який повернув enabled Onomondo profile.

### `tagList`

```json
{
  "eidValue": "<EID>",
  "order": {
    "psmo": [
      {
        "listProfileInfo": {
          "tagList": "5A9F709192"
        }
      }
    ]
  }
}
```

`tagList` — конкатенація BER-TLV tags, які потрібно включити у відповідь.

Практичний тест уточнив обмеження, якого не видно з простого переліку
properties в OpenAPI: `searchCriteria` приймає рівно один із параметрів
`isdpAid`, `iccid` або `profileClass`. Спроба передати кілька одночасно
повернула HTTP 400:

```text
order.psmo.0.listProfileInfo.searchCriteria: each search criterion carries
exactly one of: isdpAid, iccid, profileClass
```

`tagList` є окремим параметром `listProfileInfo` і може передаватися разом з
одним search criterion.

Наш тест підтвердив, що `5A9F709192` повернув скорочений набір полів:

- ICCID;
- profile name;
- profile state;
- service provider name.

ISD-P AID та profile class у скороченій відповіді були відсутні. Це доводить,
що `tagList` впливає на склад device response, а не є лише server-side
фільтром JSON.

Malformed tag list повертає HTTP 400.

## Порожній список як успішний результат

Важливий перевірений сценарій:

```json
{
  "finalResult": "successResult",
  "profileInfoList": []
}
```

Це означає:

```text
операція виконана успішно, але критерій не знайшов профілю
```

Це не те саме, що `errorResult` або `procedureError`.

## Операція `getRAT`

### Призначення

`getRAT` читає Rules Authorisation Table / Profile Policy Rules, що обмежують
операції над профілем. `RAT` тут не означає Radio Access Technology.

Запит:

```json
{
  "eidValue": "<EID>",
  "order": {
    "psmo": [
      {"getRAT": {}}
    ]
  }
}
```

Операція read-only.

### Результат

Кожен RAT entry містить:

- `pprUpdateControl`;
- `ppr1`;
- `ppr2`;
- `allowedOperators`;
- `consentRequired`.

На нашій картці отримано:

```text
pprUpdateControl: false
ppr1: true
ppr2: true
consentRequired: false
allowedOperators.mccMnc: EEEEEE
```

### `ppr1`

За описом OpenAPI:

```text
PPR1: disabling of this profile is not allowed
```

Тому `ppr1=true` потрібно трактувати як сильний сигнал, що профіль не можна
вимикати. Остаточну поведінку supplied beta profile ми просимо підтвердити в
Onomondo.

### `ppr2`

За описом OpenAPI:

```text
PPR2: deletion of this profile is not allowed
```

`ppr2=true` означає, що delete цього профілю має бути заборонений policy rules.

### `pprUpdateControl`

Визначає правила оновлення PPR через ES6. Для tenant application це передусім
read-only policy signal; змінювати PPR через наш API contract не передбачено.

### `allowedOperators`

Список дозволених операторів. Entry може містити:

- `mccMnc`;
- `gid1`;
- `gid2`.

Ми отримали `mccMnc=EEEEEE`. Точне значення цього коду — wildcard, відсутність
обмеження або інше standard encoding — потребує підтвердження Onomondo.

Це поле бере участь у profile-policy matching. Воно не є списком мереж, які
модем бачить у радіоефірі, і не дає команду зареєструватися в конкретній PLMN.

`GID1` і `GID2` — Group Identifier Level 1/2. Це додаткові групові ідентифікатори абонента всередині SIM/eSIM-профілю.

Вони допомагають розрізняти групи абонентів, які використовують той самий MCC/MNC.

```
MCC + MNC → операторська мережа
GID1      → основна група всередині цієї мережі
GID2      → додаткова підгрупа
```

## Навіщо вони потрібні

Один фізичний оператор може обслуговувати:

- власних абонентів;
- декілька MVNO;
- корпоративних клієнтів;
- різні продуктові лінійки;
- тестові або службові subscriptions.

### `consentRequired`

Позначає, чи потрібна згода end user для відповідної policy-controlled
операції.

У headless IoT-пристрої немає звичайного UI користувача. Тому
`consentRequired=true` потребував би окремого product flow або означав би, що
операцію не можна автоматизувати.

## Операція `enable`

Повне тіло POST-запиту:

```json
{
  "eidValue": "<EID>",
  "order": {
    "psmo": [
      {
        "enable": {
          "iccid": "8944478600003770170",
          "rollback": true
        }
      }
    ]
  }
}
```

`eidValue` вибирає фізичну eUICC, а `iccid` — профіль усередині неї.

Поля:

- `iccid` — профіль, який потрібно ввімкнути;
- `rollback` — чи застосовувати rollback procedure.

`rollback=true` просить використати передбачену SGP.32 rollback procedure, але
не є універсальною гарантією відновлення зв'язку: OpenAPI не визначає timeout,
критерій connectivity failure або залежність від повторного check-in.

Можливі `enableResult`:

```text
ok
iccidOrAidNotFound
profileNotInDisabledState
undefinedError
```

Також може з'явитися:

```text
rollbackResult: ok | undefinedError
```

### Чому enable небезпечний

Увімкнення нового профілю може вимкнути попередній активний профіль або змінити
connectivity path. Якщо новий профіль не реєструється в мережі, IPAe може
втратити доступ до eIM.

`rollback=true` просить IPA виконати rollback, якщо після enable вона не може
доставити результат eIM. Onomondo уточнив: timer і retry count є налаштуваннями
Kigen IPAe; eIM цим процесом не керує. Ми фізично перевірили автономний rollback
після відмови реєстрації нового профілю. Це не універсальна гарантія, тому що:

- точний критерій connectivity failure і timeout є vendor-specific;
- попереднього enabled profile може не бути;
- попередній профіль також може не мати coverage;
- якщо eIM отримав success, але application traffic не працює з іншої причини,
  rollback не запускається.

## Операція `disable`

Повне тіло POST-запиту:

```json
{
  "eidValue": "<EID>",
  "order": {
    "psmo": [
      {
        "disable": {
          "iccid": "8944478600003770170"
        }
      }
    ]
  }
}
```

Можливі `disableResult`:

```text
ok
iccidOrAidNotFound
profileNotInEnabledState
undefinedError
```

### Чому disable критично небезпечний

Якщо вимкнути профіль, який забезпечує поточний доступ до мережі та eIM, order
може успішно змінити eUICC, але пристрій втратить канал для наступної recovery
команди.

`getRAT.ppr1=true` не означає, що поточний профіль має PPR1. Це означає, що
eUICC готова приймати таке правило у profile package. Onomondo підтвердив, що
базовий Onomondo profile не має PPR1/PPR2. Enabled baseline profile ми навмисно
не вимикали; перемикання відбулося через `enable` disposable profile.

## Операція `delete`

Повне тіло POST-запиту:

```json
{
  "eidValue": "<EID>",
  "order": {
    "psmo": [
      {
        "delete": {
          "iccid": "8944478600003770170"
        }
      }
    ]
  }
}
```

Можливі `deleteResult`:

```text
ok
iccidOrAidNotFound
profileNotInDisabledState
undefinedError
```

За контрактом профіль має бути disabled. Але навіть disabled профіль може бути
єдиним recovery або fallback asset.

Onomondo test profile після rollback був disabled і успішно видалений;
`deleteResult=ok`. Базовий profile не видалявся. `getRAT.ppr2=true` описує
підтримуване eUICC правило, а не заборону, встановлену на цьому профілі.

Не плутати:

```text
PSMO delete                     → видаляє профіль із eUICC
DELETE /orders/psmo/resourceId → видаляє API order record
```

## Операція `configureAutoEnable`

Повне тіло POST-запиту:

```json
{
  "eidValue": "<EID>",
  "order": {
    "psmo": [
      {
        "configureAutoEnable": {
          "autoEnableFlag": true,
          "smdpOid": "<OID>",
          "smdpAddress": "<SM-DP+_FQDN>"
        }
      }
    ]
  }
}
```

Поля:

- `autoEnableFlag` — вмикає або вимикає automatic profile enabling;
- `smdpOid` — optional Object Identifier SM-DP+; це не hostname;
- `smdpAddress` — optional FQDN SM-DP+, наприклад `rsp.example.com`.

Automatic enable стосується автоматичного ввімкнення профілю в контексті
profile download. Це не automatic PLMN selection і не failover за рівнем
сигналу.

Можливі результати:

```text
ok
insufficientMemory
commandError
undefinedError
```

Це state-changing конфігурація. Неправильне налаштування може створити
неочікуваний automatic transition або recovery loop. Ми її не тестували.

## Операція `setFallbackAttribute`

Повне тіло POST-запиту:

```json
{
  "eidValue": "<EID>",
  "order": {
    "psmo": [
      {
        "setFallbackAttribute": {
          "iccid": "8944478600003770170"
        }
      }
    ]
  }
}
```

Позначає конкретний профіль як fallback.

Fallback attribute не означає просте правило «сигнал зник — негайно перейти на
цей профіль». Це recovery-механізм eUICC; умови його використання визначаються
стандартною процедурою та реалізацією.

Можливі результати:

```text
ok
iccidOrAidNotFound
fallbackNotAllowed
fallbackProfileEnabled
undefinedError
```

Fallback profile може бути важливим recovery mechanism, але його точні умови
активації та взаємодія з rollback мають бути підтверджені Onomondo.

## Операція `unsetFallbackAttribute`

Повне тіло POST-запиту:

```json
{
  "eidValue": "<EID>",
  "order": {
    "psmo": [
      {
        "unsetFallbackAttribute": {}
      }
    ]
  }
}
```

Прибирає fallback attribute.

Можливі результати:

```text
ok
noFallbackAttribute
fallbackProfileEnabled
commandError
undefinedError
```

Операція не приймає ICCID, тому потрібно точно розуміти, який fallback запис
існує на картці. Видалення єдиного recovery profile marker може погіршити
відновлюваність пристрою.

## Операція `setDefaultDpAddress`

Повне тіло POST-запиту:

```json
{
  "eidValue": "<EID>",
  "order": {
    "psmo": [
      {
        "setDefaultDpAddress": {
          "defaultDpAddress": "rsp.example.com"
        }
      }
    ]
  }
}
```

Установлює default SM-DP+ address.

SM-DP+ готує та доставляє profile package. `defaultDpAddress` — не APN, не
адреса eIM, не MQTT broker і не адреса мобільного оператора.

Результат:

```text
ok
undefinedError
```

OpenAPI не описує read-before-write або automatic rollback. Неправильна адреса
може зламати майбутні profile-download procedures, тому до фіксації поточного
значення та recovery procedure ця операція має залишатися вимкненою. Вона не
перемикає активний профіль і не налаштовує канал IPAe → eIM.

## `processingTerminated`

Замість operation-specific result картка може завершити processing:

```text
resultSizeOverflow
unknownOrDamagedCommand
interruption
undefinedError
```

Це terminal failure, а не частковий успіх. Якщо order містив кілька PSMO,
потрібна read-only reconciliation, оскільки попередні елементи масиву могли вже
виконатися.

Саме тому небезпечні multi-operation orders не слід вважати atomic без прямого
підтвердження Onomondo.

## `procedureError`

Для PSMO документовані, зокрема:

- `badPsmo`;
- `badOrder`;
- `abortedOrder`;
- `stuckOrder`;
- `noshowOrder`;
- `euiccSignatureInvalid`;
- `undefinedError`.

Правильна інтерпретація:

```text
status=done + procedureError = завершена невдала процедура
```

`procedureError` не можна автоматично retry без визначення, чи command уже
частково змінив картку.

## Паралельність

Ми створювали дві read-only PSMO orders для одного EID майже одночасно.

Спостереження:

- API прийняв обидва POST;
- у `/work` одночасно спостерігався лише один order;
- другий завершився після першого;
- усі outcomes були успішними;
- counter зріс один раз на кожен order.

Це схоже на per-EID serialization усередині eIM/IPAe, але production backend не
повинен покладатися на спостереження як на гарантію.

Наша політика:

```text
read-only PSMO → дозволена обмежена паралельність
state-changing PSMO → строго одна операція на EID
```

Для змішаних Download, PSMO, eCO та EDR потрібна server-side координація.

## Counter behaviour

На нашій eUICC кожен успішний PSMO order збільшував API-visible
`counter_value` один раз.

Order із двома read-only PSMO також збільшив counter лише один раз:

```text
один signed order package → один counter increment
```

Це узгоджується з нашими спостереженнями, але потребує формального підтвердження
Onomondo перед використанням як invariant.

## Список PSMO orders

```http
GET /api/orders/psmo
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

Для повного стану потрібний окремий lookup кожного ID.

Ми перевірили багатосторінкову пагінацію з `limit=1` без duplicate IDs і
cursor loops.

## Видалення PSMO order record

```http
DELETE /api/orders/psmo/{resourceId}
```

Ми перевірили на completed read-only PSMO:

```text
DELETE → deleted
lookup → absent
повторний DELETE → absent
```

Перед DELETE повний terminal response був локально архівований.

Наша політика:

- не видаляти `new`;
- не видаляти `work`;
- видаляти лише archived `done`;
- не використовувати order DELETE як cancellation mechanism.

## HTTP-відповіді

### HTTP 201

Order прийнятий. Не означає успішний PSMO outcome.

### HTTP 400

Malformed request. Ми перевірили:

- порожній PSMO array;
- malformed ICCID;
- malformed ISD-P AID;
- malformed tag list.

Усі були відхилені до створення order.

### HTTP 401

Відсутній або неправильний API key.

### HTTP 403

Key не належить організації.

### HTTP 404

EID не закріплений за організацією. Запит не створює новий eUICC record.

### HTTP 429

Спільний organization rate limit. Потрібно дотримуватися `Retry-After`.

## Що ми реально протестували

На фізичній eUICC успішно перевірено:

- повний `listProfileInfo`;
- ICCID filter;
- absent ICCID filter;
- ISD-P AID filter;
- operational class filter;
- `tagList`;
- `getRAT`;
- два PSMO в одному order;
- outcomes у request order;
- `new → work → done`;
- `absent` semantics;
- polling resume без duplicate POST;
- bounded concurrent creation;
- `/work` visibility;
- multi-page order listing;
- completed-order deletion;
- malformed request rejection;
- counter progression;
- збереження enabled Onomondo profile після всіх тестів;
- download disposable profile;
- `enable` із `rollback=true`;
- автономний rollback після втрати connectivity нового profile;
- видалення disabled disposable profile;
- повторний download тим самим activation code після delete/unbind;
- inventory з чотирма одночасно встановленими профілями;
- успішний enable кожного з трьох CMP-активованих test profiles із реальною
  network registration і packet data;
- успішне повернення на baseline profile без rollback.

Не виконувалися або не змінювалися:

- прямий `disable` baseline profile;
- `configureAutoEnable`;
- `setFallbackAttribute`;
- `unsetFallbackAttribute`;
- `setDefaultDpAddress`.

Причина — це state-changing operations із потенційним впливом на connectivity
та recovery.

## Безпечна модель backend API

Не слід надавати пристрою endpoint на кшталт:

```text
publish arbitrary PSMO JSON
```

Замість цього потрібні вузькі typed commands:

```text
refresh_profile_inventory
read_profile_policy
request_profile_enable
request_profile_disable
request_profile_delete
```

Для read-only команд backend:

1. Перевіряє device-to-EID mapping.
2. Генерує allowlisted request body.
3. Зберігає `resourceId`.
4. Pollить без повторного POST.
5. Валідовує точний outcome type.
6. Нормалізує та маскує ICCID.
7. Оновлює inventory тільки після validated success.

Для state-changing команд додатково потрібні:

- окрема operator authorization;
- audit reason;
- idempotency на рівні нашої системи;
- per-EID lock;
- preflight `listProfileInfo` і `getRAT`;
- перевірка PPR;
- recovery plan;
- заборона automatic retry;
- post-operation reconciliation;
- alert, якщо connectivity не відновилася.

## Перевірений flow для контрольованого enable

```text
1. Download disposable profile.
2. Перевірити profileInstallationResult.
3. Знайти ICCID через listProfileInfo.
4. Переконатися, що profileState=disabled.
5. Прочитати getRAT.
6. Перевірити fallback/recovery profile.
7. Переконатися, що модем фізично доступний для recovery.
8. Створити enable з rollback=true.
9. Не створювати інший state-changing order для EID.
10. Перевірити outcome і rollbackResult.
11. Перевірити реєстрацію мережі та PDP.
12. Повторити listProfileInfo.
13. Зберегти evidence та counter progression.
```

## Практичний локальний скрипт

Усі документовані PSMO зібрані в одному ручному клієнті:

```text
onomondo-api/scripts/psmo.sh
```

Безпечні запити до server-side order inventory:

```bash
onomondo-api/run.sh psmo list \
  --base-url https://app.esim-iot.onomondo.com/api \
  --api-key-file .local/sgp32-live/onomondo_api_key

onomondo-api/run.sh psmo lookup \
  --base-url https://app.esim-iot.onomondo.com/api \
  --api-key-file .local/sgp32-live/onomondo_api_key \
  --resource-id <UUID>
```

Безпечне читання профілів із фізичної eUICC:

```bash
onomondo-api/run.sh psmo list-profiles \
  --base-url https://app.esim-iot.onomondo.com/api \
  --api-key-file .local/sgp32-live/onomondo_api_key \
  --eid <EID>

onomondo-api/run.sh psmo get-rat \
  --base-url https://app.esim-iot.onomondo.com/api \
  --api-key-file .local/sgp32-live/onomondo_api_key \
  --eid <EID>
```

Фільтрований `listProfileInfo` формується параметрами `--iccid`, `--isdp-aid`,
`--profile-class 0|1|2` та `--tag-list <HEX>`. Кожен запуск створює новий
асинхронний order; його `resourceId` потрібно передати у `lookup` і pollити з
інтервалом 10–15 секунд.

Скрипт також реалізує `enable`, `disable`, `delete-profile`,
`configure-auto-enable`, `set-fallback`, `unset-fallback` і `set-default-dp`,
але ці режими не запускаються під час безпечного проходження і вимагають
додаткового `--confirm-profile-change`. Цей прапорець підтверджує лише намір і
не обходить PPR та не гарантує recovery. `create-file` також вимагає цей
прапорець, бо довільний масив може містити кілька незворотних команд.

## Підсумок

PSMO відповідає на питання:

> Які профілі встановлені на eUICC, які policy rules вони мають і як читати або
> змінювати їхній стан?

Read-only частина PSMO детально перевірена. Для disposable profile також
перевірено enable з rollback і подальший delete. Інші state-changing операції
залишаються найчутливішими: неправильний `disable`, delete baseline profile,
fallback або auto-enable може забрати єдиний канал віддаленого відновлення.

Повний перелік аргументів:

```bash
onomondo-api/run.sh psmo --help
```
