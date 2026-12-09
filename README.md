<div align="center">

# 🖥️ Nodera Client PC

### Mihomo subscriptions · Windows desktop

TUN (VPN) · Proxy · Subscription profiles

![Windows](https://img.shields.io/badge/Windows-10%20%2F%2011-0078D4?style=flat-square) ![Architecture](https://img.shields.io/badge/Architecture-x64-6B7280?style=flat-square) ![Modes](https://img.shields.io/badge/Modes-TUN%20%2B%20Proxy-8B5CF6?style=flat-square) [![License](https://img.shields.io/badge/License-MIT-2563EB?style=flat-square)](LICENSE)

[English](#en) · [Русский](#ru) · [📚 Documentation](docs/README.md) · [📦 Releases](https://github.com/aske312/nodera-client-pc/releases/latest)

</div>

---

## EN

A Windows desktop client for Mihomo subscriptions, with TUN (VPN) and Proxy modes.

**Requirements:** Windows 10/11 x64 and administrator rights for installation.
Recommended: 2 CPU cores, 4 GB RAM and 1 GB free disk space for installation and
updates. The installed application occupies about 225 MB.

### ✨ At a glance

| Feature | Use |
| --- | --- |
| 🔗 Subscriptions | Import a provider subscription by HTTPS URL |
| 🧭 Connection modes | Choose TUN (VPN) or Proxy |
| 🛡️ PRO verification | Verify signed PRO subscriptions and pin server identity |

<a id="en-install"></a>

### 🚀 Install and connect

1. Download [Nodera-Setup.exe](https://github.com/aske312/nodera-client-pc/releases/latest/download/Nodera-Setup.exe), run it and follow the installer.
2. Open Nodera, click **+** and paste the HTTPS subscription URL supplied by your provider.
3. Select a server in **Connections** and connect from the main screen. Choose TUN (VPN) or Proxy in **Settings → Application**.

Use an HTTPS URL returning Mihomo YAML, not an AWG `.conf`, sing-box JSON or raw
`vless://` link. TUN and Proxy have different traffic scope: applications must
use the system proxy in Proxy mode. A PRO badge confirms the subscription proof,
not connection availability. A failed refresh of a pinned PRO identity preserves
the previous accepted configuration; ask the administrator to check the server
key instead of removing the identity check.

If Windows blocks installation, check **Windows Security → Protection history**
and compare the file's SHA-256 with the checksum in the [official release](https://github.com/aske312/nodera-client-pc/releases/latest).

[Development](docs/DEVELOPMENT.md) · [Versions](docs/VERSIONING.md) · [PRO subscription verification](docs/pro-subscription-verification.md) · [MIT](LICENSE)

---

## RU

Клиент Windows для подписок Mihomo с режимами TUN (VPN) и Proxy.

**Требования:** Windows 10/11 x64 и права администратора для установки.
Рекомендуется 2 ядра процессора, 4 ГБ RAM и 1 ГБ свободного места для установки
и обновлений. Установленное приложение занимает около 225 МБ.

### ✨ Возможности

| Возможность | Назначение |
| --- | --- |
| 🔗 Подписки | Импорт подписки поставщика по HTTPS-ссылке |
| 🧭 Режимы подключения | Выбор TUN (VPN) или Proxy |
| 🛡️ Проверка PRO | Проверка подписанных PRO-подписок и закрепление ключа сервера |

<a id="ru-install"></a>

### 🚀 Установка и подключение

1. Скачайте [Nodera-Setup.exe](https://github.com/aske312/nodera-client-pc/releases/latest/download/Nodera-Setup.exe), запустите установщик и следуйте его указаниям.
2. Откройте Nodera, нажмите **+** и вставьте HTTPS-ссылку на подписку от своего поставщика.
3. Выберите сервер в разделе **Подключения** и подключитесь с главного экрана. Режим TUN (VPN) или Proxy выбирается в **Настройки → Приложение**.

Используйте HTTPS URL с Mihomo YAML, а не AWG `.conf`, JSON sing-box или отдельную
ссылку `vless://`. В режиме Proxy приложения должны использовать системный прокси;
охват трафика отличается от TUN. Метка PRO подтверждает подпись подписки, а не
доступность подключения. При ошибке обновления закреплённой PRO-идентичности
сохраняется прежняя принятая конфигурация; попросите администратора проверить
ключ сервера вместо отключения проверки.

Если Windows блокирует установку, проверьте **Безопасность Windows → Журнал защиты**
и сверьте SHA-256 файла с контрольной суммой в [официальном релизе](https://github.com/aske312/nodera-client-pc/releases/latest).

[Разработка](docs/DEVELOPMENT.md) · [Версии](docs/VERSIONING.md) · [Проверка PRO-подписок](docs/pro-subscription-verification.md) · [MIT](LICENSE)
