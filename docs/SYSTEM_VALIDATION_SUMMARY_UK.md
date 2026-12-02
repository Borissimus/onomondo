# Onomondo SGP.32: архітектура системи та підсумок перевірки

## 1. Мета системи

Ми побудували систему для безпечного централізованого керування фізичними
Onomondo eUICC за допомогою SGP.32. Привілейований Onomondo API key зберігається
тільки на контрольованому VPS. Кінцевий IoT-пристрій не отримує цього ключа і
не може надсилати довільні Onomondo або APDU-команди.

Система складається з двох логічних каналів:

1. **SGP.32 management plane:** backend викликає Onomondo REST API, а IPAe
   всередині фізичної eUICC забирає підписаний order з Onomondo eIM.
2. **Прикладний канал IoT-пристрою:** модем і локальний агент IoT-пристрою
   обмінюються з backend діагностикою та дозволеними командами через MQTTS.

MQTT і ESipa-обмін IPAe використовують мобільне packet-data connection модема,
але є незалежними каналами. Успішний MQTT-зв'язок IoT-пристрою не доводить
виконання SGP.32 order, а успішний SGP.32 result не гарантує доступності
прикладного MQTT або іншого сервісу IoT-пристрою.

У цьому документі ролі мають такі сталі значення:

- **IoT-пристрій** — кінцевий пристрій із локальним агентом, модемом та eUICC;
- **авторизований адміністратор** — людина або зовнішня система керування, що
  викликає HTTPS management API після автентифікації;
- **backend** — довірений сервіс на VPS, який зберігає Onomondo API key,
  застосовує policy та виконує Onomondo orders;
- **оператор мобільної мережі** — MNO/MVNO, у мережі якого реєструється профіль;
  це не користувач і не адміністратор системи.

## 2. Реалізована архітектура

![Архітектура системи Onomondo SGP.32](architecture.png)

```text
Авторизований адміністратор / система керування
                      |
                      | HTTPS :443 + автентифікація
                      v
+--------------------------- наш VPS ----------------------------+
| Caddy TLS reverse proxy                                      |
| Management API → policy → per-EID serialization              |
| Background order worker/poller ↔ PostgreSQL + audit history  |
| Typed Onomondo REST adapter                                  |
| Mosquitto MQTTS broker :8883                                 |
+-------------|-------------------------------|------------------+
              | HTTPS + Bearer                ^ MQTTS з окремою
              v                               | identity пристрою
       Onomondo REST API                      |
              |                               |
              v                               |
       Onomondo eIM                           |
              ^                               |
              | ESipa HTTPS/ASN.1             |
              |                               |
       IPAe всередині eUICC                   |
              |                               |
       фізична SIM/eUICC у SIMCom A7670E ─────+
              ^
              | UART / AT
              |
       ноутбук або майбутній MCU-агент
```

Схема показує два незалежні шляхи. Прикладні MQTT-команди й телеметрія проходять
між агентом IoT-пристрою та нашим VPS через packet-data connection модема.
SGP.32 orders backend створює через Onomondo REST API, після чого IPAe всередині
eUICC окремо забирає їх з Onomondo eIM через ESipa. Backend не передає SGP.32
packages через MQTT і не керує eUICC за допомогою довільних APDU.

### 2.1 VPS backend

Сервіс розгортається через Docker Compose і містить:

- management API;
- background worker для асинхронних Onomondo orders;
- PostgreSQL для операцій, результатів і audit history;
- Mosquitto MQTT broker з TLS;
- Caddy для публічного HTTPS;
- окремий migration container.

Backend:

- зберігає organization-wide Onomondo API key у server-side secret file;
- не повертає API key або activation codes у HTTPS/MQTT-відповідях;
- створює Onomondo order і зберігає `resourceId`;
- опитує `new → work → done`;
- перевіряє `outcome`, а не прирівнює `done` до успіху;
- серіалізує state-changing operations для одного EID;
- використовує idempotency та correlation identifiers;
- зберігає локальну історію довше за upstream order retention;
- відокремлює Onomondo transport adapter від policy layer;
- не дозволяє IoT-пристрою передавати довільний upstream JSON.

### 2.2 MQTT boundary

MQTT працює через TLS на порту `8883`. Backend і кожен IoT-пристрій мають окремі
облікові дані та topic ACL. Один IoT-пристрій не може читати або публікувати в
topics іншого IoT-пристрою.

Перевірена модель повідомлень охоплює:

