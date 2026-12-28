"""Custom Qt widgets used by pypeto."""
# pylint: disable=invalid-name
# pylint: disable=line-too-long
# pylint: disable=too-many-instance-attributes
# pylint: disable=multiple-statements
# pylint: disable=missing-function-docstring
# pylint: disable=broad-exception-caught
# pylint: disable=bare-except

import subprocess

from PyQt5 import QtWidgets as QW

from PyQt5.QtCore import Qt, QRectF, QSize, QEvent, pyqtSlot, pyqtSignal
from PyQt5.QtGui import QColor, QPainter, QRadialGradient, QPen
from PyQt5.QtWidgets import QToolTip

from pyqtgraph import SpinBox
from . import pypet

class PopupWindow(QW.QWidget):
    """Popup window for displaying text.
    This class creates a popup window that displays a given title and text.
    If a popup window is already open, it will be closed before opening a new one.
    The window is resizable and contains a read-only plain text edit widget to display the text.
    """
    def __init__(self, title, text):
        if pypet.C_.popupWindow is not None:
            pypet.C_.popupWindow.close()
        super().__init__()
        self.resize(400, 300)
        self.setWindowTitle(title)
        _widget = QW.QPlainTextEdit(text)
        _widget.setReadOnly(True)
        layout = QW.QVBoxLayout()
        layout.addWidget(_widget)
        self.setLayout(layout)
        self.show()

#class QDoubleSpinBoxDAO(QW.QDoubleSpinBox):
class QDoubleSpinBoxDAO(SpinBox):
    """DoubleSpinBox associated with the Data Access Object.
    The spin box is initialized with a Data Access Object (DAO) and is set to be editable.
    The spin box is configured with the appropriate options based on the DAO's attributes, such as whether it should be an integer spin box, the number of decimals, and any operational limits.
    When the user finishes editing the value in the spin box, the do_action method is called to update the DAO's value based on the spin box's current value. If the DAO's set method returns False, indicating that the value could not be set, the spin box's value is reverted to the last known value.
    The spin box also has a custom style defined using a stylesheet, which includes a background color and other visual properties.
    """
    def __init__(self, dao, color=None):
        super().__init__()
        self.dao = dao
        self.lastValue = None
        ivalue = self.dao.attr['value']
        try:    ivalue = ivalue[0]
        except: pass
        bounds = self.dao.attr.get('opLimits')
        if not bounds:
            bounds = (None, None)
        self.integer = isinstance(ivalue, int)
        pypet.printv(f'QDoubleSpinBoxDAO {self.dao.name} int:{self.integer}, {ivalue}')
        #self.valueChanged.connect(self.do_action)
        self.editingFinished.connect(self.do_action)
        #self.sigValueChanged.connect(self.do_action)
        units = self.dao.attr.get('units')
        units = ' ' + units if units else ''
        self.setOpts(dec=True, int=self.integer, suffix=units,
          decimals=6, bounds=bounds)
        if not self.integer and ivalue == 0.:
            self.setOpts(minStep=0.01)
        self.setButtonSymbols(QW.QAbstractSpinBox.NoButtons)
        c = pypet.mkColor(color)
        self.setStyleSheet((
            'color:black;min-height:14px;'
            f'styleSheet=background-color:{c};'
            #DNW'border-width:1px;border-style:solid;border-color:gray;border-radius: 10px;'
            #'color:darkblue;'
            #'font-weight: bold;'
            ))

    def contextMenuEvent(self, _event):
        """Handle right-click context menu event for the widget."""

        print(f'RightClick at spinbox {self.dao.name}')
        pypet.C_.Win.rightClick(self.dao)

    def do_action(self):
        """Set value to DAO if it has changed"""
        locked = pypet.Process_data_Lock.locked()
        idle = locked or pypet.DataAccessMonitor.currentDeliveryMode == 'Stopped'
        #printv(f'data delivery: {DataAccessMonitor.currentDeliveryMode}')
        pypet.printv(f'>do_action {idle,locked,pypet.pargs.readonly,self.dao.name}')
        if idle:
            # do not execute set() during initialization.
            return
        widgetValue = self.value()
        if self.integer:
            widgetValue = int(widgetValue)
        if widgetValue == self.lastValue:
            return
        r = self.dao.set(widgetValue)
        if not r:
            pypet.printw(f'Could not set {self.dao.name} {widgetValue}')
            if isinstance(self.lastValue,(list,tuple)):
                #printw('DoubleSpinbox value is iterable (lite issue)?)')
                self.lastValue = self.lastValue[0]
            self.setValue(self.lastValue)
        else:
            self.lastValue = widgetValue

    def wheelEvent(self, event):
        event.ignore()

