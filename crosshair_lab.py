"""
crosshair_lab.py - Crosshair Lab by z4vek (v1.0)

Editor de miras para FPS: vista previa, perfiles JSON, overlay transparente,
atajos globales (Windows) y exportacion PNG/JSON. Funciones Pro con licencia.

Esta app solo dibuja una ventana transparente encima de la pantalla.
No toca la memoria ni los archivos de ningun juego.
"""

import copy
import json
import os
import re
import sys

from PySide6.QtCore import QAbstractNativeEventFilter, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPen
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QColorDialog, QComboBox, QFileDialog, QGridLayout,
    QGroupBox, QHBoxLayout, QInputDialog, QLabel, QMainWindow, QMessageBox,
    QPushButton, QSlider, QVBoxLayout, QWidget,
)

import licencia

APP_NOMBRE = "Crosshair Lab"
URL_COMPRA = "la web de Crosshair Lab"   # texto que ve el usuario en los avisos Pro

# ===================== MODELO DE MIRA =====================
ESTILOS = ["cruz", "punto", "circulo", "mixta"]
LIMITES = {"size": (2, 60), "gap": (0, 30), "thickness": (1, 8), "opacity": (10, 100), "dot": (1, 10)}
POR_DEFECTO = {
    "name": "Nueva mira", "style": "cruz", "color": "#00E5FF",
    "size": 16, "gap": 5, "thickness": 2, "outline": True, "opacity": 100, "dot": 3,
}
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


def validar(d):
    """Valida una mira. Devuelve (ok, mensaje, mira_limpia)."""
    if not isinstance(d, dict):
        return False, "El archivo no contiene una mira valida.", None
    out = copy.deepcopy(POR_DEFECTO)

    nombre = d.get("name", out["name"])
    if not isinstance(nombre, str) or not nombre.strip() or len(nombre.strip()) > 40:
        return False, "Nombre invalido (1 a 40 caracteres).", None
    out["name"] = nombre.strip()

    estilo = d.get("style", out["style"])
    if estilo not in ESTILOS:
        return False, "Estilo invalido. Opciones: %s." % ", ".join(ESTILOS), None
    out["style"] = estilo

    color = d.get("color", out["color"])
    if not isinstance(color, str) or not HEX.match(color):
        return False, "Color invalido. Usa el formato #RRGGBB.", None
    out["color"] = color.upper()

    for clave, (lo, hi) in LIMITES.items():
        v = d.get(clave, out[clave])
        if isinstance(v, bool) or not isinstance(v, int) or not (lo <= v <= hi):
            return False, "Valor invalido en '%s' (debe ser un entero de %d a %d)." % (clave, lo, hi), None
        out[clave] = v

    borde = d.get("outline", out["outline"])
    if not isinstance(borde, bool):
        return False, "El campo 'outline' debe ser true o false.", None
    out["outline"] = borde
    return True, "", out


# ===================== DIBUJO =====================
def draw_crosshair(p, cx, cy, cfg):
    """Dibuja la mira centrada en (cx, cy) con el QPainter dado."""
    p.save()
    p.setOpacity(cfg["opacity"] / 100.0)
    color = QColor(cfg["color"])
    negro = QColor(0, 0, 0)
    t, g, s, d = cfg["thickness"], cfg["gap"], cfg["size"], cfg["dot"]
    estilo, borde = cfg["style"], cfg["outline"]
    h = t / 2.0
    p.setPen(Qt.NoPen)

    if estilo in ("cruz", "mixta"):
        p.setRenderHint(QPainter.Antialiasing, False)
        barras = [
            QRectF(cx - h, cy - g - s, t, s),
            QRectF(cx - h, cy + g, t, s),
            QRectF(cx - g - s, cy - h, s, t),
            QRectF(cx + g, cy - h, s, t),
        ]
        if borde:
            p.setBrush(negro)
            for r in barras:
                p.drawRect(r.adjusted(-1, -1, 1, 1))
        p.setBrush(color)
        for r in barras:
            p.drawRect(r)

    p.setRenderHint(QPainter.Antialiasing, True)

    if estilo in ("punto", "mixta"):
        if borde:
            p.setBrush(negro)
            p.drawEllipse(QPointF(cx, cy), d + 1, d + 1)
        p.setBrush(color)
        p.drawEllipse(QPointF(cx, cy), d, d)

    if estilo == "circulo":
        radio = g + s / 2.0 + 4
        p.setBrush(Qt.NoBrush)
        if borde:
            p.setPen(QPen(negro, t + 2))
            p.drawEllipse(QPointF(cx, cy), radio, radio)
        p.setPen(QPen(color, t))
        p.drawEllipse(QPointF(cx, cy), radio, radio)
        p.setPen(Qt.NoPen)
        p.setBrush(color)
        p.drawEllipse(QPointF(cx, cy), max(1, d - 1), max(1, d - 1))

    p.restore()


