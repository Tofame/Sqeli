"""
gui/setup_dialog.py — Built-in setup wizard to download Apache + MariaDB.
"""

from __future__ import annotations

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QProgressBar, QFrame, QWidget,
    QSizePolicy, QSpacerItem,
)
from PyQt6.QtCore import Qt, pyqtSlot
from PyQt6.QtGui import QFont

from pathlib import Path

from core.downloader import InstallWorker, VersionCheckWorker, BIN_ROOT


# ── Single service install card ───────────────────────────────────────────────

class ServiceInstallCard(QWidget):
    def __init__(self, service: str, display_name: str, subtitle: str, cfg: dict | None = None, parent=None):
        super().__init__(parent)
        self._service = service
        self._display_name = display_name
        self._cfg = cfg or {}
        self._worker: InstallWorker | None = None
        self._ver_worker: VersionCheckWorker | None = None
        self._queued = False
        self._installing = False
        self._up_to_date = False
        self.installed_payload: str | None = None   # binary path (or "bin|data")

        self.setObjectName("ServiceCard")
        self._build(display_name, subtitle)
        self._check_installed()

    @property
    def is_installed(self) -> bool:
        return self.installed_payload is not None

    @property
    def is_busy(self) -> bool:
        return self._queued or self._installing

    @property
    def is_up_to_date(self) -> bool:
        return self._up_to_date

    def _check_installed(self):
        """Checks if binary already exists on disk and marks card ready."""
        if self._service == "apache":
            cfg_bin = self._cfg.get("apache", {}).get("bin", "")
            if cfg_bin and Path(cfg_bin).exists():
                self._mark_installed(cfg_bin.replace("\\", "/"))
                return
            candidates = list(BIN_ROOT.glob("apache/*/bin/httpd.exe")) + list(BIN_ROOT.glob("apache/bin/httpd.exe"))
            if candidates and candidates[0].exists():
                self._mark_installed(str(candidates[0]).replace("\\", "/"))

        elif self._service == "mysql":
            cfg_bin = self._cfg.get("mysql", {}).get("bin", "")
            if cfg_bin and Path(cfg_bin).exists():
                datadir = self._cfg.get("mysql", {}).get("datadir", "") or str(Path(cfg_bin).parent.parent / "data")
                self._mark_installed(f"{cfg_bin.replace(chr(92), '/')}|{datadir.replace(chr(92), '/')}")
                return
            candidates = list(BIN_ROOT.glob("mysql/*/bin/mysqld.exe")) + list(BIN_ROOT.glob("mysql/bin/mysqld.exe"))
            if candidates and candidates[0].exists():
                mysqld = candidates[0]
                datadir = str(mysqld.parent.parent / "data")
                self._mark_installed(f"{str(mysqld).replace(chr(92), '/')}|{datadir.replace(chr(92), '/')}")

        elif self._service == "phpmyadmin":
            php_dir = BIN_ROOT / "php"
            pma_dir = BIN_ROOT / "phpmyadmin"
            if (php_dir / "php.exe").exists() and (pma_dir / "index.php").exists():
                self._mark_installed(str(pma_dir).replace("\\", "/"))

    def _mark_installed(self, payload: str):
        self.installed_payload = payload
        self._btn.setText("Checking updates…")
        self._btn.setEnabled(False)
        self._state_lbl.setText("✓ Installed")
        self._state_lbl.setStyleSheet("font-size: 11px; color: #22c55e;")
        self._start_version_check(payload)

    def _start_version_check(self, payload: str):
        self._ver_worker = VersionCheckWorker(self._service, payload, parent=self)
        self._ver_worker.checked.connect(self._on_version_checked)
        self._ver_worker.start()

    @pyqtSlot(str, str, bool)
    def _on_version_checked(self, installed: str, latest: str, up_to_date: bool):
        if self._installing or self._queued:
            return
        if up_to_date:
            self._up_to_date = True
            ver_suffix = f" ({installed})" if installed else ""
            self._btn.setText(f"✓  Already up to date{ver_suffix}")
            self._btn.setEnabled(False)
            self._state_lbl.setText("✓ Up to date")
            self._state_lbl.setStyleSheet("font-size: 11px; color: #22c55e;")
        else:
            self._up_to_date = False
            if installed and latest:
                self._btn.setText(f"↻  Update ({installed} → {latest})")
                self._state_lbl.setText("Update available")
                self._state_lbl.setStyleSheet("font-size: 11px; color: #f59e0b;")
            else:
                self._btn.setText(f"↻  Update {self._display_name}")
                self._state_lbl.setText("✓ Ready")
                self._state_lbl.setStyleSheet("font-size: 11px; color: #22c55e;")
            self._btn.setEnabled(True)
        dlg = self._find_dialog()
        if dlg:
            dlg._refresh_buttons()

    def _build(self, name: str, subtitle: str):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(14, 12, 14, 12)
        outer.setSpacing(6)

        # Header row
        header = QHBoxLayout()
        name_lbl = QLabel(name)
        name_lbl.setObjectName("ServiceName")
        header.addWidget(name_lbl)
        header.addItem(QSpacerItem(0, 0, QSizePolicy.Policy.Expanding))

        self._state_lbl = QLabel("Not installed")
        self._state_lbl.setStyleSheet("font-size: 11px; color: #4a4f6a;")
        header.addWidget(self._state_lbl)
        outer.addLayout(header)

        sub = QLabel(subtitle)
        sub.setObjectName("AppSubtitle")
        sub.setWordWrap(True)
        outer.addWidget(sub)

        # Progress bar
        self._bar = QProgressBar()
        self._bar.setRange(0, 100)
        self._bar.setValue(0)
        self._bar.setFixedHeight(6)
        self._bar.setTextVisible(False)
        self._bar.setStyleSheet(
            """
            QProgressBar {
                background: #1e2130; border-radius: 3px; border: none;
            }
            QProgressBar::chunk {
                background: qlineargradient(x1:0,y1:0,x2:1,y2:0,
                    stop:0 #00d4aa, stop:1 #7c3aed);
                border-radius: 3px;
            }
            """
        )
        self._bar.hide()
        outer.addWidget(self._bar)

        # Status text
        self._status_lbl = QLabel("")
        self._status_lbl.setStyleSheet("font-size: 11px; color: #6b7280;")
        self._status_lbl.hide()
        outer.addWidget(self._status_lbl)

        # Button
        self._btn = QPushButton(f"⬇  Install {name}")
        self._btn.setObjectName("BtnStart")
        self._btn.clicked.connect(self._request_install)
        outer.addWidget(self._btn)

    # ── Install ───────────────────────────────────────────────────────────────

    def _find_dialog(self) -> SetupDialog | None:
        parent = self.parent()
        while parent and not isinstance(parent, SetupDialog):
            parent = parent.parent()
        return parent

    def _request_install(self):
        dlg = self._find_dialog()
        if dlg is not None:
            dlg.enqueue_card(self)
        else:
            self.start_install()

    def mark_queued(self):
        self._queued = True
        self._btn.setEnabled(False)
        self._btn.setText("⏳  Queued…")
        self._state_lbl.setText("Queued")
        self._state_lbl.setStyleSheet("font-size: 11px; color: #f59e0b;")
        self._status_lbl.show()
        self._status_lbl.setStyleSheet("font-size: 11px; color: #6b7280;")
        self._status_lbl.setText("Waiting for current installation to finish…")

    def cancel_install(self):
        self._queued = False
        if self._worker is not None and self._worker.isRunning():
            self._worker.cancel()
            self._worker.wait(3000)

    def start_install(self):
        # Disconnect old worker signals if retrying
        if self._worker is not None:
            try:
                self._worker.progress.disconnect()
                self._worker.status.disconnect()
                self._worker.done.disconnect()
                self._worker.error.disconnect()
            except RuntimeError:
                pass

        self._queued = False
        self._installing = True
        self._btn.setEnabled(False)
        self._btn.setText("Installing…")
        self._bar.show()
        self._bar.setValue(0)
        self._status_lbl.show()
        self._status_lbl.setStyleSheet("font-size: 11px; color: #6b7280;")
        self._state_lbl.setText("Downloading…")
        self._state_lbl.setStyleSheet("font-size: 11px; color: #00d4aa;")

        self._worker = InstallWorker(self._service, parent=self)
        self._worker.progress.connect(self._on_progress)
        self._worker.status.connect(self._on_status)
        self._worker.done.connect(self._on_done)
        self._worker.error.connect(self._on_error)
        self._worker.start()

    @pyqtSlot(int)
    def _on_progress(self, pct: int):
        self._bar.setValue(pct)

    @pyqtSlot(str)
    def _on_status(self, msg: str):
        self._status_lbl.setText(msg)

    @pyqtSlot(str)
    def _on_done(self, payload: str):
        self._installing = False
        self._queued = False
        self._up_to_date = True
        self.installed_payload = payload
        self._bar.setValue(100)
        self._btn.setText("✓  Already up to date")
        self._btn.setObjectName("BtnStart")
        self._btn.setEnabled(False)
        self._state_lbl.setText("✓ Up to date")
        self._state_lbl.setStyleSheet("font-size: 11px; color: #22c55e;")
        self._status_lbl.setStyleSheet("font-size: 11px; color: #6b7280;")
        self._status_lbl.setText("Already up to date.")
        dlg = self._find_dialog()
        if dlg:
            dlg.on_card_finished(self)

    @pyqtSlot(str)
    def _on_error(self, msg: str):
        self._installing = False
        self._queued = False
        self._bar.hide()
        self._btn.setText("⚠  Retry")
        self._btn.setEnabled(True)
        self._state_lbl.setText("Failed")
        self._state_lbl.setStyleSheet("font-size: 11px; color: #ef4444;")
        self._status_lbl.setText(f"Error: {msg[:140]}")
        self._status_lbl.setStyleSheet("font-size: 11px; color: #ef4444;")
        dlg = self._find_dialog()
        if dlg:
            dlg.on_card_finished(self)