class QComboBoxDAO(QW.QComboBox):
    """ComboBox associated with the Data Access Object.
    The combo box is initialized with a Data Access Object (DAO) and is set to be editable.
    The combo box is populated with the legal values from the DAO's attributes.
    When the user selects a value from the combo box, the onComboChanged method is called to update the DAO's value based on the selected text. If the DAO's set method returns False, indicating that the value could not be set, the combo box's text is reverted to the last""" 
    def __init__(self, dao):
        super().__init__()
        self.setEditable(True)
        self.dao = dao
        try:
            v = self.dao.attr['value'][0]
        except:
            v = self.dao.attr['value']
        self.lastValue = v
        pypet.printv(f'QComboBoxDAO {self.dao.name}')
        lvs = dao.attr['legalValues']
        if lvs:
            for lv in lvs:
                self.addItem(str(lv))
        self.activated[str].connect(self.onComboChanged)

    def onComboChanged(self,txt):
        if self.dao.set(txt):
            #printi('combo changed '+txt)
            self.lastValue = txt
        else:
            pypet.printv(f'lastValue: {self.lastValue}')
            self.lineEdit().setText(self.lastValue)

    def setText(self,txt):
        #print(f'combo {self.dao.name} set to {txt}')
        self.lineEdit().setText(txt)

    def contextMenuEvent(self, _event):
        #print(f'RightClick at comboBox {self.dao.name}')
        pypet.C_.Win.rightClick(self.dao)

    def wheelEvent(self, event):
        event.ignore()

class QLineEditDAO(QW.QLineEdit):
    """LineEdit associated with the Data Access Object.
    The line edit is initialized with a Data Access Object (DAO) and is aligned to the left.
    When the user presses the return key, the handle_value_changed method is called to update the DAO's value based on the text entered in the line edit. The background color of the line edit is updated based on the text entered, using the pypet.rgbColorCode function to determine the"""

    def __init__(self, dao):
        super().__init__()
        QW.QLineEdit.setAlignment(self, Qt.AlignLeft)
        self.dao = dao
        self.returnPressed.connect(self.handle_value_changed)

    def setText(self, txt):
        color = pypet.rgbColorCode(txt)
        QW.QLineEdit.setText(self, txt)
        self.setStyleSheet(f"background-color: rgb{tuple(color)};")

    def handle_value_changed(self):
        txt = self.text()
        dtype = self.dao.attr.get("type")
        pypet.printv(f"lineedit changed to {txt}, expect {dtype}")
        try:
            v = pypet.t2v(txt, dtype)
            self.dao.set(v)
        except Exception:
            msg = f"Cannot set {self.dao.name} to {dtype} of {txt}"
            pypet.C_.Win.update_statusBar(msg)

    def contextMenuEvent(self, event):
        """Handle right-click context menu event for the widget."""
        if self.hasSelectedText():
            QW.QLineEdit.contextMenuEvent(self, event)
        else:
            pypet.C_.Win.rightClick(self.dao)


class QPushButtonDAO(QW.QPushButton):
    """PushButton associated with the Data Access Object.
    The button is initialized with a Data Access Object (DAO) and an optional text label.
    When the button is clicked, it triggers the set() method of the DAO with the button's text as the argument.
    The button also has a custom style defined using a stylesheet, which includes a gradient background, border styling, and a pressed state color change.
    """

    def __init__(self, dao, text=None):
        super().__init__()
        self.dao = dao
        if not text:
            text = self.dao.devPar[1]
        self.setText(text)
        self.setStyleSheet("QPushButton{"
            "background-color: qlineargradient(x1: 0, y1: 0, x2: 0, y2: 1,"
            "stop: 0 white, stop: 1 lightBlue);"
            "border-style: solid;"
            "border-color: Gray;"
            "border-width: 2px;"
            "border-radius: 10px;}"
            "QPushButton::pressed{background-color:pink;}"
        )
        self.clicked.connect(self.buttonClicked)

    def buttonClicked(self):
        self.dao.set(self.text())

    def contextMenuEvent(self, _event):
        """Handle right-click context menu event for the widget."""
        try:
            hasSelectedText = self.hasSelectedText()
        except Exception:
            hasSelectedText = False
        if hasSelectedText:
            pypet.C_.Win.rightClick(self.dao)
        else:
            pypet.C_.Win.rightClick(self.dao)