def render_png(cfg, ruta, tam=256):
    """Guarda la mira como PNG transparente. Devuelve True si se guardo."""
    img = QImage(tam, tam, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    draw_crosshair(p, tam / 2.0, tam / 2.0, cfg)
    p.end()
    return img.save(ruta, "PNG")


# ===================== ALMACENAMIENTO =====================
def dir_perfiles():
    d = os.path.join(licencia._carpeta(), "perfiles")
    os.makedirs(d, exist_ok=True)
    return d


def ruta_ajustes():
    return os.path.join(licencia._carpeta(), "settings.json")


def cargar_ajustes():
    base = {"last": None, "hk_toggle": "F8", "hk_next": "F9"}
    try:
        with open(ruta_ajustes(), "r", encoding="utf-8") as f:
            base.update(json.load(f))
    except (OSError, ValueError):
        pass
    return base


def guardar_ajustes(aj):
    try:
        with open(ruta_ajustes(), "w", encoding="utf-8") as f:
            json.dump(aj, f, indent=2)
    except OSError:
        pass


def slug(nombre):
    s = re.sub(r"[^\w\-]+", "_", nombre, flags=re.UNICODE).strip("_")[:40]
    return s or "mira"


def archivo_libre(nombre):
    base = slug(nombre)
    archivo, n = base + ".json", 2
    while os.path.exists(os.path.join(dir_perfiles(), archivo)):
        archivo = "%s_%d.json" % (base, n)
        n += 1
    return archivo


def escribir_perfil(cfg, archivo):
    with open(os.path.join(dir_perfiles(), archivo), "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)


def listar_perfiles():
    """Lista [(mira, archivo)] de los perfiles validos, ordenados por nombre."""
    res = []
    for archivo in sorted(os.listdir(dir_perfiles())):
        if not archivo.lower().endswith(".json"):
            continue
        try:
            with open(os.path.join(dir_perfiles(), archivo), "r", encoding="utf-8") as f:
                ok, _, cfg = validar(json.load(f))
            if ok:
                res.append((cfg, archivo))
        except (OSError, ValueError):
            continue
    return sorted(res, key=lambda x: x[0]["name"].lower())


def crear_ejemplos_si_vacio():
    if listar_perfiles():
        return
    ejemplos = [
        dict(POR_DEFECTO, name="Cian clasica"),
        dict(POR_DEFECTO, name="Punto verde", style="punto", color="#39FF14", dot=3),
    ]
    for e in ejemplos:
        escribir_perfil(e, archivo_libre(e["name"]))


# ===================== WIDGETS =====================
class Vista(QWidget):
    """Vista previa con fondo oscuro, claro o cuadricula."""

    def __init__(self):
        super().__init__()
        self.cfg = copy.deepcopy(POR_DEFECTO)
        self.fondo = "oscuro"
        self.setMinimumSize(340, 300)

    def paintEvent(self, _):
        p = QPainter(self)
        w, h = self.width(), self.height()
        if self.fondo == "claro":
            p.fillRect(self.rect(), QColor("#d9dfe4"))
        else:
            p.fillRect(self.rect(), QColor("#0a0c0f"))
            if self.fondo == "cuadricula":
                p.setPen(QColor("#1c252d"))
                for x in range(0, w, 24):
                    p.drawLine(x, 0, x, h)
                for y in range(0, h, 24):
                    p.drawLine(0, y, w, y)
        draw_crosshair(p, w // 2, h // 2, self.cfg)


class Overlay(QWidget):
    """Ventana transparente, siempre visible y que deja pasar los clics."""

    LADO = 260

    def __init__(self):
        super().__init__()
        self.cfg = copy.deepcopy(POR_DEFECTO)
        self.setWindowFlags(
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
            | Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.resize(self.LADO, self.LADO)

    def centrar(self):
        pantalla = QApplication.primaryScreen().geometry()
        self.move(pantalla.center().x() - self.LADO // 2, pantalla.center().y() - self.LADO // 2)

    def set_cfg(self, cfg):
        self.cfg = cfg
        self.update()

    def mostrar(self):
        self.centrar()
        self.show()

    def paintEvent(self, _):
        p = QPainter(self)
        draw_crosshair(p, self.width() // 2, self.height() // 2, self.cfg)


# ===================== ATAJOS GLOBALES (WINDOWS) =====================
WM_HOTKEY = 0x0312
MOD_ALT, MOD_CONTROL, MOD_NOREPEAT = 0x0001, 0x0002, 0x4000
TECLAS_ATAJO = ["F6", "F7", "F8", "F9", "F10", "F11", "F12"]
VK = {"F%d" % n: 0x70 + n - 1 for n in range(1, 13)}
ID_TOGGLE, ID_SIGUIENTE = 1, 2


class FiltroAtajos(QAbstractNativeEventFilter):
    def __init__(self, callback):
        super().__init__()
        self.callback = callback

    def nativeEventFilter(self, tipo, mensaje):
        if sys.platform == "win32":
            try:
                if bytes(tipo) == b"windows_generic_MSG":
                    import ctypes.wintypes
                    msg = ctypes.wintypes.MSG.from_address(int(mensaje))
                    if msg.message == WM_HOTKEY:
                        self.callback(int(msg.wParam))
                        return True, 0
            except Exception:
                pass
        return False, 0


def registrar_atajo(id_, tecla):
    if sys.platform != "win32":
        return False
    import ctypes
    return bool(ctypes.windll.user32.RegisterHotKey(None, id_, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, VK[tecla]))


def quitar_atajo(id_):
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.user32.UnregisterHotKey(None, id_)


# ===================== VENTANA PRINCIPAL =====================
ESTILO_APP = """
QWidget { background: #0b0e11; color: #e8eef2; font-size: 13px; }
QGroupBox { border: 1px solid #1f2831; border-radius: 10px; margin-top: 14px; padding: 12px 10px 8px 10px; }
QGroupBox::title { subcontrol-origin: margin; left: 12px; color: #00e5ff; padding: 0 6px; }
QPushButton { background: #141a20; border: 1px solid #1f2831; border-radius: 8px; padding: 8px 14px; }
QPushButton:hover { border-color: #00e5ff; }
QPushButton:disabled { color: #55616b; }
QPushButton#primario { background: #00e5ff; color: #001418; font-weight: 600; border: none; }
QComboBox { background: #141a20; border: 1px solid #1f2831; border-radius: 8px; padding: 6px 10px; }
QComboBox QAbstractItemView { background: #141a20; selection-background-color: #00404a; }
QSlider::groove:horizontal { height: 4px; background: #1f2831; border-radius: 2px; }
QSlider::handle:horizontal { background: #00e5ff; width: 14px; margin: -6px 0; border-radius: 7px; }
QLabel#estado { color: #8a99a6; }
"""

ETIQUETAS = {"size": "Tamaño", "gap": "Separación", "thickness": "Grosor", "opacity": "Opacidad", "dot": "Punto"}


class Ventana(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("%s — z4vek" % APP_NOMBRE)
        self.resize(940, 640)
        self.setStyleSheet(ESTILO_APP)

        self.cfg = copy.deepcopy(POR_DEFECTO)
        self.archivo = None
        self.ajustes = cargar_ajustes()
        self.overlay = Overlay()
        self.filtro = FiltroAtajos(self._atajo)
        QApplication.instance().installNativeEventFilter(self.filtro)

        self._construir()
        crear_ejemplos_si_vacio()
        self._recargar_perfiles(self.ajustes.get("last"))
        self._refrescar_licencia()

    # ---------- construccion ----------
    def _construir(self):
        centro = QWidget()
        self.setCentralWidget(centro)
        raiz = QVBoxLayout(centro)

        # fila de perfiles
        fila = QHBoxLayout()
        fila.addWidget(QLabel("Perfil"))
        self.cb_perfiles = QComboBox()
        self.cb_perfiles.setMinimumWidth(200)
        self.cb_perfiles.activated.connect(self._elegir_perfil)
        fila.addWidget(self.cb_perfiles)
        for texto, fn in [("Guardar", self.guardar), ("Nuevo", self.nuevo), ("Eliminar", self.eliminar),
                          ("Importar JSON", self.importar), ("Exportar JSON", self.exportar_json)]:
            b = QPushButton(texto)
            b.clicked.connect(fn)
            fila.addWidget(b)
        self.btn_png = QPushButton("Exportar PNG")
        self.btn_png.clicked.connect(self.exportar_png)
        fila.addWidget(self.btn_png)
        fila.addStretch(1)
        raiz.addLayout(fila)

        cuerpo = QHBoxLayout()
        raiz.addLayout(cuerpo, 1)

        # panel izquierdo: editor
        izq = QVBoxLayout()
        cuerpo.addLayout(izq, 0)
        caja = QGroupBox("Editor")
        grid = QGridLayout(caja)
        izq.addWidget(caja)

        grid.addWidget(QLabel("Estilo"), 0, 0)
        self.cb_estilo = QComboBox()
        self.cb_estilo.addItems(["Cruz", "Punto", "Círculo", "Mixta"])
        self.cb_estilo.currentIndexChanged.connect(lambda i: self._cambio("style", ESTILOS[i]))
        grid.addWidget(self.cb_estilo, 0, 1, 1, 2)

        grid.addWidget(QLabel("Color"), 1, 0)
        self.btn_color = QPushButton("")
        self.btn_color.clicked.connect(self._elegir_color)
        grid.addWidget(self.btn_color, 1, 1, 1, 2)

        self.sliders = {}
        fila_n = 2
        for clave, (lo, hi) in LIMITES.items():
            grid.addWidget(QLabel(ETIQUETAS[clave]), fila_n, 0)
            sl = QSlider(Qt.Horizontal)
            sl.setRange(lo, hi)
            lb = QLabel("0")
            lb.setMinimumWidth(28)
            sl.valueChanged.connect(lambda v, k=clave, l=lb: (l.setText(str(v)), self._cambio(k, v)))
            grid.addWidget(sl, fila_n, 1)
            grid.addWidget(lb, fila_n, 2)
            self.sliders[clave] = (sl, lb)
            fila_n += 1

        self.chk_borde = QCheckBox("Contorno negro")
        self.chk_borde.toggled.connect(lambda v: self._cambio("outline", v))
        grid.addWidget(self.chk_borde, fila_n, 0, 1, 3)
        izq.addStretch(1)

        # panel derecho: vista previa + overlay + atajos
        der = QVBoxLayout()
        cuerpo.addLayout(der, 1)
        caja_v = QGroupBox("Vista previa")
        lv = QVBoxLayout(caja_v)
        self.vista = Vista()
        lv.addWidget(self.vista, 1)
        fila_f = QHBoxLayout()
        fila_f.addWidget(QLabel("Fondo"))
        self.cb_fondo = QComboBox()
        self.cb_fondo.addItems(["Oscuro", "Claro", "Cuadrícula"])
        self.cb_fondo.currentIndexChanged.connect(self._cambiar_fondo)
        fila_f.addWidget(self.cb_fondo)
        fila_f.addStretch(1)
        lv.addLayout(fila_f)
        der.addWidget(caja_v, 1)

        caja_o = QGroupBox("Overlay y atajos (Pro)")
        lo_ = QGridLayout(caja_o)
        self.btn_overlay = QPushButton("Mostrar overlay")
        self.btn_overlay.setObjectName("primario")
        self.btn_overlay.clicked.connect(self.alternar_overlay)
        lo_.addWidget(self.btn_overlay, 0, 0, 1, 3)
        lo_.addWidget(QLabel("Mostrar / ocultar: Ctrl+Alt+"), 1, 0)
        self.cb_hk_toggle = QComboBox()
        self.cb_hk_toggle.addItems(TECLAS_ATAJO)
        self.cb_hk_toggle.setCurrentText(self.ajustes["hk_toggle"])
        self.cb_hk_toggle.activated.connect(self._cambio_atajos)
        lo_.addWidget(self.cb_hk_toggle, 1, 1)
        lo_.addWidget(QLabel("Siguiente perfil: Ctrl+Alt+"), 2, 0)
        self.cb_hk_next = QComboBox()
        self.cb_hk_next.addItems(TECLAS_ATAJO)
        self.cb_hk_next.setCurrentText(self.ajustes["hk_next"])
        self.cb_hk_next.activated.connect(self._cambio_atajos)
        lo_.addWidget(self.cb_hk_next, 2, 1)
        nota = QLabel("El overlay funciona en juegos en modo ventana sin bordes.\n"
                      "No se muestra sobre pantalla completa exclusiva.")
        nota.setObjectName("estado")
        lo_.addWidget(nota, 3, 0, 1, 3)
        der.addWidget(caja_o)

        # barra inferior: licencia
        pie = QHBoxLayout()
        self.lb_plan = QLabel("")
        self.lb_plan.setObjectName("estado")
        pie.addWidget(self.lb_plan)
        pie.addStretch(1)
        self.btn_licencia = QPushButton("Activar Pro")
        self.btn_licencia.clicked.connect(self.licencia_click)
        pie.addWidget(self.btn_licencia)
        raiz.addLayout(pie)

    # ---------- estado de la mira ----------
    def _poner_cfg(self, cfg):
        """Carga una mira en los controles, la vista y el overlay."""
        self.cfg = copy.deepcopy(cfg)
        self.cb_estilo.blockSignals(True)
        self.cb_estilo.setCurrentIndex(ESTILOS.index(cfg["style"]))
        self.cb_estilo.blockSignals(False)
        for clave, (sl, lb) in self.sliders.items():
            sl.blockSignals(True)
            sl.setValue(cfg[clave])
            sl.blockSignals(False)
            lb.setText(str(cfg[clave]))
        self.chk_borde.blockSignals(True)
        self.chk_borde.setChecked(cfg["outline"])
        self.chk_borde.blockSignals(False)
        self._pintar_boton_color()
        self._aplicar()

    def _cambio(self, clave, valor):
        self.cfg[clave] = valor
        self._aplicar()

    def _aplicar(self):
        self.vista.cfg = self.cfg
        self.vista.update()
        self.overlay.set_cfg(copy.deepcopy(self.cfg))

    def _pintar_boton_color(self):
        c = self.cfg["color"]
        self.btn_color.setText(c)
        self.btn_color.setStyleSheet("background:%s; color:#000; font-weight:600;" % c)

    def _elegir_color(self):
        c = QColorDialog.getColor(QColor(self.cfg["color"]), self, "Color de la mira")
        if c.isValid():
            self.cfg["color"] = c.name().upper()
            self._pintar_boton_color()
            self._aplicar()

    def _cambiar_fondo(self, i):
        self.vista.fondo = ["oscuro", "claro", "cuadricula"][i]
        self.vista.update()

    # ---------- perfiles ----------
    def _recargar_perfiles(self, seleccionar=None):
        perfiles = listar_perfiles()
        self.cb_perfiles.blockSignals(True)
        self.cb_perfiles.clear()
        for cfg, archivo in perfiles:
            self.cb_perfiles.addItem(cfg["name"], archivo)
        idx = max(0, self.cb_perfiles.findData(seleccionar)) if seleccionar else 0
        self.cb_perfiles.setCurrentIndex(idx)
        self.cb_perfiles.blockSignals(False)
        if perfiles:
            self._cargar_indice(idx)

    def _cargar_indice(self, idx):
        archivo = self.cb_perfiles.itemData(idx)
        for cfg, a in listar_perfiles():
            if a == archivo:
                self.archivo = archivo
                self._poner_cfg(cfg)
                self.ajustes["last"] = archivo
                guardar_ajustes(self.ajustes)
                return

    def _elegir_perfil(self, idx):
        self._cargar_indice(idx)

    def guardar(self):
        if not self.archivo:
            return self.nuevo()
        ok, msg, limpia = validar(self.cfg)
        if not ok:
            return QMessageBox.warning(self, "No se puede guardar", msg)
        escribir_perfil(limpia, self.archivo)
        self._recargar_perfiles(self.archivo)
        self.statusBar().showMessage("Perfil guardado.", 3000)

    def crear_perfil(self, nombre):
        """Crea un perfil nuevo con la mira actual. Devuelve (ok, mensaje)."""
        if not licencia.puede_guardar_perfil(len(listar_perfiles())):
            return False, "El plan gratis permite %d perfiles. Pasa a Pro para tener perfiles ilimitados." % licencia.MAX_PERFILES_FREE
        cfg = copy.deepcopy(self.cfg)
        cfg["name"] = nombre.strip()
        ok, msg, limpia = validar(cfg)
        if not ok:
            return False, msg
        archivo = archivo_libre(limpia["name"])
        escribir_perfil(limpia, archivo)
        self._recargar_perfiles(archivo)
        return True, "Perfil creado."

    def nuevo(self):
        nombre, ok = QInputDialog.getText(self, "Nuevo perfil", "Nombre de la mira:")
        if ok and nombre.strip():
            exito, msg = self.crear_perfil(nombre)
            if not exito:
                QMessageBox.information(self, "Perfil", msg)

    def eliminar(self):
        if not self.archivo:
            return
        r = QMessageBox.question(self, "Eliminar perfil", "¿Eliminar este perfil?")
        if r == QMessageBox.Yes:
            try:
                os.remove(os.path.join(dir_perfiles(), self.archivo))
            except OSError:
                pass
            self.archivo = None
            crear_ejemplos_si_vacio()
            self._recargar_perfiles()

    def importar(self):
        ruta, _ = QFileDialog.getOpenFileName(self, "Importar mira", "", "Mira JSON (*.json)")
        if not ruta:
            return
        try:
            with open(ruta, "r", encoding="utf-8") as f:
                ok, msg, limpia = validar(json.load(f))
        except (OSError, ValueError):
            return QMessageBox.warning(self, "Importar", "No se pudo leer el archivo JSON.")
        if not ok:
            return QMessageBox.warning(self, "Importar", msg)
        if not licencia.puede_guardar_perfil(len(listar_perfiles())):
            return QMessageBox.information(self, "Importar", "El plan gratis permite %d perfiles." % licencia.MAX_PERFILES_FREE)
        archivo = archivo_libre(limpia["name"])
        escribir_perfil(limpia, archivo)
        self._recargar_perfiles(archivo)

    def exportar_json(self):
        ok, msg, limpia = validar(self.cfg)
        if not ok:
            return QMessageBox.warning(self, "Exportar", msg)
        ruta, _ = QFileDialog.getSaveFileName(self, "Exportar mira", slug(limpia["name"]) + ".json", "Mira JSON (*.json)")
        if ruta:
            with open(ruta, "w", encoding="utf-8") as f:
                json.dump(limpia, f, indent=2, ensure_ascii=False)
            self.statusBar().showMessage("Exportado: " + ruta, 4000)

    def exportar_png(self):
        if not licencia.puede_usar("export_png"):
            return self._aviso_pro("La exportación a PNG")
        ruta, _ = QFileDialog.getSaveFileName(self, "Exportar PNG", slug(self.cfg["name"]) + ".png", "Imagen PNG (*.png)")
        if ruta:
            if render_png(self.cfg, ruta):
                self.statusBar().showMessage("Exportado: " + ruta, 4000)
            else:
                QMessageBox.warning(self, "Exportar", "No se pudo guardar la imagen.")

    # ---------- overlay y atajos ----------
    def alternar_overlay(self):
        if not licencia.puede_usar("overlay"):
            return self._aviso_pro("El overlay")
        if self.overlay.isVisible():
            self.overlay.hide()
        else:
            self.overlay.set_cfg(copy.deepcopy(self.cfg))
            self.overlay.mostrar()
        self.btn_overlay.setText("Ocultar overlay" if self.overlay.isVisible() else "Mostrar overlay")

    def _atajo(self, id_):
        if id_ == ID_TOGGLE:
            self.alternar_overlay()
        elif id_ == ID_SIGUIENTE and self.cb_perfiles.count():
            sig = (self.cb_perfiles.currentIndex() + 1) % self.cb_perfiles.count()
            self.cb_perfiles.setCurrentIndex(sig)
            self._cargar_indice(sig)

    def _cambio_atajos(self, _=None):
        self.ajustes["hk_toggle"] = self.cb_hk_toggle.currentText()
        self.ajustes["hk_next"] = self.cb_hk_next.currentText()
        guardar_ajustes(self.ajustes)
        self._registrar_atajos()

    def _registrar_atajos(self):
        quitar_atajo(ID_TOGGLE)
        quitar_atajo(ID_SIGUIENTE)
        if not licencia.puede_usar("atajos") or sys.platform != "win32":
            return
        a = registrar_atajo(ID_TOGGLE, self.ajustes["hk_toggle"])
        b = registrar_atajo(ID_SIGUIENTE, self.ajustes["hk_next"])
        if not (a and b):
            self.statusBar().showMessage("Un atajo esta ocupado por otro programa. Elige otra tecla.", 6000)

    # ---------- licencia ----------
    def _aviso_pro(self, funcion):
        QMessageBox.information(
            self, "Función Pro",
            "%s es una función Pro.\nConsigue tu clave en %s y pulsa 'Activar Pro'." % (funcion, URL_COMPRA))

    def _refrescar_licencia(self):
        pro = licencia.es_pro()
        if licencia.PRO_PARA_TODOS:
            self.lb_plan.setText("Versión de lanzamiento: todas las funciones activas")
            self.btn_licencia.hide()
        else:
            self.lb_plan.setText("Plan: Pro" if pro else "Plan: Gratis (hasta %d perfiles)" % licencia.MAX_PERFILES_FREE)
            self.btn_licencia.setText("Quitar licencia" if pro else "Activar Pro")
        self.btn_png.setText("Exportar PNG" if pro else "Exportar PNG (Pro)")
        self.cb_hk_toggle.setEnabled(pro)
        self.cb_hk_next.setEnabled(pro)
        if not pro and self.overlay.isVisible():
            self.overlay.hide()
            self.btn_overlay.setText("Mostrar overlay")
        self._registrar_atajos()

    def licencia_click(self):
        if licencia.es_pro():
            if QMessageBox.question(self, "Licencia", "¿Quitar la licencia de este equipo?") == QMessageBox.Yes:
                licencia.desactivar()
                self._refrescar_licencia()
            return
        clave, ok = QInputDialog.getText(self, "Activar Pro", "Pega tu clave de licencia:")
        if ok and clave.strip():
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                exito, msg = licencia.activar(clave)
            finally:
                QApplication.restoreOverrideCursor()
            QMessageBox.information(self, "Licencia", msg)
            self._refrescar_licencia()

    def closeEvent(self, e):
        quitar_atajo(ID_TOGGLE)
        quitar_atajo(ID_SIGUIENTE)
        self.overlay.hide()
        super().closeEvent(e)


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NOMBRE)
    ventana = Ventana()
    ventana.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
