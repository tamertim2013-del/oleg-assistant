"""Product-card design foundation compatible with Figma SVG import."""
from app.agents.figma.photo_intake import ProductPhotoAnalysis, ProductPhotoAnalyzer, inspect_product_photo
from app.agents.figma.product_card import ProductCardSpec, render_product_card_png, render_product_card_svg
from app.agents.figma.raster_export import render_product_card_jpeg, render_product_card_raster
from app.agents.figma.export_result import export_selected_product_card, export_editable_svg_source
from app.agents.figma.workflow import create_product_card_from_photo, create_product_card_with_local_ollama
from app.agents.figma.format_export import ProductCardExportProfile, DEFAULT_PRODUCT_CARD_PROFILES, export_product_card_variants
from app.agents.figma.ollama_vision import OllamaProductPhotoAnalyzer
from app.agents.figma.export_selection import ExportSelection, ProductCardExportFormat, EXPORT_FORMATS
from app.agents.figma.export_dialog import ProductCardExportDialog, choose_product_card_export
from app.agents.figma.document_model import EditableDocument, DocumentLayer, DocumentAsset, LayerMask, LayerEffect, LayerKind, EffectKind, Transform, ExportCapability, ExportCapabilityReport

__all__ = ["ProductPhotoAnalysis", "ProductPhotoAnalyzer", "inspect_product_photo", "ProductCardSpec", "render_product_card_svg", "render_product_card_png", "create_product_card_from_photo", "OllamaProductPhotoAnalyzer", "create_product_card_with_local_ollama", "ProductCardExportProfile", "DEFAULT_PRODUCT_CARD_PROFILES", "export_product_card_variants", "ExportSelection", "ProductCardExportFormat", "EXPORT_FORMATS", "ProductCardExportDialog", "choose_product_card_export", "render_product_card_jpeg", "render_product_card_raster", "export_selected_product_card", "export_editable_svg_source", "EditableDocument", "DocumentLayer", "DocumentAsset", "LayerMask", "LayerEffect", "LayerKind", "EffectKind", "Transform", "ExportCapability", "ExportCapabilityReport"]