- retained online/offline presence;
- modem diagnostics request/result;
- command ID, TTL і deduplication;
- normalized network telemetry;
- типізовані запити для всієї документованої поверхні Onomondo API;
- асинхронний стан і нормалізовані результати SGP.32 operations;
- MQTT QoS 1 для доставки між publisher і broker за моделлю «щонайменше один
  раз»; дублікати безпечно обробляються через command ID та deduplication.

Onomondo API key через MQTT не передається. MQTT також не є транспортом ESipa:
фактичний SGP.32 package отримує IPAe безпосередньо від Onomondo eIM. Наявність
схеми MQTT-команди не означає автоматичного дозволу на її виконання: backend
окремо застосовує authorization і safety policy до кожної операції.

### 2.3 Агент IoT-пристрою і модем

Референсний агент IoT-пристрою працює на ноутбуці та взаємодіє із SIMCom A7670E
через USB-UART. Він має:

- serial transport з єдиним власником UART;
- AT command engine і окрему обробку URC;
- A7670E diagnostics adapter;
- абстракцію MQTTS-транспорту з реалізацією через modem-native SIMCom MQTT/TLS;
- allowlisted command dispatcher;
- persistent command deduplication;
- маскування IMSI, IMEI та інших чутливих identifiers.

Логіка відокремлена від Python/VPS деталей, щоб її можна було перенести на MCU.
Майбутній контролер повинен зберегти MQTT schema, унікальні облікові дані
конкретного IoT-пристрою, allowlist, TTL, command-ID journal і TLS validation,
але не Onomondo API key.

## 3. Обсяг і рівні перевірки

### 3.1 Розгорнута інфраструктура

На VPS у Docker Compose перевірено:

- запуск і health checks усіх сервісів;
- HTTPS endpoints `health/live` і `health/ready`;
- автентифікацію адміністратора;
- PostgreSQL migrations, persistence та audit history;
- відновлення polling після перезапуску worker;
- idempotency, command deduplication і збереження correlation identifiers;
- TLS-сертифікат Mosquitto та окремі MQTT credentials/topic ACL для кожного
  IoT-пристрою;
- закритий plaintext MQTT port `1883` і доступний лише MQTTS port `8883`;
- повний цикл management API → worker → MQTTS-команда → результат
  IoT-пристрою;
- presence, modem diagnostics і normalized network telemetry.

### 3.2 Реально виконані операції з фізичною eUICC

Через backend, Onomondo eIM, фізичну eUICC та SIMCom-модем перевірено:

- синхронізацію eUICC inventory з Onomondo;
- `listProfileInfo`, `getRAT`, `listEim` та EDR;
- створення order, переходи `new → work → done` і перевірку `outcome`;
- download додаткових профілів за activation codes;
- enable, SIM REFRESH, LTE registration, packet-data connection і повторне
  підключення IoT-пристрою;
- перемикання між базовим і додатковими профілями;
- автоматичний rollback, коли новий профіль не міг забезпечити зв'язок з eIM;
- disable та delete додаткового профілю без видалення базового recovery profile;
- повторний download за повторно доступним activation code;
- facility lists/lookups, загальний список `/rest` і активну роботу `/work`;
- безпечне видалення завершеного order record, яке не видаляє профіль.

Цей набір підтверджує реальний наскрізний шлях: команда надходить через наш
інтерфейс, backend створює та супроводжує Onomondo order, IPAe виконує його на
eUICC, а backend перевіряє результат і зіставляє його з телеметрією модема.

### 3.3 Повнота покриття Onomondo API

Backend реалізує типізовані запити та policy для всієї документованої поверхні
Onomondo API:

- системна інформація eIM і eUICC inventory;
- facilities `download`, `psmo`, `eco`, `edr` та `euicc`;
- create, list, lookup і delete для order records;
- operational views `/rest` і `/work`;
- polling, outcome validation, rate-limit handling та local audit retention.

Перевірочні scripts у `onomondo-api/` зафіксували точні upstream
request/response contracts і використовувалися як низькорівневий validation
harness для того самого typed adapter, який викликає backend. Onomondo API key
при цьому залишається лише на VPS; IoT-пристрій працює через дозволені типізовані
MQTT-команди й не отримує raw management access.

Повне покриття API не означає фізичного виконання кожної незворотної операції.
Зміна eIM trust, ручна зміна eUICC master data, auto-enable/fallback, видалення
останнього eIM або останнього профілю перевірені на рівні schemas, validation і
backend policy, але навмисно не застосовувалися до тестової картки. Для них
потрібні окреме підтвердження адміністратора та recovery runbook.

