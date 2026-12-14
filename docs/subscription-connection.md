# Subscription connection

## EN

In **Settings → Application → Subscription download** (Загрузка подписок):

- **Automatic** uses the connected Nodera proxy, otherwise an enabled local
  Windows HTTP proxy, otherwise the current network.
- **Windows proxy** requires an enabled local HTTP proxy for HTTPS. Start your
  VPN's proxy first. PAC, SOCKS-only and remote proxies are not selected here.
- **Without HTTP proxy** uses the current network, including any active TUN VPN.

Save, then refresh the subscription. Windows proxy settings are only read;
existing bypass entries are respected. Certificate and PRO signature checks stay
enabled. An error preserves the accepted subscription. DNS/TCP, TLS, proxy and
response timeouts are distinguished; the network log never includes the secret link.
Compatibility with a particular packet-filtering tool still needs a test on that PC.

## RU

**Настройки → Приложение → Загрузка подписок**:

- **Автоматически**: через подключённый Nodera, иначе локальный HTTP-прокси
  Windows, иначе текущую сеть.
- **Прокси Windows**: сначала включите локальный HTTP-прокси в вашем VPN.
  PAC, только SOCKS и удалённые прокси здесь не выбираются.
- **Без HTTP-прокси**: текущая сеть, включая работающий TUN другого VPN.

Сохраните настройки и обновите подписку. При ошибке прежняя подписка сохраняется.
Текст ошибки различает DNS/TCP, TLS, прокси и ожидание ответа. Если проблема
остаётся, передайте поддержке этот текст и название программы для обхода блокировок.