class QPushButtonCmd(QW.QPushButton):
    """Pushbutton for launching external applications. 
    The button is initialized with a command string, which is executed in a
    subprocess when the button is clicked. The button also updates the status bar
    of the main window with a message indicating that the command is being launched.
    """

    def __init__(self, text, cmd):
        self.cmd = cmd
        super().__init__(text)
        self.clicked.connect(self.handleClicked)

    def handleClicked(self):
        msg = f"launching {self.cmd}"
        pypet.printi(msg)
        pypet.C_.Win.update_statusBar(msg)
        subprocess.Popen(self.cmd, stdout=subprocess.PIPE, shell=True)


class MyTableWidget(QW.QTableWidget):
    """Custom TableWidget to handle right clicks. It overrides the 
    mousePressEvent to detect right clicks and trigger a context menu event 
    for the associated Data Access Object (DAO) if a cell is clicked."""

    def __init__(self, rows, columns, parent=None):
        super().__init__(rows, columns, parent)
        self.daTable = None
        self.setStyleSheet(
            "QPushButton{"
            "background-color: qlineargradient(x1: 0, y1: 0, x2: 0, y2: 1,"
            "stop: 0 white, stop: 1 lightBlue);"
            "border-style: solid;"
            "border-color: Gray;"
            "border-width: 2px;"
            "border-radius: 10px;}"
            "QPushButton::pressed{background-color:pink;}"
        )

    def mousePressEvent(self, *args):
        button = args[0].button()
        item = self.itemAt(args[0].pos())
        try:
            row, col = item.row(), item.column()
        except Exception:
            return
        if button == 2:
            try:
                dao = self.daTable.pos2obj[(row, col)][0]
                if issubclass(type(dao), pypet.DataAccess):
                    pypet.C_.Win.rightClick(dao)
            except Exception as e:
                pypet.printw(f"Exception in mousePressEvent: {e}")
        else:
            super().mousePressEvent(*args)

    def set_daTable(self, daTable):
        self.daTable = daTable

    def sizeHint(self):
        hh = self.horizontalHeader()
        vh = self.verticalHeader()
        fw = self.frameWidth() * 2
        return QSize(
            hh.length() + vh.sizeHint().width() + fw,
            vh.length() + hh.sizeHint().height() + fw,
        )


class QSliderDAO(QW.QSlider):
    """Slider associated with the Data Access Object.
    The slider's range is determined by the DAO's operational limits, and it 
    can be oriented either horizontally or vertically. The slider's value is 
    synchronized with the DAO's value, and changes to the slider will update the DAO."""

    def __init__(self, orientation, dao, opLimits):
        super().__init__()
        self.dao = dao
        o = {"h": Qt.Horizontal, "v": Qt.Vertical}[orientation[0]]
        self.setOrientation(o)
        self.setTracking(False)
        self.maximum = 100
        self.setMaximum(self.maximum)
        self.setTickPosition(QW.QSlider.TicksBelow)
        self.setTickInterval(10)
        self.lastValue = self.dao.attr["value"]
        if opLimits is None:
            opLimits = self.dao.attr.get("opLimits")
            if opLimits is None:
                opLimits = (0, self.maximum)
                pypet.printw(f"no oplimits for {self.dao.name}, assumed {opLimits}")
        self.opLimits = opLimits
        self.valueChanged.connect(self.handle_value_changed)

    def slider2dao(self, handlePosition):
        v = (self.opLimits[1] - self.opLimits[0]) / self.maximum * handlePosition
        return round(self.opLimits[0] + v, 9)

    def dao2slider(self, daoValue):
        opl, oph = self.opLimits
        v = int((daoValue - opl) / (oph - opl) * self.maximum)
        v = max(0, v)
        v = min(self.maximum, v)
        return v

    def handle_value_changed(self):
        handlePosition = self.value()
        pypet.printv(f"handle_value_change to {handlePosition} from {self.lastValue}")
        if self.lastValue == handlePosition:
            return
        self.lastValue = handlePosition
        value = self.slider2dao(handlePosition)
        if not self.dao.set(value):
            self.setValue(self.lastValue)

    def setValue(self, v):
        widgetValue = self.dao2slider(v)
        pypet.printv(f"setv {v, widgetValue}")
        self.lastValue = widgetValue
        super().setValue(widgetValue)

    def contextMenuEvent(self, _event):
        """Handle right-click context menu event for the widget."""
        pypet.C_.Win.rightClick(self.dao)