## 4. Перевірена поверхня Onomondo API

Backend покриває всі документовані групи Onomondo API. Допоміжні Bash/`curl`
scripts у `onomondo-api/` є низькорівневим перевірочним інтерфейсом до тих самих
upstream contracts: вони приймають мінімальні типізовані параметри та дозволяють
бачити оригінальну відповідь Onomondo для audit і діагностики.

### 4.1 eIM

Перевірено `GET /eim`:

- ідентифікатор і версію eIM;
- ESipa configuration;
- eIM configuration artifacts;
- certificates і root CI metadata;
- initial eIM configuration data.

Запит не потребує online eUICC, але відповідь містить чутливі provisioning
artifacts і не повинна без перевірки потрапляти в публічні логи.

### 4.2 eUICC inventory

Перевірено `GET /euicc`:

- п'ять eUICC організації;
- EID і eIM master metadata;
- `counter_value`, `association_token`, signature algorithm/public key;
- keyset pagination, limits і cursors;
- authentication та validation errors.

### 4.3 Download facility

Перевірено:

- створення real profile download order;
- `new → work → done`;
- `profileInstallationResult.successResult`;
- list і lookup download orders;
- повторне використання activation code після delete/unbind;
- відсутність partial profile після невдалого download;
- підтвердження встановлення через незалежний `listProfileInfo`.

Activation code передається через ignored mode-`0600` file та не зберігається у
tracked evidence.

### 4.4 PSMO

Фізично перевірено:

- `listProfileInfo` без filter;
- filter за ICCID, ISD-P AID та profile class;
- `tagList` і поведінку normalized/raw results;
- `getRAT`;
- `enable` з `rollback=true`;
- автономний rollback після втрати connectivity;
- успішне перемикання між чотирма профілями;
- `delete` вимкненого disposable profile;
- повторне завантаження видаленого профілю;
- concurrent read-only PSMOs і per-EID state-changing serialization;
- lookup, list та видалення завершеного order record.

Свідомо не виконували успішний `disable` активного останнього профілю, тому що
це може залишити eUICC без connectivity. Також не запускали
`configureAutoEnable`, `setFallbackAttribute`, `unsetFallbackAttribute` або
`setDefaultDpAddress` як production mutations.

### 4.5 eCO

Перевірено read-only `listEim` та facility list/lookup.

Не виконували `addEim`, `updateEim` або `deleteEim`: неправильна trust
configuration може залишити eUICC без керованого eIM. Onomondo підтвердив, що
`deleteEim` здатний видалити навіть останній eIM.

### 4.6 EDR

Перевірено реальний eUICC Data Request із документованим BER-TLV `tagList`:

- створення order;
- delivery через IPAe;
- terminal result;
- читання eUICC/IPA data objects;
- обробку incorrect/edge-case selectors.

EDR є read-only, але результат може містити certificates, identifiers і raw
ASN.1, тому evidence потребує sanitization.

### 4.7 eUICC configuration facility

Перевірено list і lookup configuration orders. `POST /orders/euicc` не має
read-only варіанта й змінює eIM-local master data без участі картки.

Не змінювали:

- `counterValue`;
- `associationToken`;
- `signAlgo`;
- `signPubKey`;
- `consumerEuicc`.

Неправильні значення можуть порушити перевірку наступних signed packages.

### 4.8 Operational views

Перевірено:

- `/rest` як cross-facility stored-order view;
- `/work` під час і поза активним обміном з IoT-пристроєм;
- keyset pagination;
- `absent` semantics;
- order retention observations;
- completed-order deletion;
- facility lists і lookups;
- HTTP 401/403/400 edge cases;
- rate-safe polling з інтервалом не менше 15 секунд.

## 5. Результат фізичного тестування профілів

До базового профілю на фізичну eUICC успішно завантажено три додаткові тестові
профілі. Отже, практично підтверджено одночасне зберігання щонайменше чотирьох
профілів; це результат тесту, а не заявлена максимальна місткість eUICC.

Кожен додатковий профіль було окремо увімкнено через PSMO `enable`. Після SIM
REFRESH модем бачив новий ICCID, реєструвався в LTE, активував packet-data
connection та відновлював DNS/Internet. Після перевірки картку успішно повернуто
на базовий робочий профіль.

