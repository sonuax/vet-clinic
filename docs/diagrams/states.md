# Діаграми станів

- `appointment_states.dot` (`.svg`, `.png`) — стани прийому (`appointments.status`).
- `procedure_states.dot` (`.svg`, `.png`) — стани процедури графіка лікування (`treatment_procedures.status`).

Рендер (потрібен Graphviz):

```
dot -Tsvg appointment_states.dot -o appointment_states.svg
dot -Tpng -Gdpi=150 appointment_states.dot -o appointment_states.png
```

Так само для `procedure_states.dot`.

## Прийом: перехід → функція в коді

Усі функції — у `backend/app/services/`. «UI» — є кнопка в інтерфейсі; «API» — лише прямий запит `PATCH /api/appointments/{id}` (на діаграмі «лише API»).

| Перехід | Хто й за якої умови | Де |
|---|---|---|
| → SCHEDULED | власник, лікар, адміністратор; вільний робочий час, лікар надає послугу | `appointments.create_appointment` (UI) |
| SCHEDULED → SCHEDULED | адмін: передати іншому лікарю на той самий час (UI); лікар / адмін: інший час (API) | `appointments.update_appointment` |
| SCHEDULED → COMPLETED | лікар цього прийому: медичний запис після початку (UI) | `medical_records.create_record` |
| SCHEDULED → COMPLETED | лікар / адмін: статус після початку (API) | `appointments.update_appointment` |
| SCHEDULED → NO_SHOW | лікар (UI), адмін (API): щонайменше 15 хв після початку (`NO_SHOW_AFTER`), медичного запису немає | `appointments.update_appointment` |
| NO_SHOW → SCHEDULED | лікар: зняти помилкову неявку, лише в день прийому (UI) | `appointments.update_appointment` (`undo_no_show`) |
| SCHEDULED → CANCELLED | власник: свій запланований прийом (UI) | `appointments.update_appointment` |
| SCHEDULED → CANCELLED | система: власник деактивував акаунт — майбутні прийоми | `accounts.deactivate` |
| SCHEDULED → CANCELLED | адмін (API) | `appointments.update_appointment` |
| SCHEDULED → CANCELLED_BY_CLINIC | адмін — будь-який, лікар — свій; причина обов'язкова; лише до початку (UI) | `appointments._cancel_by_clinic` |
| CANCELLED → SCHEDULED | лікар / адмін: майбутній вільний час (API) | `appointments.update_appointment` (`revived`) |
| NO_SHOW → COMPLETED | лікар / адмін (API) | `appointments.update_appointment` |
| COMPLETED → NO_SHOW | лікар / адмін, якщо немає медичного запису (API) | `appointments.update_appointment` |
| NO_SHOW → CANCELLED | адмін (API) | `appointments.update_appointment` |
| CANCELLED → NO_SHOW | лікар / адмін, минулий прийом (API) | `appointments.update_appointment` |

### Заборонені переходи прийому

| Перехід | Повідомлення | Де |
|---|---|---|
| COMPLETED → CANCELLED, COMPLETED → CANCELLED_BY_CLINIC | 409 «Завершений прийом не можна скасувати» | `appointments._check_transition` (`FORBIDDEN_TRANSITIONS`) |
| COMPLETED → SCHEDULED (і з новим часом) | 409 «Завершений прийом не можна повернути в заплановані: створіть новий запис» | `appointments._check_transition` |
| CANCELLED → COMPLETED | 409 «Скасований прийом не можна позначити завершеним» | `appointments._check_transition` |
| CANCELLED_BY_CLINIC → будь-що | 409 «Прийом скасовано клінікою: створіть новий запис» | `appointments.update_appointment` |
| SCHEDULED → CANCELLED_BY_CLINIC після початку | 422 «Прийом уже почався…» | `appointments._cancel_by_clinic` |

Власник на будь-якому статусі, крім SCHEDULED, отримує 409 «Скасувати можна лише запланований прийом».

Лікар не може поставити `CANCELLED` (лише `CANCELLED_BY_CLINIC` з причиною), власник — нічого, крім `CANCELLED` для запланованого прийому.

### Після скасування клінікою

`CANCELLED_BY_CLINIC` — кінцевий стан. Власник отримує сповіщення (`notify_cancelled`, `VISIT_CANCELLED`) з посиланням «Обрати інший час» на форму запису з тією самою твариною й послугою. Новий запис — окремий прийом (→ SCHEDULED), старий не змінюється (на діаграмі — примітка біля стану).

