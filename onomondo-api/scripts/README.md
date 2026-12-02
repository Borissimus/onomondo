# Onomondo API learning scripts

Ці скрипти є тонкими оболонками над `curl` для ручного вивчення Onomondo API.
Кожен скрипт відповідає одному розділу API. JSON-відповідь форматується через
`jq`, але її поля та значення не маскуються і не перетворюються.

Спільні правила:

- `--base-url` — базова адреса API, наприклад
  `https://app.esim-iot.onomondo.com/api`;
- `--api-key-file` — шлях до захищеного файла, який містить лише API key;
- сам ключ не передається аргументом командного рядка;
- HTTP-помилки повертають ненульовий exit code, але response body залишається у
  stdout завдяки `curl --fail-with-body`;
- для запуску скриптів потрібні `curl` і `jq`.

## Єдиний runner

```bash
onomondo-api/run.sh eim \
  --base-url https://app.esim-iot.onomondo.com/api \
  --api-key-file .local/sgp32-live/onomondo_api_key
```

Прямий виклик відповідного скрипта дає той самий результат:

```bash
onomondo-api/scripts/eim.sh \
  --base-url https://app.esim-iot.onomondo.com/api \
  --api-key-file .local/sgp32-live/onomondo_api_key
```

Відповідь завжди форматується через `jq` усередині endpoint-скрипта.

Повний список груп:

| Section | Runner command | Призначення |
| --- | --- | --- |
| 1 | `eim` | Інформація та provisioning artifacts поточного eIM |
| 2 | `euiccs` | Inventory eUICCs організації |
| 3 | `download` | Завантаження профілів та журнал download orders |
| 4 | `psmo` | Profile State Management Operations |
| 5 | `eco` | eIM Configuration Operations на eUICC |
| 6 | `edr` | Read-only eUICC Data Request за `tagList` |
| 7 | `euicc-config` | Master data eUICC на стороні eIM |
| 8 | `operations` | Спільний `/rest` та активний `/work` views |

Важливо: HTTP `POST` сам по собі не визначає ризик. `list-profiles`, `get-rat`,
`list-eim` та EDR створюють асинхронні, але read-only orders. Download, більшість
PSMO/eCO та всі `euicc-config set-*` змінюють стан.

## Section 1: eIM

```bash
onomondo-api/run.sh eim \
  --base-url https://app.esim-iot.onomondo.com/api \
  --api-key-file .local/sgp32-live/onomondo_api_key
```

Запит не потребує online-картки. Відповідь може містити certificates та ASN.1
configuration artifacts, тому лог потрібно перевіряти перед поширенням.

## Section 2: eUICCs

Увесь inventory з типовою серверною пагінацією:

```bash
onomondo-api/run.sh euiccs \
  --base-url https://app.esim-iot.onomondo.com/api \
  --api-key-file .local/sgp32-live/onomondo_api_key
```

Перша сторінка з двох записів:

```bash
onomondo-api/run.sh euiccs \
  --base-url https://app.esim-iot.onomondo.com/api \
  --api-key-file .local/sgp32-live/onomondo_api_key \
  --limit 2
```

Наступна сторінка за cursor із `pagination.next_page`:

```bash
onomondo-api/run.sh euiccs \
  --base-url https://app.esim-iot.onomondo.com/api \
  --api-key-file .local/sgp32-live/onomondo_api_key \
  --limit 2 \
  --next-page <UUID_FROM_PREVIOUS_RESPONSE>
```

Скрипт навмисно не перевіряє значення `limit` і `next_page` локально. Так можна
вручну побачити документовані HTTP 400 без підміни відповіді Onomondo.

## Section 3: Download

Безпечно отримати список download orders:

```bash
onomondo-api/run.sh download list \
  --base-url https://app.esim-iot.onomondo.com/api \
  --api-key-file .local/sgp32-live/onomondo_api_key
```

Безпечно прочитати відомий order:

```bash
onomondo-api/run.sh download lookup \
  --base-url https://app.esim-iot.onomondo.com/api \
  --api-key-file .local/sgp32-live/onomondo_api_key \
  --resource-id <UUID>
```

Наступні команди state-changing. Download із disposable activation codes уже
перевірено, але кожен новий запуск потребує контрольованого EID, recovery plan
і post-download `listProfileInfo`.

Створення download order встановлює новий профіль на eUICC:

```bash
onomondo-api/run.sh download create \
  --base-url https://app.esim-iot.onomondo.com/api \
  --api-key-file .local/sgp32-live/onomondo_api_key \
  --eid <EID> \
  --activation-code-file /path/to/activation_code
```

Видалення допустиме лише для завершеного, перевіреного та локально
заархівованого order:

```bash
# onomondo-api/run.sh download delete \
#   --base-url https://app.esim-iot.onomondo.com/api \
#   --api-key-file .local/sgp32-live/onomondo_api_key \
#   --resource-id <COMPLETED_ORDER_UUID>
```

## Section 4: PSMO

