# Connection statistics

## EN

Statistics are enabled by default for verified PRO subscriptions whose server
supports reports. On first opening Nodera shows what is collected and how to
disable it; automatic sending waits until that notice has been shown.

Reports use HTTPS through Relay nodes declared by the verified subscription.
Without an active Relay route, sending waits; there is no direct fallback.
Older subscriptions need a refresh from a server supporting Relay report delivery.

The subscription server receives traffic counters, connection events, the device
ID and Windows/client/core versions. Supported servers also receive connection
state and technical error codes. Website addresses, process names and raw logs
are excluded.

Choose **Disable** in the notice, or **Settings → Network → Send statistics to
server → off → Save**. This applies to the active subscription. A previously
saved disabled setting remains disabled after updating.

## RU

Отчёты передаются по HTTPS через Relay-узлы из проверенной подписки.
Без активного маршрута через Relay отправка ожидает подключения, прямого обхода нет.
Старую подписку нужно обновить с сервера, поддерживающего этот способ отправки.

Статистика включена по умолчанию для проверенных PRO-подписок с поддержкой отчётов.
При первом открытии появляется уведомление о данных и способе отключения.
До показа уведомления автоматическая отправка не начинается.

Сервер подписки получает счётчики трафика, события подключения, ID устройства
и версии Windows, Nodera и ядра. При поддержке сервера — также состояние
подключения и коды технических ошибок. Адреса сайтов, имена процессов и полные
журналы не отправляются.

Нажмите **Отключить** в уведомлении или откройте **Настройки → Сеть**, выключите
**Передавать статистику серверу** и нажмите **Сохранить**. Настройка действует
для активной подписки. Ранее сохранённое отключение сохраняется после обновления.