class LED(QW.QWidget):
    """_LED widget for indicating multiple states.
    Depreciated. Use LEDArray instead."""

    defaultColors = {
        None: "gray",
        0: "#303030",
        1: "lime",
        2: "yellow",
        3: "red",
        4: "cyan",
    }

    def __init__(self, dao, parent=None, colors=None, size=24):
        super().__init__(parent)
        self.dao = dao
        self.colors = self.defaultColors.copy() if colors is None else colors
        self._value = None
        self.setFixedSize(size, size)

    @pyqtSlot(object)
    def setValue(self, value):
        if self._value != value:
            self._value = value
            self.update()

    def value(self):
        return self._value

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        d = min(self.width(), self.height())
        rect = QRectF(1, 1, d - 2, d - 2)
        color = QColor(self.colors.get(self._value, "magenta"))
        gradient = QRadialGradient(d * 0.35, d * 0.30, d * 0.7)
        gradient.setColorAt(0.0, color.lighter(180))
        gradient.setColorAt(0.4, color)
        gradient.setColorAt(1.0, color.darker(200))
        painter.setPen(QPen(QColor("#505050"), 1.5))
        painter.setBrush(gradient)
        painter.drawEllipse(rect)

    def contextMenuEvent(self, _event):
        """Handle right-click context menu event for the widget."""
        pypet.C_.Win.rightClick(self.dao)

class LEDArray(QW.QWidget):
    """LED array widget for indicating multiple states.
    Each LED can be assigned a color, and the array can be oriented 
    horizontally or vertically. The widget can be updated by setting the colors 
    of the LEDs, and it will automatically repaint itself to reflect the changes.
    """

    def __init__(self, colors, size=24, spacing=4,
                 orientation='h', parent=None):
        super().__init__(parent)

        self.colors = list(colors)
        self.diameter = size
        self.spacing = spacing
        if isinstance(orientation, str):
            orientation = {
                'horizontal': Qt.Horizontal,
                'vertical': Qt.Vertical,
                'h': Qt.Horizontal,
                'v': Qt.Vertical,
            }[orientation.lower()]
        self.orientation = orientation
        self.setFixedSize(self.sizeHint())

    def sizeHint(self):
        n = len(self.colors)
        d = self.diameter
        length = n * d + max(0, n - 1) * self.spacing

        if self.orientation == Qt.Horizontal:
            return QSize(length, d)
        return QSize(d, length)

    def setOrientation(self, orientation):
        self.orientation = orientation
        self.setFixedSize(self.sizeHint())
        self.update()

    @pyqtSlot(object)
    def setColors(self, colors):
        colors = list(colors)
        if colors != self.colors:
            self.colors = colors
            self.setFixedSize(self.sizeHint())
            self.update()

    @pyqtSlot(int, object)
    def setColor(self, index, color):
        if self.colors[index] != color:
            self.colors[index] = color
            self.update()

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        d = self.diameter

        for i, name in enumerate(self.colors):
            offset = i * (d + self.spacing)

            painter.save()

            if self.orientation == Qt.Horizontal:
                painter.translate(offset, 0)
            else:
                painter.translate(0, offset)

            color = QColor(name)

            # Metallic rim
            rim = QRadialGradient(d * 0.7, d * 0.7, d)
            rim.setColorAt(0.0, QColor('#eeeeee'))
            rim.setColorAt(1.0, QColor('#303030'))

            painter.setPen(QPen(QColor('#505050'), 0.8))
            painter.setBrush(rim)
            painter.drawEllipse(QRectF(1, 1, d - 2, d - 2))

            # 3D LED body
            gradient = QRadialGradient(d * 0.35, d * 0.30, d * 0.65)
            gradient.setColorAt(0.0, QColor('white'))
            gradient.setColorAt(0.2, color.lighter(140))
            gradient.setColorAt(0.5, color)
            gradient.setColorAt(1.0, color.darker(300))

            painter.setPen(QPen(QColor('#404040'), 0.8))
            painter.setBrush(gradient)
            painter.drawEllipse(QRectF(3, 3, d - 6, d - 6))

            painter.restore()

