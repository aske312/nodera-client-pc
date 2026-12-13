"""One visible disclosure before default-on statistics can leave the client."""

from dataclasses import replace

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QHBoxLayout, QPushButton

from nodera.client_reports import NOTICE_VERSION, enabled
from nodera.modals import AppDialog
from nodera.widgets import label

NOTICE_TEXT = (
    "Серверу вашей активной PRO-подписки передаются объём трафика, число соединений, "
    "состояние и ошибки подключения, версии Nodera и ядра, ID устройства и сведения о Windows. "
    "Адреса сайтов, процессы и тексты журналов не передаются.\n\n"
    "Отключить: Настройки → Сеть → «Передавать статистику серверу» → Сохранить."
)


class ReportingMixin:
    def showEvent(self, event):
        super().showEvent(event)
        QTimer.singleShot(0, self.show_reporting_notice)

    def show_reporting_notice(self):
        notice = getattr(self, "reporting_notice", None)
        if not enabled(self.profile, self.settings):
            if notice is not None:
                notice.close()
            return
        if (
            self.closing
            or not self.isVisible()
            or self.isMinimized()
            or self.settings.client_reports_notice_version >= NOTICE_VERSION
            or notice is not None
            and notice.isVisible()
        ):
            return
        notice = self.reporting_notice = AppDialog(self, "Статистика включена")
        notice.setFixedWidth(440)
        content = notice.content_layout()
        notice.message = label(NOTICE_TEXT, "modalDescription", True)
        content.addWidget(notice.message)
        row = QHBoxLayout()
        notice.disable_button = QPushButton("Отключить")
        notice.disable_button.clicked.connect(self.disable_reporting)
        row.addWidget(notice.disable_button)
        notice.settings_button = QPushButton("Настройки")
        notice.settings_button.clicked.connect(self.open_reporting_settings)
        row.addWidget(notice.settings_button)
        row.addStretch()
        notice.accept_button = QPushButton("Понятно")
        notice.accept_button.setObjectName("primary")
        notice.accept_button.clicked.connect(notice.accept)
        row.addWidget(notice.accept_button)
        content.addLayout(row)
        notice.show()
        # A hidden tray/autostart instance never passes this gate. Showing the
        # disclosure is enough: acknowledgement is not an extra opt-in prompt.
        settings = replace(self.settings, client_reports_notice_version=NOTICE_VERSION)
        try:
            self.store.save_settings(settings)
        except OSError:
            notice.message.setText(
                NOTICE_TEXT + "\n\nНе удалось сохранить уведомление. Отправка пока приостановлена."
            )
            return
        self.settings = settings
        self.report_client_state()

    def disable_reporting(self):
        if self.profile is None:
            return
        settings = replace(
            self.settings,
            client_reports={**self.settings.client_reports, self.profile.id: False},
        )
        try:
            self.store.save_settings(settings)
        except OSError:
            self.reporting_notice.message.setText(
                NOTICE_TEXT + "\n\nНе удалось сохранить отключение. Повторите попытку."
            )
            return
        self.settings = settings
        from nodera.settings_ui import refresh_report_settings

        refresh_report_settings(self, force=True)
        self.report_client_state()
        self.reporting_notice.accept()

    def open_reporting_settings(self):
        self.reporting_notice.accept()
        self.navigate(2)
        self.settings_tabs.setCurrentIndex(1)
        self.report_sharing.setFocus()
