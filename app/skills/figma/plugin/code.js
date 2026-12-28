figma.showUI(__html__, { width: 340, height: 210, themeColors: true });

function summarizeDocument() {
  return {
    fileName: figma.root.name,
    currentPage: figma.currentPage.name,
    pages: figma.root.children.map(page => ({ id: page.id, name: page.name })),
    topLevelNodes: figma.currentPage.children.slice(0, 100).map(node => ({
      id: node.id, name: node.name, type: node.type,
      x: Math.round(node.x), y: Math.round(node.y),
      width: Math.round(node.width), height: Math.round(node.height)
    }))
  };
}


function collectDocumentImportIssues(document) {
  const issues = [];
  const layers = Array.isArray(document.layers) ? document.layers : [];
  const known = new Set(["frame", "group", "text", "image", "shape"]);
  for (const layer of layers) {
    if (!known.has(layer.kind)) issues.push({ layerId: layer.id, feature: "layer:" + layer.kind, reason: "Unsupported layer kind" });
    if (layer.mask_ids && layer.mask_ids.length) issues.push({ layerId: layer.id, feature: "masks", reason: "Mask import is not implemented in this plugin slice" });
    for (const effect of (layer.effects || [])) {
      if (effect.kind !== "drop_shadow") issues.push({ layerId: layer.id, feature: "effect:" + effect.kind, reason: "Effect is not supported by this importer" });
    }
    if (layer.blend_mode && layer.blend_mode !== "normal") issues.push({ layerId: layer.id, feature: "blend_mode:" + layer.blend_mode, reason: "Only normal blend mode is currently supported" });
    if (layer.kind === "image" && !(layer.metadata && layer.metadata.image_bytes_base64)) {
      issues.push({ layerId: layer.id, feature: "image_asset", reason: "Image layer has no embedded image_bytes_base64 payload" });
    }
  }
  return issues;
}

function decodeBase64Bytes(value) {
  const binary = atob(value);
  const bytes = new Uint8Array(binary.length);
  for (let index = 0; index < binary.length; index += 1) bytes[index] = binary.charCodeAt(index);
  return bytes;
}

function applyLayerGeometry(node, layer) {
  const transform = layer.transform || {};
  const width = Math.max(1, Math.min(10000, Number(transform.width) || 1));
  const height = Math.max(1, Math.min(10000, Number(transform.height) || 1));
  if (typeof node.resize === "function") node.resize(width, height);
  node.x = Number(transform.x) || 0;
  node.y = Number(transform.y) || 0;
  node.rotation = Number(transform.rotation) || 0;
  node.opacity = Math.max(0, Math.min(1, Number(layer.opacity ?? 1)));
  node.visible = layer.visible !== false;
  node.locked = layer.locked === true;
}

function parseHexColor(value) {
  const match = /^#?([0-9a-f]{6})$/i.exec(String(value || ""));
  if (!match) return { r: 0.94, g: 0.94, b: 0.94 };
  const number = parseInt(match[1], 16);
  return { r: ((number >> 16) & 255) / 255, g: ((number >> 8) & 255) / 255, b: (number & 255) / 255 };
}

