import os, sys, json, tempfile, shutil
from pathlib import Path
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
runtime = Path(tempfile.mkdtemp(prefix="oleg-qt-smoke-"))
os.environ["LOCALAPPDATA"] = str(runtime / "Local")
os.environ["APPDATA"] = str(runtime / "Roaming")
os.environ["QTWEBENGINE_DISABLE_SANDBOX"] = "1"
(runtime / "Local").mkdir(parents=True, exist_ok=True)
(runtime / "Roaming").mkdir(parents=True, exist_ok=True)

QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts, True)
from app.ui.main_window import MainWindow

app = QApplication(sys.argv)
app.setApplicationName("Oleg UI Smoke Test")
window = MainWindow()
window.setMinimumSize(320, 480)
window.resize(1440, 960)
window.show()
page = window.web_app.view.page()
result = {"load_finished": False, "errors": []}

def finish(code=0):
    try:
        window.close()
    except Exception:
        pass
    app.exit(code)

def fail(message):
    result["errors"].append(message)
    (root / "qt_ui_smoke_dev6.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print("QT_UI_SMOKE_FAILED=" + message, flush=True)
    finish(1)

def check_home():
    js = """JSON.stringify((() => {
      const c=document.querySelector('#welcomeAvatarCanvas');
      if(!c) return {missing:true};
      const d=c.getContext('2d').getImageData(0,0,c.width,c.height).data;
      let lit=0; for(let i=3;i<d.length;i+=4) if(d[i]>12) lit++;
      return {title:document.title, canvas:!!c, litPixels:lit,
        avatar:document.querySelector('.welcome-hologram')?.dataset.avatar,
        qwebchannel:typeof QWebChannel, qtTransport:!!(window.qt && qt.webChannelTransport),
        navCount:document.querySelectorAll('.nav-item').length,
        toastText:document.querySelector('#toastStack')?.innerText || '',
        bg:getComputedStyle(document.body).backgroundColor};
    })())"""
    page.runJavaScript(js, on_home)

def on_home(raw):
    try:
        home=json.loads(raw)
        result["home"]=home
        if home.get("missing") or home.get("litPixels",0)<1000 or home.get("qwebchannel")!="function" or not home.get("qtTransport") or home.get("avatar")!="bald-male" or "Не удалось загрузить рабочее пространство" in home.get("toastText",""):
            return fail("Home bald hologram or Qt WebChannel not ready: "+str(home))
        window.grab().save(str(root / "dev6_home.png"))
        page.runJavaScript("document.querySelector('#voiceOverlay').classList.add('visible'); true", lambda _: QTimer.singleShot(700, check_voice))
    except Exception as exc:
        fail(str(exc))

def check_voice():
    js = """JSON.stringify((() => {
      const c=document.querySelector('#voiceCanvas');
      const d=c.getContext('2d').getImageData(0,0,c.width,c.height).data;
      let lit=0; for(let i=3;i<d.length;i+=4) if(d[i]>12) lit++;
      return {voiceCanvas:!!c,litPixels:lit,overlay:document.querySelector('#voiceOverlay').classList.contains('visible'),
        avatar:document.querySelector('#voiceOrbWrap')?.dataset.avatar};
    })())"""
    page.runJavaScript(js, on_voice)

def on_voice(raw):
    try:
        voice=json.loads(raw)
        result["voice"]=voice
        if voice.get("litPixels",0)<1000 or not voice.get("overlay") or voice.get("avatar")!="bald-male":
            return fail("Voice bald hologram not rendered: "+str(voice))
        window.grab().save(str(root / "dev6_voice.png"))
        window.resize(390, 844)
        QTimer.singleShot(350, check_mobile)
    except Exception as exc:
        fail(str(exc))

def check_mobile():
    js = """JSON.stringify((() => ({width:innerWidth,scrollWidth:document.documentElement.scrollWidth,
      heroWidth:document.querySelector('.welcome-hero').getBoundingClientRect().width,
      sidebarWidth:document.querySelector('.sidebar').getBoundingClientRect().width}))())"""
    page.runJavaScript(js, on_mobile)

def on_mobile(raw):
    try:
        mobile=json.loads(raw)
        result["mobile"]=mobile
        result["load_finished"]=True
        ok=mobile["scrollWidth"]<=mobile["width"]+2 and mobile["heroWidth"]>200 and mobile["sidebarWidth"]<=80
        (root / "qt_ui_smoke_dev6.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(result, ensure_ascii=False), flush=True)
        print("QT_UI_SMOKE_OK" if ok else "QT_UI_SMOKE_FAILED=mobile layout", flush=True)
        finish(0 if ok else 1)
    except Exception as exc:
        fail(str(exc))

def on_loaded(ok):
    if not ok:
        return fail("QWebEngine loadFinished=False")
    QTimer.singleShot(1400, check_home)

page.loadFinished.connect(on_loaded)
QTimer.singleShot(30000, lambda: fail("Qt WebEngine load timeout"))
exit_code = app.exec()
shutil.rmtree(runtime, ignore_errors=True)
sys.exit(exit_code)
