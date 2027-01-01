from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QLabel,
    QRadioButton,
    QVBoxLayout,
    QWidget,
)

from app.agents.figma.export_selection import (
    EXPORT_FORMATS,
    ExportSelection,
    ProductCardExportFormat,
)


_FORMAT_LABELS = {
    ProductCardExportFormat.FIGMA: "Проект Figma",
    ProductCardExportFormat.JPEG: "JPEG",
    ProductCardExportFormat.PNG: "PNG",
    ProductCardExportFormat.PSD: "PSD — многослойный",
}


class ProductCardExportDialog(QDialog):
    """Modal format picker shown after the product-card design is approved."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Формат результата")
        self.setModal(True)
        self.setMinimumWidth(440)

        layout = QVBoxLayout(self)
        heading = QLabel("В каком формате подготовить результат?")
        heading.setWordWrap(True)
        heading.setStyleSheet("font-size: 18px; font-weight: 600;")
        layout.addWidget(heading)

        hint = QLabel(
            "Для Figma и PSD Олег должен сохранить редактируемую структуру, "
            "а не сводить макет в один слой."
        )
        hint.setWordWrap(True)
        layout.addWidget(hint)

        self._buttons = QButtonGroup(self)
        self._radios: dict[ProductCardExportFormat, QRadioButton] = {}
        self._details = QLabel()
        self._details.setWordWrap(True)

        for export_format in EXPORT_FORMATS:
            radio = QRadioButton(_FORMAT_LABELS[export_format])
            radio.setProperty("exportFormat", export_format.value)
            self._buttons.addButton(radio)
            self._radios[export_format] = radio
            layout.addWidget(radio)
            radio.toggled.connect(
                lambda checked, selected=export_format: self._update_details(selected)
                if checked
                else None
            )

        self._transparent = QCheckBox("Сохранить прозрачный фон (PNG)")
        self._transparent.setChecked(False)
        self._transparent.setEnabled(False)
        layout.addWidget(self._transparent)

        self._radios[ProductCardExportFormat.FIGMA].setChecked(True)
        layout.addWidget(self._details)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self._update_details(ProductCardExportFormat.FIGMA)

    def _update_details(self, export_format: ProductCardExportFormat) -> None:
        self._details.setText(ExportSelection(export_format).description)
        is_png = export_format == ProductCardExportFormat.PNG
        self._transparent.setEnabled(is_png)
        if not is_png:
            self._transparent.setChecked(False)

    def selection(self) -> ExportSelection:
        checked = self._buttons.checkedButton()
        if checked is None:
            raise RuntimeError("No export format has been selected")
        value = checked.property("exportFormat")
        export_format = ProductCardExportFormat(value)
        return ExportSelection(
            export_format,
            transparent_background=(
                self._transparent.isChecked()
                and export_format == ProductCardExportFormat.PNG
            ),
        )


def choose_product_card_export(parent: QWidget | None = None) -> ExportSelection | None:
    """Return the chosen format, or None when the user cancels the modal."""
    dialog = ProductCardExportDialog(parent)
    if dialog.exec() != QDialog.DialogCode.Accepted:
        return None
    return dialog.selection()
