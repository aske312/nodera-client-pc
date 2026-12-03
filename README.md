# Nodera Client PC

[English](#en) · [Русский](#ru)

## EN

A Windows desktop client for Mihomo subscriptions, with TUN (VPN) and Proxy modes.

**Requirements:** Windows 10/11 x64 and administrator rights for installation.
Recommended: 2 CPU cores, 4 GB RAM and 1 GB free disk space for installation and
updates. The installed application occupies about 225 MB.

**Install and connect:**

1. Download [Nodera-Setup.exe](https://github.com/aske312/nodera-client-pc/releases/latest/download/Nodera-Setup.exe), run it and follow the installer.
2. Open Nodera, click **+** and paste the HTTPS subscription URL supplied by your provider.
3. Select a server in **Connections** and connect from the main screen. Choose TUN (VPN) or Proxy in **Settings → Application**.

If Windows blocks installation, check **Windows Security → Protection history**
and compare the file's SHA-256 with the checksum in the [official release](https://github.com/aske312/nodera-client-pc/releases/latest).

**Update:** open **About → Updates**, check for a new client version, download it
and choose **Install Nodera**. Mihomo and routing databases update at the next
connection. Existing users of `aske312/NoderaClient` can install the transition
release **0.0.14** through their current updater; later client updates come from
this repository.

[Development](docs/DEVELOPMENT.md) · [PRO subscription verification](docs/pro-subscription-verification.md) · [MIT](LICENSE)

## RU

Клиент Windows для подписок Mihomo с режимами TUN (VPN) и Proxy.

**Требования:** Windows 10/11 x64 и права администратора для установки.
Рекомендуется 2 ядра процессора, 4 ГБ RAM и 1 ГБ свободного места для установки
и обновлений. Установленное приложение занимает около 225 МБ.

**Установка и подключение:**

1. Скачайте [Nodera-Setup.exe](https://github.com/aske312/nodera-client-pc/releases/latest/download/Nodera-Setup.exe), запустите установщик и следуйте его указаниям.
2. Откройте Nodera, нажмите **+** и вставьте HTTPS-ссылку на подписку от своего поставщика.
3. Выберите сервер в разделе **Подключения** и подключитесь с главного экрана. Режим TUN (VPN) или Proxy выбирается в **Настройки → Приложение**.

Если Windows блокирует установку, проверьте **Безопасность Windows → Журнал защиты**
и сверьте SHA-256 файла с контрольной суммой в [официальном релизе](https://github.com/aske312/nodera-client-pc/releases/latest).

**Обновление:** откройте **О программе → Обновления**, проверьте новую версию клиента,
загрузите её и выберите **Установить Nodera**. Mihomo и базы маршрутизации обновятся
при следующем подключении. Пользователи прежнего `aske312/NoderaClient` устанавливают
переходную версию **0.0.14** через своё штатное обновление; дальнейшие версии клиента
поступают из этого репозитория.

[Разработка](docs/DEVELOPMENT.md) · [Проверка PRO-подписок](docs/pro-subscription-verification.md) · [MIT](LICENSE)