| Ситуація | Що бачить власник | Де |
|---|---|---|
| Повторного запису немає | кнопка «Обрати інший час» | — |
| Та сама тварина й послуга, нескасований прийом створено після скасування | «Ви вже записалися · Записи» (`ReminderRead.rebooked = true`) | `reminders._rebooked` |
| Повторний запис згодом скасовано | знову «Обрати інший час» | `reminders._rebooked` |
| Запис на іншу послугу | кнопка лишається | `reminders._rebooked` |
| Форма відкрита зі старого посилання з листа чи Telegram, тварина вже має запланований прийом на цю послугу | попередження з датою й часом цього прийому | `existingBooking` (`frontend/src/pages/owner/schedule.ts`) |

Момент скасування — `created_at` сповіщення: той самий годинник бази, що й `created_at` прийому. Міграції не потрібно.

## Процедура: перехід → функція в коді

«Відмічає» — процедуру «вдома» лише власник, «у клініці» лише лікар, у якого тварина пацієнт (адміністратор — 403). Процедуру пізнішого дня відмітити не можна; у скасованому чи достроково завершеному плані відмітки не змінюються (409). Власник змінює свою відмітку до 23:59 наступного дня після `scheduled_at`.

| Перехід | Хто й за якої умови | Де |
|---|---|---|
| → PLANNED | лікар: новий план або призначення | `treatment_schedule.generate` (з `treatment_plans.create_plan`, `add_prescription`) |
| → PLANNED | лікар змінив призначення: майбутні процедури заново | `treatment_schedule.regenerate` (з `treatment_plans.update_prescription`) |
| → PLANNED | система: пропуск із «додати в кінець курсу» — одна нова процедура | `treatment_schedule.append_missed` (з `_sync_missed`) |
| PLANNED → DONE, PLANNED → SKIPPED | відмічає: на сайті; власник — і кнопками в Telegram (нагадування `PROCEDURE_DUE` і `UNMARKED_DOSES`) | `treatment_schedule.mark` (з `telegram.handle_callback`) |
| DONE ↔ SKIPPED | відмічає, виправлення; SKIPPED → DONE — лише якщо додану замість неї ще не відмічено | `treatment_schedule.mark` |
| DONE → PLANNED, SKIPPED → PLANNED | відмічає: «скасувати відмітку»; додана замість пропущеної зникає | `treatment_schedule.mark`, `remove_appended` |
| PLANNED → CANCELLED | лікар скасував план або завершив достроково | `treatment_schedule.cancel_unmarked` (з `treatment_plans.update_plan`) |
| PLANNED → видалено | лікар змінив призначення (майбутні PLANNED замінюються); видалив призначення чи план без відміток; знято пропуск — додана процедура зникає | `treatment_schedule.regenerate`, `treatment_plans.delete_prescription`, `delete_plan`, `treatment_schedule.remove_appended` |

Відмітки змінюють і стан плану: остання відмітка завершує план (`COMPLETED`), скасована — повертає його в `ACTIVE` (`treatment_schedule.sync_status`).

### Процедура без відмітки

Стан лишається `PLANNED`, переходу немає; на діаграмі — примітка біля стану.

| Ситуація | Що відбувається | Де |
|---|---|---|
| «вдома», минуло 3 год (`UNMARKED_GRACE`), правило призначення ввімкнено | доза входить у серію невідмічених; DONE чи SKIPPED обриває серію, CANCELLED пропускається | `unmarked_alerts.series` |
| серія ≥ порогу (`unmarked_threshold`, 1–3), про неї ще не сповіщали | одне нагадування `UNMARKED_DOSES` в увімкнені канали власника, банер на головній; `unmarked_alert_sent_for` — найновіша доза серії | `unmarked_alerts.run` (планувальник, раз на 15 хв) |
| усі дози серії відмічено до надсилання | нагадування скасовується («Дози вже відмічено») | `reminders.deliver` |
| «вдома», минув день | у плані лікування — «не відмічено»; у «Потребують дій» лікаря не потрапляє | `ProcedureList` (frontend) |
| «у клініці», минуло 24 год | у «Потребують дій» і дзвіночку лікаря | `patients._unmarked` (`attention`, `attention_items`) |