Після активації відповідних subscriptions в Onomondo Connectivity Management
Platform (CMP) усі три профілі успішно працювали з packet data. До цієї
активації один із профілів не міг зареєструватися в мережі, тому IPAe
автоматично відновив попередній робочий профіль. Результат містив
`enableResult: ok` і `rollbackResult: ok`; ручне втручання не знадобилося.

## 6. Модель керування через MQTT

MQTT schema покриває повний набір функцій керування eUICC. Авторизований
IoT-пристрій надсилає типізовану команду через MQTTS, а backend перетворює її на
відповідний Onomondo API request. Авторизований адміністратор може створити таку
саму операцію через HTTPS management API. Дозвіл на конкретну команду залежить
від identity, ролі та safety policy. Onomondo API key залишається тільки на VPS:
ані IoT-пристрій, ані зовнішня система керування його не отримують і не можуть
передати довільний upstream JSON або APDU.

Підтримуються inventory, EDR, PSMO, download, eCO, eUICC configuration та
перегляд стану operations. Для кожного типу MQTT-команди backend має окрему
schema, policy і нормалізований результат.

Повний flow має такий вигляд:

```text
1. Авторизований IoT-пристрій надсилає типізовану команду через MQTTS, або
   авторизований адміністратор створює операцію через HTTPS management API.
2. Backend автентифікує джерело запиту, визначає цільовий EID і перевіряє, чи
   має ця identity право керувати відповідною eUICC.
3. Policy layer перевіряє EID, profile state, recovery prerequisites і risk.
4. Per-EID lock не допускає паралельної state-changing operation.
5. Backend читає Onomondo API key із server-side secret.
6. Typed Onomondo adapter створює order.
7. Worker зберігає resourceId і опитує status з backoff/Retry-After.
8. Worker перевіряє конкретний outcome/result code.
9. Backend зберігає audit event і normalized result.
10. Через MQTT/HTTPS повертається нормалізований status/result без API key,
    activation code, certificate material або raw privileged payload.
11. Телеметрія IoT-пристрою підтверджує ICCID, registration, оператора
    мобільної мережі, packet attachment, PDP address і application connectivity.
```

### 6.1 Перемикання активного профілю

Команда `enable` надходить через поточний активний профіль. Після її виконання
модем отримує SIM REFRESH, старий packet-data session завершується, а MQTT
тимчасово від'єднується. Далі можливі два коректні сценарії:

1. Новий профіль реєструється в мережі, створює новий data session, і
   IoT-пристрій повторно підключається до MQTT уже через новий мобільний
   транспорт.
2. Новий профіль не забезпечує доступ до eIM; IPAe виконує rollback, відновлює
   попередній профіль, після чого IoT-пристрій повторно підключається через
   попередній транспорт.

Backend не залежить від безперервності MQTT session: operation, `resourceId`,
polling state та audit history зберігаються на VPS. Після reconnect backend
зіставляє SGP.32 outcome з новою телеметрією IoT-пристрою. `enableResult: ok`
підтверджує зміну стану eUICC, але остаточний application-level success потребує
відновлення MQTT, DNS та потрібного прикладного сервісу.

### 6.2 Backend safety policy

Backend відхиляє небезпечну команду до створення Onomondo order. Зокрема,
заборонено:

- видаляти enabled profile;
- видаляти останній встановлений або єдиний recovery profile;
- вимикати єдиний enabled profile без попередньо підготовленого recovery path;
- виконувати паралельні state-changing operations для одного EID;
- автоматично повторювати download або profile change після неоднозначного POST;
- передавати з IoT-пристрою довільний Onomondo payload або APDU. Для download
  дозволяється лише типізоване поле `activationCode`; backend перевіряє формат,
  не повертає його у відповіді та маскує в логах і audit history.

Trust-changing eCO/eUICC operations додатково потребують privileged policy,
явного підтвердження, збереженого baseline і окремого recovery plan.

## 7. Виявлені особливості Onomondo та SGP.32 beta

### 7.1 Transport і conformance

- Onomondo працює в напрямку повної відповідності SGP.32 v1.2/SGP.33-3.
- Наразі підтримуються HTTPS та ASN.1 binding.
- CoAP і JSON bindings заплановані, але ще не доступні.

### 7.2 Activation codes і download

- Activation code можна повторно використати після delete та unbind від EID.
- SM-DP+ блокує duplicate download, а eUICC відхиляє наявний ICCID.
- Невдале встановлення не залишає partial profile.
- Після неоднозначного result потрібно спершу виконувати `listProfileInfo`, а
  не сліпо повторювати download.