async function importDocumentGraph(document, strict = true) {
  if (!document || !Number.isInteger(document.width) || !Number.isInteger(document.height) ||
      document.width < 1 || document.height < 1 || !Array.isArray(document.layers)) {
    throw new Error("Некорректная структура EditableDocument.");
  }
  const issues = collectDocumentImportIssues(document);
  if (strict && issues.length) {
    return { imported: false, strict: true, issues, createdNodeIds: [], message: "Импорт остановлен: обнаружены неподдерживаемые возможности." };
  }

  const childrenByParent = new Map();
  for (const layer of document.layers) {
    const key = layer.parent_id || "__root__";
    if (!childrenByParent.has(key)) childrenByParent.set(key, []);
    childrenByParent.get(key).push(layer);
  }
  for (const items of childrenByParent.values()) items.sort((a, b) => (a.z_index || 0) - (b.z_index || 0));

  const created = [];
  const importedIds = [];
  const skippedIds = new Set(issues.map(issue => issue.layerId));
  const root = figma.createFrame();
  root.name = String(document.name || "Oleg imported document").slice(0, 120);
  root.resize(Math.min(10000, document.width), Math.min(10000, document.height));
  root.fills = [];
  figma.currentPage.appendChild(root);
  created.push(root);

  function makeDropShadows(layer, node) {
    const effects = [];
    for (const effect of (layer.effects || [])) {
      if (effect.kind !== "drop_shadow" || effect.enabled === false) continue;
      const p = effect.parameters || {};
      const color = parseHexColor(p.color || "#000000");
      effects.push({
        type: "DROP_SHADOW", visible: true, blendMode: "NORMAL",
        color: { ...color, a: Math.max(0, Math.min(1, Number(p.opacity ?? 0.25))) },
        offset: { x: Number(p.offset_x) || 0, y: Number(p.offset_y) || 4 },
        radius: Math.max(0, Number(p.blur) || 8),
        spread: Number(p.spread) || 0
      });
    }
    if (effects.length) node.effects = effects;
  }

  async function buildLayer(layer, parent) {
    if (skippedIds.has(layer.id)) return null;
    let node;
    if (layer.kind === "group") {
      const nested = [];
      for (const child of (childrenByParent.get(layer.id) || [])) {
        const createdChild = await buildLayer(child, parent);
        if (createdChild) nested.push(createdChild);
      }
      if (!nested.length) return null;
      node = figma.group(nested, parent);
      node.name = String(layer.name || "Group").slice(0, 120);
    } else if (layer.kind === "frame") {
      node = figma.createFrame();
      node.name = String(layer.name || "Frame").slice(0, 120);
      parent.appendChild(node);
      created.push(node);
      const color = parseHexColor(layer.metadata && layer.metadata.fill_color);
      node.fills = layer.metadata && layer.metadata.transparent === true ? [] : [{ type: "SOLID", color }];
      for (const child of (childrenByParent.get(layer.id) || [])) await buildLayer(child, node);
    } else if (layer.kind === "text") {
      const fontSize = Math.max(8, Math.min(240, Number(layer.metadata && layer.metadata.font_size) || 24));
      const fontName = { family: "Inter", style: "Regular" };
      await figma.loadFontAsync(fontName);
      node = figma.createText();
      node.name = String(layer.name || "Text").slice(0, 120);
      node.fontName = fontName;
      node.characters = String(layer.text || "");
      node.fontSize = fontSize;
      parent.appendChild(node);
    } else if (layer.kind === "shape") {
      node = layer.metadata && layer.metadata.shape === "ellipse" ? figma.createEllipse() : figma.createRectangle();
      node.name = String(layer.name || "Shape").slice(0, 120);
      const color = parseHexColor(layer.metadata && layer.metadata.fill_color);
      node.fills = [{ type: "SOLID", color }];
      parent.appendChild(node);
    } else if (layer.kind === "image") {
      const bytes = decodeBase64Bytes(layer.metadata.image_bytes_base64);
      const image = figma.createImage(bytes);
      node = figma.createRectangle();
      node.name = String(layer.name || "Image").slice(0, 120);
      node.fills = [{ type: "IMAGE", imageHash: image.hash, scaleMode: "FIT" }];
      parent.appendChild(node);
    } else {
      return null;
    }
    if (layer.kind !== "group") applyLayerGeometry(node, layer);
    makeDropShadows(layer, node);
    if (layer.kind !== "frame") created.push(node);
    importedIds.push(layer.id);
    return node;
  }

  try {
    for (const layer of (childrenByParent.get("__root__") || [])) await buildLayer(layer, root);
  } catch (error) {
    for (const node of created.reverse()) {
      try { node.remove(); } catch (_) {}
    }
    throw error;
  }
  return {
    imported: true, strict, documentId: document.id, rootNodeId: root.id,
    createdNodeIds: created.map(node => node.id), importedLayerIds: importedIds,
    skippedLayerIds: [...skippedIds], issues,
    message: issues.length ? "Импорт выполнен частично; проверьте список неподдерживаемых элементов." : "Структура импортирована."
  };
}

async function execute(command) {
  const args = command.args || {};
  if (command.op === "get_document_summary") return summarizeDocument();
  if (command.op === "import_document_graph") return importDocumentGraph(args.document, args.strict !== false);

  if (command.op === "create_frame") {
    const name = String(args.name || "Oleg Frame").slice(0, 120);
    const width = Math.max(1, Math.min(10000, Number(args.width) || 800));
    const height = Math.max(1, Math.min(10000, Number(args.height) || 600));
    const frame = figma.createFrame();
    frame.name = name;
    frame.resize(width, height);
    frame.x = Math.max(0, ...figma.currentPage.children.filter(n => n.id !== frame.id).map(n => n.x + n.width)) + 80;
    frame.y = 80;
    frame.fills = [{ type: "SOLID", color: { r: 1, g: 1, b: 1 } }];
    return { createdNodeIds: [frame.id], name: frame.name, width: frame.width, height: frame.height };
  }

  if (command.op === "create_text") {
    const content = String(args.text || "").slice(0, 4000);
    if (!content) throw new Error("Текст не может быть пустым.");
    const fontName = { family: "Inter", style: "Regular" };
    await figma.loadFontAsync(fontName);
    const node = figma.createText();
    node.name = String(args.name || "Oleg Text").slice(0, 120);
    node.fontName = fontName;
    node.characters = content;
    node.fontSize = Math.max(8, Math.min(240, Number(args.fontSize) || 24));
    node.x = Math.max(0, ...figma.currentPage.children.filter(n => n.id !== node.id).map(n => n.x + n.width)) + 80;
    node.y = 80;
    return { createdNodeIds: [node.id], name: node.name, characters: node.characters.length };
  }

  if (command.op === "create_rectangle") {
    const node = figma.createRectangle();
    node.name = String(args.name || "Oleg Rectangle").slice(0, 120);
    node.resize(Math.max(1, Math.min(10000, Number(args.width) || 240)),
      Math.max(1, Math.min(10000, Number(args.height) || 160)));
    node.x = Math.max(0, ...figma.currentPage.children.filter(n => n.id !== node.id).map(n => n.x + n.width)) + 80;
    node.y = 80;
    const color = args.color || { r: 0.2, g: 0.45, b: 0.8 };
    node.fills = [{ type: "SOLID", color: {
      r: Math.max(0, Math.min(1, Number(color.r) || 0)),
      g: Math.max(0, Math.min(1, Number(color.g) || 0)),
      b: Math.max(0, Math.min(1, Number(color.b) || 0))
    }}];
    return { createdNodeIds: [node.id], name: node.name, width: node.width, height: node.height };
  }
  throw new Error("Операция не поддерживается плагином Олега.");
}

figma.ui.onmessage = async message => {
  if (message.type !== "execute") return;
  try {
    const result = await execute(message.command);
    figma.ui.postMessage({ type: "result", id: message.command.id, result });
  } catch (error) {
    figma.ui.postMessage({ type: "result", id: message.command.id, error: String(error && error.message || error) });
  }
};
