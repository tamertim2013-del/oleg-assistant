from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class ProductCardExportFormat(StrEnum):
    FIGMA = "figma"
    JPEG = "jpeg"
    PNG = "png"
    PSD = "psd"


@dataclass(frozen=True, slots=True)
class ExportSelection:
    """User-selected delivery format and its non-negotiable fidelity needs."""

    format: ProductCardExportFormat
    transparent_background: bool = False

    def __post_init__(self) -> None:
        if self.transparent_background and self.format != ProductCardExportFormat.PNG:
            raise ValueError("transparent background is currently available only for PNG")

    @property
    def editable_project(self) -> bool:
        return self.format in {ProductCardExportFormat.FIGMA, ProductCardExportFormat.PSD}

    @property
    def preserve_layers(self) -> bool:
        return self.editable_project

    @property
    def preserve_effects(self) -> bool:
        return self.editable_project

    @property
    def preserve_masks(self) -> bool:
        return self.editable_project

    @property
    def preserve_transparency(self) -> bool:
        return self.format in {
            ProductCardExportFormat.FIGMA,
            ProductCardExportFormat.PNG,
            ProductCardExportFormat.PSD,
        }

    @property
    def description(self) -> str:
        return {
            ProductCardExportFormat.FIGMA: (
                "Редактируемый проект Figma: фреймы, именованные слои, группы, "
                "текст, изображения, маски и все применённые эффекты."
            ),
            ProductCardExportFormat.JPEG: (
                "Готовое растровое изображение JPEG. Слои и эффекты объединяются."
            ),
            ProductCardExportFormat.PNG: (
                "Растровое изображение PNG без потерь; можно сохранить прозрачный фон."
            ),
            ProductCardExportFormat.PSD: (
                "Многослойный документ Photoshop: именованные слои и группы, "
                "маски, прозрачность и все применённые эффекты. Неподдерживаемые "
                "эффекты сохраняются отдельными визуально точными слоями-оверлеями."
            ),
        }[self.format]


EXPORT_FORMATS = tuple(ProductCardExportFormat)