Повний довідник усіх operations, request fields, response fields, policy rules,
ризиків і перевірених результатів знаходиться в
[`../04_PSMO.md`](../04_PSMO.md). Тут наведено лише команди запуску.

Безпечні server-side reads:

```bash
onomondo-api/run.sh psmo list \
  --base-url https://app.esim-iot.onomondo.com/api \
  --api-key-file .local/sgp32-live/onomondo_api_key

onomondo-api/run.sh psmo lookup \
  --base-url https://app.esim-iot.onomondo.com/api \
  --api-key-file .local/sgp32-live/onomondo_api_key \
  --resource-id <UUID>
```

Безпечні read-only orders, для виконання яких картка має вийти online:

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

`list-profiles` також приймає один із `--iccid`, `--isdp-aid` або
`--profile-class`, а також незалежний `--tag-list`. Усі state-changing PSMO
реалізовані для повноти ручного клієнта,
але їхні назви та аргументи потрібно переглядати через:

```bash
onomondo-api/run.sh psmo --help
```

Не запускайте `enable`, `disable`, `delete-profile`, `configure-auto-enable`,
`set-fallback`, `unset-fallback`, `set-default-dp` або довільний `create-file`
без окремого recovery plan. Скрипт додатково відмовиться надсилати їх без
`--confirm-profile-change`; прапорець підтверджує намір, але не робить операцію
безпечною.

## Section 5: eCO

Безпечно прочитати список eIM, які приймає eUICC:

```bash
onomondo-api/run.sh eco list-eim \
  --base-url https://app.esim-iot.onomondo.com/api \
  --api-key-file .local/sgp32-live/onomondo_api_key \
  --eid <EID>
```

Це read-only order, але для виконання потрібен IPAe check-in. `add-eim`,
`update-eim` і особливо `delete-eim` змінюють trust configuration картки та не
входять у безпечний тест. `delete-order` видаляє лише API order record.

Повний перелік аргументів:

```bash
onomondo-api/run.sh eco --help
```

## Section 6: EDR

EDR читає вибрані об’єкти безпосередньо з eUICC. `tagList` — це конкатенація
BER-TLV tag identifiers із SGP.32/SGP.22; це selector полів, а не дані для
запису. Документований Onomondo preset:

```bash
onomondo-api/run.sh edr create \
  --base-url https://app.esim-iot.onomondo.com/api \
  --api-key-file .local/sgp32-live/onomondo_api_key \
  --eid <EID> \
  --tag-list 80BF20BF228384A5A688A9BF2B
```

EDR не змінює eUICC, але результат може містити device information,
certificates та identifiers. Зберігайте такі логи з обмеженим доступом.

Список і lookup EDR orders:

```bash
onomondo-api/run.sh edr list \
  --base-url https://app.esim-iot.onomondo.com/api \
  --api-key-file .local/sgp32-live/onomondo_api_key

onomondo-api/run.sh edr lookup \
  --base-url https://app.esim-iot.onomondo.com/api \
  --api-key-file .local/sgp32-live/onomondo_api_key \
  --resource-id <UUID>
```

## Section 7: eUICC config

Безпечний список уже створених configuration orders:

```bash
onomondo-api/run.sh euicc-config list \
  --base-url https://app.esim-iot.onomondo.com/api \
  --api-key-file .local/sgp32-live/onomondo_api_key
```

`POST /orders/euicc` не має read-only варіанта. Він одразу змінює eIM-local
master data (`counterValue`, `consumerEuicc`, `associationToken`, `signAlgo` або
`signPubKey`) без участі фізичної картки. Помилкові значення можуть зламати
наступні SGP.32 procedures. Тому всі `set-*` і `create-file` додатково вимагають
`--confirm-config-change`; цей прапорець є запобіжником, а не підтвердженням
коректності значень.

`lookup` читає результат попередньої зміни, а не поточний стан фізичної картки.
Поточні eIM master data читаються через Section 2 `euiccs`.

## Section 8: Operations

Обидва endpoint є read-only:

```bash
onomondo-api/run.sh operations rest \
  --base-url https://app.esim-iot.onomondo.com/api \
  --api-key-file .local/sgp32-live/onomondo_api_key \
  --limit 20

onomondo-api/run.sh operations work \
  --base-url https://app.esim-iot.onomondo.com/api \
  --api-key-file .local/sgp32-live/onomondo_api_key \
  --limit 20
```

`/rest` повертає збережені orders усіх facilities разом із їхніми request,
status та outcome. `/work` є моментальним списком лише тих orders, які зараз
прив’язані до device exchange; порожній `/work` не виключає queued `new` orders.
Обидва підтримують `--limit` та `--next-page`.

## Журнали ручних запусків

Файли `*.log` навмисно ігноруються Git та не входять у репозиторій. Вони можуть
містити identifiers, certificates, activation codes і opaque `debuginfo`.
Санітизовані результати, які мають довгострокову цінність, зберігаються окремо
в `docs/evidence/`.
