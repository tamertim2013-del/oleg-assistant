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

async function execute(command) {
  const args = command.args || {};
  if (command.op === "get_document_summary") return summarizeDocument();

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