- eIM сам не обмежує кількість повторів; Onomondo рекомендував припиняти
  автоматичні повтори після 100 download attempts.

### 7.3 Rollback

- Rollback виконує IPAe, а не eIM.
- Trigger — неможливість IPA доставити enable result до eIM.
- Фактичний Kigen IPAe timeout у наших тестах становив приблизно 10–12 хвилин.
- Rollback не допоможе, якщо попереднього профілю не було або він також не має
  покриття.
- Якщо eIM доступний, але прикладний MQTT/Internet не працює з іншої причини,
  rollback не запускається.

### 7.4 Profile policy rules

- `getRAT` не показує LTE/LTE-M/NB-IoT і не описує policy поточного profile.
- Він показує правила, які eUICC здатна приймати.
- `PPR1` забороняє disable profile.
- `PPR2` забороняє delete profile.
- `EEEEEE` означає будь-якого оператора мобільної мережі.
- Поточні Onomondo profiles не мають PPR1/PPR2 і можуть бути disabled/deleted.

### 7.5 Fallback та auto-enable

- `fallbackAttribute` наразі видно в raw `debuginfo`, але REST normalization
  його пропускає; Onomondo визнав це REST limitation.
- Відсутній `fallbackAllowed` означає, що profile не можна призначити fallback.
- Поточні test profiles не підтримують fallback.
- Для `configureAutoEnable` поле `smdpOid` має відомий encoding bug і його не
  слід надсилати.
- Automatic enable не має rollback guarantee.

### 7.6 Destructive operations

- Onomondo eIM працює як relay і не блокує disable/delete останнього profile.
- `deleteEim` може видалити поточний і навіть останній eIM.
- `lastEimDeleted` повідомляє факт, а не запобігає операції.
- Після втрати всіх eIM recovery потребує локального виконання `AddInitialEim`
  на стороні IoT-пристрою.
- Ці ризики мають блокуватися нашим policy layer, а не очікуватися від upstream.

### 7.7 Concurrency, cancellation і retention

- Orders видаються oldest-first per EID, але Onomondo не має повного cross-
  connection EID lock.
- Наш backend повинен серіалізувати всі state-changing operations per EID.
- Duplicate orders можливі; upstream operations зазвичай fail або повторно
  застосовують ту саму зміну.
- `noshowOrder` означає, що polling IPA не забрала order; поточний upstream
  timeout становить близько 48 годин і може змінитися.
- HTTP DELETE видаляє лише order record.
- DELETE для `new` може скасувати order.
- DELETE під час `work` небезпечний: зміна може виконатися, а result буде
  втрачено. Onomondo планує заборонити таку операцію.
- Completed orders на момент відповіді зберігалися близько семи днів; retention
  перебуває в процесі зміни. Тому наш audit storage є обов'язковим.

### 7.8 Connectivity Management Platform

Завантажений та enabled eSIM profile ще не обов'язково має network access.
Subscription також повинен бути зареєстрований і активований у Onomondo CMP.

Наш тест показав різницю однозначно:

```text
До CMP activation: enable ok -> registration denied -> rollback ok
Після CMP activation: enable ok -> LTE + packet data -> no rollback
```

## 8. Підсумковий статус

Підтверджено:

- фізична eUICC та IPAe виконують SGP.32 orders;
- A7670E коректно обробляє SIM REFRESH і profile switching;
- download, enable, rollback, delete та activation-code reuse працюють;
- усі три disposable profiles працюють після CMP activation;
- на eUICC одночасно зберігається щонайменше чотири profiles;
- backend/VPS/MQTTS security architecture працездатна;
- IoT-пристрій не потребує Onomondo organization key;
- backend покриває повну documented Onomondo API surface та перевірені
  request/response contracts; незворотні або trust-changing mutations policy
  блокує чи вимагає для них підвищених повноважень, явного підтвердження та
  recovery plan.

Наступні production-hardening кроки:

- підтримувати строгі guards для destructive operations;
- зв'язати profile switch із перевіркою прикладного зв'язку IoT-пристрою;
- зберегти per-EID lock, audit, idempotency і reconciliation під навантаженням;
- розширити regression coverage кожної backend/MQTT operation;
- перенести агент IoT-пристрою з ноутбука на вибраний MCU без перенесення
  privileged credentials на IoT-пристрій.