class __LED(LEDArray):
    """LED widget for indicating multiple states.
    Depreciated. Use BitLEDArray instead."""

    def __init__(self, dao, colors=None, size=24, parent=None):

        defaultColors = {
            None: "gray",
            0: "#303030",
            1: "lime",
            2: "yellow",
            3: "red",
            4: "cyan",
        }
        super().__init__(colors or defaultColors.values(),
                         size=size, parent=parent)
        self.dao = dao
        self._value = None

    @pyqtSlot(object)
    def setValue(self, value):
        if self._value != value:
            self._value = value
            self.update()

    def value(self):
        return self._value

    def contextMenuEvent(self, _event):
        """Handle right-click context menu event for the widget."""
        pypet.C_.Win.rightClick(self.dao)

class BitLEDArray(LEDArray):
    """LED array widget for indicating binary values. It can be used to 
    represent the bits of an integer value, where each LED corresponds to a 
    bit. The color of each LED can be customized for the on and off states.
    Left clicking on an LED toggles its state and updates the integer value accordingly.
    The widget emits a signal when the value changes, allowing other parts of the
    application to respond to the change.
    """

    # valueChanged is a signal that will be emitted when the value of the BitLEDArray changes.
    valueChanged = pyqtSignal(object)

    def __init__(self, dao, bits=8, value=0, onColor='lime',
                 offColor='#303030', msbFirst=False,
                 descriptions=None, **kwargs):
        #print(f'BitLEDArray: bits={bits}, value={value}, onColor={onColor}, offColor={offColor}, msbFirst={msbFirst}')
        self.dao = dao
        self.bits = bits
        self.onColor = onColor
        self.offColor = offColor
        self.msbFirst = msbFirst
        self.descriptions = descriptions or [''] * bits
        self._value = None

        super().__init__([offColor] * bits, **kwargs)
        self.setValue(value)

    @pyqtSlot(object)
    def setValue(self, value):
        if value == self._value:
            return

        self._value = value

        if value is None:
            self.setColors(['gray'] * self.bits)
            return

        value = int(value)
        self.dao.set(value)

        colors = [
            self.onColor if value & (1 << i) else self.offColor
            for i in range(self.bits)
        ]

        if self.msbFirst:
            colors.reverse()

        self.setColors(colors)

    def value(self):
        return self._value

    def event(self, event):
        if event.type() == QEvent.ToolTip:
            bit = self.bitAt(event.pos())

            if bit is not None:
                desc = self.descriptions[bit] if bit < len(self.descriptions) else ''
                state = ('Disconnected' if self._value is None
                        else str((int(self._value) >> bit) & 1))

                text = f'Bit {bit}: {desc}\nValue: {state}'
                QToolTip.showText(event.globalPos(), text, self)
            else:
                QToolTip.hideText()
                event.ignore()

            return True

        return super().event(event)

    def bitAt(self, pos):
        coord = (pos.x() if self.orientation == Qt.Horizontal
                 else pos.y())

        index, offset = divmod(coord, self.diameter + self.spacing)

        if 0 <= index < self.bits and offset < self.diameter:
            return self.bits - 1 - index if self.msbFirst else index

        return None

    def mousePressEvent(self, event):
        bit = self.bitAt(event.pos())
        if bit is not None:
            value = 0 if self._value is None else int(self._value)
            value ^= (1 << bit)
            print(f'mousePressEvent: bit={bit} = {(value >> bit) & 1}, value={value}')
            self.setValue(value)
            self.valueChanged.emit(value)
            #event.accept()
            #return
        #super().mousePressEvent(event)
