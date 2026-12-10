[🏠 Nodera Client PC](../README.md) · [📚 Documentation / Документация](README.md)

---

# PC application versions

## EN

`nodera/__init__.py` is the single source of the stable application version.
The adoption baseline below is historical; read that file for the current version.
Use [SemVer](https://semver.org/): incompatible changes increment major, compatible
features increment minor, and compatible fixes increment patch. Minor/major bumps
reset the following fields. Mihomo, routing databases, Git revisions and build
timestamps have independent identities; none increments the application version.

The compatibility contract covers saved settings/subscriptions, installation
identity and paths, supported subscription formats and authenticated PRO server
requests. Preserve existing data, provide migrations where needed, and document
any incompatible change. Security fixes may reject invalid or untrusted input.

### Adoption baseline: 1.7.3

This is a retrospective classification of delivered changes, using the first
public application as the counting baseline `1.0.0`. It is an explicit adoption
decision, not a claim that historical `0.0.x` releases had these versions or a
mathematical result required by SemVer. Existing tags and assets remain unchanged.
Evidence: [old published releases](https://github.com/aske312/NoderaClient/releases),
their release notes and the preserved source history.

| Historical release | Equivalent baseline | Delivered change |
| --- | --- | --- |
| 0.0.1 | 1.0.0 | Initial Windows client: TUN/Proxy, subscriptions, routes, updater |
| 0.0.2 | 1.1.0 | Windows/tray autostart and installer improvements |
| 0.0.4 | 1.2.0 | Background updates, new installer and expanded interface/monitoring |
| 0.0.6 | 1.3.0 | Subscription activation, connect at startup and PRO selection options |
| 0.0.7 | 1.4.0 | Route health, update notifications, subscription status and diagnostics |
| 0.0.8 (withdrawn) | 1.5.0 candidate | Per-server PRO keys; installer packaging failed |
| 0.0.9 | 1.5.0 | First retained stable delivery of per-server keys, repaired installer |
| 0.0.10 | 1.6.0 | Independent core/database updates, recovery and subscription rollback |
| 0.0.11 | 1.6.1 | Preserve active connections during route health checks |
| 0.0.12 | 1.7.0 | Optional PRO reports, unified updates and network settings |
| 0.0.13 | 1.7.1 | Windows port/startup fixes; bundled core updated independently |
| 0.0.14 | 1.7.2 | Compatible migration to the new update repository |
| Current adoption | 1.7.3 | Correct release identities, promotion checks and installer links |

`0.0.3` and `0.0.5` have source notes but no separate published release in the
old repository. Their features are counted when delivered in `0.0.4` / `0.0.6`.
The withdrawn `0.0.8` is not counted as an additional successful stable release.
This baseline does not certify old releases or installation/TUN behavior.

### Preparing the next version

On `pc-test`, explicitly run `python scripts/release_version.py --bump patch`
(`minor`, `major`, or a higher `X.Y.Z` also work), update release notes and commit.
`python scripts/release_version.py` prints the next `vX.Y.Z-rc.N` plan. A changed
Git tree requires a new candidate number; identical trees reuse the same identity.
An existing stable tag cannot identify changed code. No commit-count versioning.

Use the central [312.net release process](https://github.com/aske312/312.net/blob/controller/docs/RELEASES.md)
from `pc-test`. Full Windows checks and frozen installer verification precede
publication of the immutable prerelease. A draft is insufficient for promotion.
Merge the exact candidate tree into `pc-prod` without editing it;
`python scripts/release_version.py --channel production` selects `vX.Y.Z`.
The production run requires the matching published candidate with installer
and checksum before publishing stable. Never move or overwrite tags
or released assets; changed content requires a new application version.

The installer and About display carry `X.Y.Z-rc.N` for candidates; numeric Windows
file fields keep `X.Y.Z.0`. Python package metadata keeps stable `X.Y.Z`.
Candidates are installed manually. The stable updater rejects prerelease assets
and can replace a running RC with its final stable version. Publication and
installation remain separate operations.

## RU

Источник версии — `nodera/__init__.py`. SemVer: несовместимость / новые возможности /
исправления. База принятия SemVer `1.7.3` — явно выбранная реконструкция по опубликованной истории;
обоснование приведено в таблице. Старые теги и файлы не переименовываются.

Разработка — `pc-test`, кандидаты — `vX.Y.Z-rc.N`, стабильная ветка — `pc-prod`.
Стабильный выпуск требует опубликованного кандидата с точно тем же Git-деревом,
установщиком и контрольной суммой. Локальная сборка и публикация координируются из `312.net`. Изменённый код
не может повторно использовать стабильную версию. Версии ядра и баз независимы.