# ── Setup Dialog ──────────────────────────────────────────────────────────────

class SetupDialog(QDialog):
    """
    Modal wizard that downloads, extracts, and configures Apache + MariaDB.
    After both are installed it updates cfg in-place and calls accept().
    """

    def __init__(self, cfg: dict, parent=None):
        super().__init__(parent)
        self._cfg = cfg
        self._queue: list[ServiceInstallCard] = []
        self._active_card: ServiceInstallCard | None = None
        self.setWindowTitle("Sqeli — Auto Setup")
        self.setMinimumWidth(500)
        self.setWindowFlags(
            Qt.WindowType.Dialog | Qt.WindowType.WindowCloseButtonHint
        )
        self._build_ui()

    def showEvent(self, event):
        super().showEvent(event)
        # Center on screen
        from PyQt6.QtWidgets import QApplication
        screen = QApplication.primaryScreen().availableGeometry()
        self.move(
            screen.left() + (screen.width() - self.width()) // 2,
            screen.top() + (screen.height() - self.height()) // 2,
        )

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 20, 20, 20)
        root.setSpacing(14)

        # Title
        title = QLabel("Auto Setup")
        title.setFont(QFont("Segoe UI", 14, QFont.Weight.Bold))
        title.setStyleSheet("color: #00d4aa;")
        root.addWidget(title)

        desc = QLabel(
            "Sqeli will download, extract and configure Apache and MariaDB "
            "automatically into the <code>bin/</code> folder next to this app. "
            "No installer, no admin rights required."
        )
        desc.setWordWrap(True)
        desc.setStyleSheet("font-size: 12px; color: #9ca3af; line-height: 1.5;")
        root.addWidget(desc)

        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        root.addWidget(sep)

        # Apache card
        self._apache_card = ServiceInstallCard(
            "apache",
            "Apache HTTP Server",
            "Latest stable from Apache Lounge (Win64 VS17) — no VC++ runtimes needed.",
            cfg=self._cfg,
            parent=self,
        )
        root.addWidget(self._apache_card)

        # MySQL card
        self._mysql_card = ServiceInstallCard(
            "mysql",
            "MariaDB (MySQL-compatible)",
            "Latest stable MariaDB Win64 ZIP — drop-in MySQL replacement, smaller download.",
            cfg=self._cfg,
            parent=self,
        )
        root.addWidget(self._mysql_card)

        # phpMyAdmin card
        self._pma_card = ServiceInstallCard(
            "phpmyadmin",
            "phpMyAdmin + PHP 8",
            "Installs PHP 8 (Thread-Safe) & phpMyAdmin, automatically integrated into Apache.",
            cfg=self._cfg,
            parent=self,
        )
        root.addWidget(self._pma_card)

        self._cards = [self._apache_card, self._mysql_card, self._pma_card]

        sep2 = QFrame()
        sep2.setFrameShape(QFrame.Shape.HLine)
        root.addWidget(sep2)

        # Bottom row
        bottom = QHBoxLayout()
        self._install_all_btn = QPushButton("⬇  Install All")
        self._install_all_btn.setObjectName("BtnStart")
        self._install_all_btn.clicked.connect(self._install_all)
        bottom.addWidget(self._install_all_btn)

        bottom.addItem(QSpacerItem(0, 0, QSizePolicy.Policy.Expanding))

        self._close_btn = QPushButton("Close")
        self._close_btn.clicked.connect(self.reject)
        bottom.addWidget(self._close_btn)

        self._apply_btn = QPushButton("✓  Apply & Close")
        self._apply_btn.setObjectName("BtnStart")
        self._apply_btn.setEnabled(False)
        self._apply_btn.clicked.connect(self._apply)
        bottom.addWidget(self._apply_btn)

        root.addLayout(bottom)
        self._refresh_buttons()

    # ── Queue management ──────────────────────────────────────────────────────

    def _install_all(self):
        uninstalled = [c for c in self._cards if not c.is_installed and not c.is_busy]
        targets = uninstalled if uninstalled else [c for c in self._cards if not c.is_up_to_date and not c.is_busy]
        for card in targets:
            self.enqueue_card(card)

    def enqueue_card(self, card: ServiceInstallCard):
        if card.is_busy:
            return
        if self._active_card is None:
            self._active_card = card
            card.start_install()
        else:
            if card not in self._queue:
                self._queue.append(card)
                card.mark_queued()
        self._refresh_buttons()

    def on_card_finished(self, card: ServiceInstallCard):
        """Called by a card when its install succeeds or fails."""
        if self._active_card is card:
            self._active_card = None

        # Start next queued install, if any
        if self._queue:
            next_card = self._queue.pop(0)
            self._active_card = next_card
            next_card.start_install()

        self._refresh_buttons()

    def _refresh_buttons(self):
        busy = self._active_card is not None or bool(self._queue)
        remaining = [c for c in self._cards if not c.is_installed and not c.is_busy]

        if not remaining and not busy:
            if all(c.is_up_to_date for c in self._cards):
                self._install_all_btn.setText("✓  All Up to Date")
                self._install_all_btn.setEnabled(False)
            else:
                self._install_all_btn.setText("↻  Update All")
                self._install_all_btn.setEnabled(True)
        elif busy and not remaining:
            self._install_all_btn.setText("Updating…")
            self._install_all_btn.setEnabled(False)
        else:
            self._install_all_btn.setText("⬇  Install All")
            self._install_all_btn.setEnabled(True)

        core_ready = (
            self._apache_card.is_installed
            and self._mysql_card.is_installed
        )
        any_ready = any(c.is_installed for c in self._cards)

        if busy:
            self._apply_btn.setEnabled(False)
            self._apply_btn.setText("Installing…")
        elif core_ready:
            self._apply_btn.setEnabled(True)
            self._apply_btn.setText("✓  Apply & Close  (all ready)")
        elif any_ready:
            self._apply_btn.setEnabled(True)
            self._apply_btn.setText("✓  Apply & Close")
        else:
            self._apply_btn.setEnabled(False)
            self._apply_btn.setText("✓  Apply & Close")

    def _cancel_all(self):
        self._queue.clear()
        if self._active_card is not None:
            self._active_card.cancel_install()
            self._active_card = None

    def reject(self):
        self._cancel_all()
        super().reject()

    def closeEvent(self, event):
        self._cancel_all()
        super().closeEvent(event)

    def _apply(self):
        """Write discovered paths into cfg."""
        if self._apache_card.installed_payload:
            self._cfg.setdefault("apache", {})
            self._cfg["apache"]["bin"] = self._apache_card.installed_payload

        if self._mysql_card.installed_payload:
            # payload is "bin_path|data_dir"
            parts = self._mysql_card.installed_payload.split("|", 1)
            self._cfg.setdefault("mysql", {})
            self._cfg["mysql"]["bin"] = parts[0]
            if len(parts) > 1:
                self._cfg["mysql"]["datadir"] = parts[1]

        self.accept()
