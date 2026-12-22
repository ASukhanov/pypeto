#!/usr/bin/env python3
"""Table view of process variables from EPICS and liteServer infrastructures"""
__version__= 'v1.4.1 2026-12-22'# multistate 3D LED widget implemented
# pylint: disable=invalid-name
# pylint: disable=line-too-long
# pylint: disable=too-many-instance-attributes
# pylint: disable=multiple-statements
# pylint: disable=missing-function-docstring
# pylint: disable=broad-exception-caught
# pylint: disable=bare-except

#TODO: If tabs are with different namespaces, then only one gets updated 
#TODO: embedding works on Raspberry and Lubuntu but not on RedHat
#TODO: If connection is restored, subscribtion times out

import os
import threading
import subprocess
import sys
import time
from time import perf_counter as timer
from datetime import datetime
import traceback
from functools import partial
from os import system as os_system, environ as os_environ
from dataclasses import dataclass
import string

from PyQt5 import QtWidgets as QW, QtGui, QtCore
from PyQt5.QtWidgets import QApplication, QFileDialog
from pyqtgraph import SpinBox, numpy as np

from . import detachable_tabs

try:
    Browser = os_environ["BROWSER"]
except KeyError:
    Browser = 'firefox'
    print(f'WARNING: Environment variable BROWSER not set, using default: {Browser}')

#``````````````````Module-level objects```````````````````````````````````````
AppName = 'pypet'

Process_data_Lock = threading.Lock()# it has no effect
pargs = None # set in main.py
EventExit = threading.Event()
DataDeliveryModes = {'Asynchronous':0., 'Stopped':0., 'Polling 1 s':1.,
    'Polling 0.1 s':0.1, 'Polling 0.01 s':0.01, 'Polling 0.001 s':0.001,
    'Polling 10 s':10., 'Polling 1 min':60.}
StyleSheet_darkBackground = 'background-color: rgb(120, 120, 0); color: white'
StyleSheet_lightBackground = 'background-color: white; color: black'
#Win = None
ColorOfDataField = 'White' #[240,240,240]
programStartTime = time.time()

@dataclass(slots=True)
class C_():
    """Class for storing global variables"""
    Win = None

    # associated windows and processes, they need to be terminated on CloseEvent
    embeddedProcess = None#: subprocess.Popen = None
    popupWindow = None#: QW.QWidget = None
#,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,
#````````````````````````````Helper functions`````````````````````````````````

def _timeInProgram():
    return round(time.time() - programStartTime,6)
def printw(msg):
    """Print warning message"""
    print(f'WRN.PP@{_timeInProgram()}: '+msg)
    if C_.Win: C_.Win.update_statusBar('WRN:'+msg)
def printe(msg):
    """Print error message"""
    print(f'ERR.PP@{_timeInProgram()}: '+msg)
    if C_.Win: C_.Win.update_statusBar('ERR:'+msg)
def printi(msg):
    """Print info message"""
    print(f'INF.PP@{_timeInProgram()}: '+msg)
def printv(msg):
    """Print verbose message"""
    if pargs.verbose: print(croppedText('PP.DBG0:'+str(msg)))
def printvv(msg):
    """Print very verbose message"""
    if pargs.verbose > 1: print(croppedText('PP.DDB1:'+str(msg)))

def croppedText(txt, limit=200):
    """Crop long text for printing"""
    if len(txt) > limit:
        txt = txt[:limit]+'...'
    return txt

def iterable(values):
    """Ensure that values is iterable"""
    if isinstance(values, str):
        return [values]
    try:
        if len(values) == 0:
            values = [values]
    except TypeError:
        values = [values]
    return values

def v2t(values, l=60, fmt=None):
    """convert array of numbers to text"""
    if isinstance(values, str):
        v = values
    else:
        values = iterable(values)
        r = []
        if fmt is None:
            fmt = '%.4g'
        for i in values:
            r.append(fmt%i if isinstance(i,float) else str(i))
        v = ', '.join(r)
    lv = len(v)
    return v if lv < l else v[:l]+'...'

def t2v(txt, dtype):
    """convert text to array of numbers"""
    numbers = {
        'CharType': int,
        'UCharType': int,
        'ShortType': int,
        'UShortType': int,
        'LongType': int,
        'ULongType': int,
        'FloatType': float,
        'DoubleType': float,
        #'StringType': string,
        #BlobType': bytes,
        'IntType': int,
        'UIntType': int,
        'float': float,
        'int': int,
    }
    if dtype not in numbers:
        return txt
    try:
        v = [numbers[dtype](i) for i in txt.split(',')]
    except Exception as e:
        msg = f't2v: Cannot convert {txt} to values, {e}'
        raise ValueError(msg) from e
    return v

def select_files_interactively(directory, title='Select a *_pp.py file'):
    """Open a dialog to select *_pp.py files interactively"""
    #print(f'select_files_interactively:{directory}')
    abspath = os.path.abspath(directory)
    dialog = QFileDialog()
    dialog.setFileMode( QFileDialog.FileMode() )
    ffilter = 'pypet (*_pp.py)'
    files = dialog.getOpenFileNames( None, title, abspath, ffilter)[0]
    r = []
    for file in files:
        relativeName = file.replace(abspath+'/', '')
        r.append(relativeName[:-3])# remove .py
    return r

def pvplot(devPars, plotType=None, dialog=None):
    """Plot device:parameters using pvplot app"""
    #print(f'pvplot: {devPars, plotType}')
    # prefix devPars for LITE and EPICS namespace
    prefix = {'EPICS':'E:', 'PVA':'P:', 'LITE':'L:'}
    ns = get_namespace()
    #printi(f'namespace:{ns}, {prefix.get(ns,"")}')
    devPars = [prefix.get(ns,'')+i for i in devPars]
    delimiter = ',' if plotType == 'Correlation' else ' '
    #subprocCmd = ['pvplot', delimiter.join(devPars)]
    subprocCmd = ['python3', '-m', 'pvplot', delimiter.join(devPars)]
    printi(f'Executing: `{" ".join(subprocCmd)}`')
    # the following does not work as hoovering in menu area clears the statusBar
    #C_.Win.update_statusBar(msg)
    subprocess.Popen(subprocCmd, stdout=subprocess.PIPE)
    if dialog:  dialog.accept()

def get_namespace():
    """Return current namespace"""
    return currentDaTable().pypage.namespace.upper()

def rgbColorCode(text):
    """Return RGB color code according to text prefix"""
    colorDict = {'ERR':[255,170,170], 'UNK':[255,170,170], 'WAR':[255,255,150],
    '?':[231,157,237]}
    color = colorDict.get(text[:3])
    if not color: color = [255,255,255]
    return color

def split_slice(parNameSlice):
    """Decode 'name[n1:n2]' to 'name',[n1:n2]"""
    devParSlice = parNameSlice.split('[',1)
    if len(devParSlice) < 2:
        return devParSlice[0], None
    sliceStr = devParSlice[1].replace(']','')
    vrange = sliceStr.split(':',1)
    r0 = int(vrange[0])
    if len(vrange) == 1:
        vslice = (r0, r0+1)
    else:
        vslice = (r0, int(vrange[1]))
    #print(f'vslice: {vslice}')
    return devParSlice[0], vslice

def configColor(color):
    """Make QColor from the cell's color attribute"""
    c = QtGui.QColor(*color) if isinstance(color,(list,tuple))\
      else QtGui.QColor(color)
    return c

def mkColor(color):
    """Make color string for stylesheet"""
    if color is None:
        color = ColorOfDataField
    return 'rgb(%i,%i,%i)'%tuple(color) if isinstance(color,list) else str(color)

def check_path(path):
    """Check if path exists, create it if not"""
    from os import path as os_path, makedirs as os_makedirs
    try:
        if not os_path.exists(path):
            printi(f'check_path created new path:{path}')
            os_makedirs(path)
    except Exception as e:
        printe('in check_path '+path+' error: '+str(e))

#``````````````````Custom widgets`````````````````````````````````````````````
class PopupWindow(QW.QWidget):
    """Popup window for displaying text"""
    def __init__(self, title, text):
        if C_.popupWindow is not None:
            C_.popupWindow.close()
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
    """Spinbox associated with the Data Access Object.
    Inherited from pyqtgraph, which has useful features:
    - it does not react on frequent changes,
    - units are shown,
    - smart nudging.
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
        printv(f'QDoubleSpinBoxDAO {self.dao.name} int:{self.integer}, {ivalue}')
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
        c = mkColor(color)
        self.setStyleSheet((
            'color:black;min-height:14px;'
            f'styleSheet=background-color:{c};'
            #DNW'border-width:1px;border-style:solid;border-color:gray;border-radius: 10px;'
            #'color:darkblue;'
            #'font-weight: bold;'
            ))

    def contextMenuEvent(self, _event):
        # we don't need its contextMenu (activated on right click)
        printv(f'RightClick at spinbox {self.dao.name}')
        C_.Win.rightClick(self.dao)

    def do_action(self):
        """Set value to DAO if it has changed"""
        locked = Process_data_Lock.locked()
        idle = locked or DataAccessMonitor.currentDeliveryMode == 'Stopped'
        #printv(f'data delivery: {DataAccessMonitor.currentDeliveryMode}')
        printv(f'>do_action {idle,locked,pargs.readonly,self.dao.name}')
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
            printw(f'Could not set {self.dao.name} {widgetValue}')
            if isinstance(self.lastValue,(list,tuple)):
                #printw('DoubleSpinbox value is iterable (lite issue)?)')
                self.lastValue = self.lastValue[0]
            self.setValue(self.lastValue)
        else:
            self.lastValue = widgetValue

    def wheelEvent(self, event):
        event.ignore()

class QComboBoxDAO(QW.QComboBox):
    """ComboBox associated with the Data Access Object""" 
    def __init__(self, dao):
        super().__init__()
        self.setEditable(True)
        self.dao = dao
        try:
            v = self.dao.attr['value'][0]
        except:
            v = self.dao.attr['value']
        self.lastValue = v
        printv(f'QComboBoxDAO {self.dao.name}')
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
            printv(f'lastValue: {self.lastValue}')
            self.lineEdit().setText(self.lastValue)

    def setText(self,txt):
        #print(f'combo {self.dao.name} set to {txt}')
        self.lineEdit().setText(txt)

    def contextMenuEvent(self, _event):
        #print(f'RightClick at comboBox {self.dao.name}')
        C_.Win.rightClick(self.dao)

    def wheelEvent(self, event):
        event.ignore()

class QLineEditDAO(QW.QLineEdit):
    """LineEdit associated with the Data Access Object""" 
    def __init__(self,dao):
        super().__init__()
        # the following does not work if text overflows the cell
        QW.QLineEdit.setAlignment(self, QtCore.Qt.AlignLeft)
        self.dao = dao
        printv(f'QLineEditDAO {self.dao.name}')
        self.returnPressed.connect(self.handle_value_changed)

    def setText(self, txt):
        lineEdit = QW.QLineEdit
        color = rgbColorCode(txt)
        lineEdit.setText(self, txt)
        self.setStyleSheet(f'background-color: rgb{tuple(color)};')

    def handle_value_changed(self):
        txt = self.text()
        dtype = self.dao.attr.get('type')
        printv(f'lineedit changed to {txt}, expect {dtype}')
        try:
            v = t2v(txt,dtype)
            _r = self.dao.set(v)
        except:
            msg = f'Cannot set {self.dao.name} to {dtype} of {txt}'
            C_.Win.update_statusBar(msg)
            _r = False
        #if _r: return value back

    def contextMenuEvent(self,event):
        """Handle right-click context menu event for the widget."""
        if self.hasSelectedText():
            QW.QLineEdit.contextMenuEvent(self,event)
        else:
            C_.Win.rightClick(self.dao)

class QPushButtonDAO(QW.QPushButton):
    """PushButton associated with the Data Access Object""" 
    def __init__(self, dao, text=None):
        super().__init__()
        #print(f'QPushButtonDAO {dao.name}, text:{text}')
        self.dao = dao
        if not text:
            #text = self.dao.parName
            text = self.dao.devPar[1]
        self.setText(text)

        self.setStyleSheet("QPushButton{"
            #"background-color: lightBlue;"
            "background-color: qlineargradient(x1: 0, y1: 0, x2: 0, y2: 1,"
                "stop: 0 white, stop: 1 lightBlue);"
            #'border: 2px solid blue;'
            "border-style: solid;"
            "border-color: Gray;"
            "border-width: 2px;"
            "border-radius: 10px;}"
            #"font-weight: bold;"
            "QPushButton::pressed{background-color:pink;}"
        )
        self.clicked.connect(self.buttonClicked)

    def buttonClicked(self):
        self.dao.set(self.text())

    def contextMenuEvent(self,event):
        """Handle right-click context menu event for the widget."""
        try:
            hasSelectedText = self.hasSelectedText()
        except:
            hasSelectedText = False
        if hasSelectedText:
            QW.QLineEdit.contextMenuEvent(self,event)
        else:
            C_.Win.rightClick(self.dao)

class QPushButtonCmd(QW.QPushButton):
    """Pushbutton for launching external applications"""
    def __init__(self,text, cmd):
        self.cmd = cmd
        super().__init__(text)
        self.clicked.connect(self.handleClicked)

    def handleClicked(self):
        printv(f'clicked {self.cmd}')
        msg = f'launching {self.cmd}'
        C_.Win.update_statusBar(msg)
        subprocess.Popen(self.cmd, stdout=subprocess.PIPE, shell=True)

class MyTableWidget(QW.QTableWidget):
    """Custom TableWidget to handle right clicks"""
    def __init__(self, rows, columns, parent=None):
        super().__init__(rows, columns, parent)
        self.daTable = None
        self.setStyleSheet(#ISSUE: background-color setting has no effect
            "QPushButton{"
            #"background-color: lightBlue;"
            "background-color: qlineargradient(x1: 0, y1: 0, x2: 0, y2: 1,"
                "stop: 0 white, stop: 1 lightBlue);"
            #'border: 2px solid blue;'
            "border-style: solid;"
            "border-color: Gray;"
            "border-width: 2px;"
            "border-radius: 10px;}"
            #"font-weight: bold;"
            'QPushButton::pressed{background-color:pink;}'
        )

    def mousePressEvent(self,*args):
        button = args[0].button()
        #print(f'mousePress: {button}')
        item = self.itemAt(args[0].pos())
        try:
            row,col = item.row(),item.column()
        except:
            return
        if button == 2: # right button
            try:
                dao = self.daTable.pos2obj[(row,col)][0]
                #print( f'rclick{row,col}')
                if issubclass(type(dao),DataAccess):
                    #printv(f'RightClick at DAO {dao.name}')
                    C_.Win.rightClick(dao)
            except Exception as e:
                printw(f'Exception in mousePressEvent: {e}')
        else:
            super().mousePressEvent(*args)

    def set_daTable(self, daTable):
        self.daTable = daTable

    def sizeHint(self):
        hh = self.horizontalHeader()
        vh = self.verticalHeader()
        fw = self.frameWidth() * 2
        return QtCore.QSize(
            hh.length() + vh.sizeHint().width() + fw,
            vh.length() + hh.sizeHint().height() + fw)

class QSliderDAO(QW.QSlider):
    """Slider associated with the Data Access Object"""
    def __init__(self, orientation, dao, opLimits):
        super().__init__()
        self.dao = dao
        o = {'h':QtCore.Qt.Horizontal,'v':QtCore.Qt.Vertical}[orientation[0]]
        self.setOrientation(o)
        self.setTracking(False)
        self.maximum = 100
        self.setMaximum(self.maximum)
        self.setTickPosition(QW.QSlider.TicksBelow)
        self.setTickInterval(10)
        self.lastValue = self.dao.attr['value']
        if opLimits is None:
            opLimits = self.dao.attr.get('opLimits')
            if opLimits is None:
                opLimits = (0, self.maximum)
                printw(f'no oplimits for {self.dao.name}, assumed {opLimits}')
        self.opLimits = opLimits
        #self.setRange(*opLimits)
        #printi(f'opLimits for {dao.name} set to {opLimits}')
        self.valueChanged.connect(self.handle_value_changed)

    def slider2dao(self, handlePosition):
        v = (self.opLimits[1] - self.opLimits[0])/self.maximum*handlePosition
        return round(self.opLimits[0] + v, 9)

    def dao2slider(self, daoValue):
        opl,oph = self.opLimits
        v = int((daoValue - opl)/(oph - opl)*self.maximum)
        v = max(0, v)
        v = min(self.maximum, v)
        return v

    def handle_value_changed(self):
        handlePosition = self.value()
        printv(f'handle_value_change to {handlePosition} from {self.lastValue}')
        if self.lastValue == handlePosition:
            return
        self.lastValue = handlePosition
        value = self.slider2dao(handlePosition)
        if not self.dao.set(value):
            self.setValue(self.lastValue)

    def setValue(self, v):
        #STRANGE# it is callled multiple times in a row
        widgetValue = self.dao2slider(v)
        printv(f'setv {v, widgetValue}')
        self.lastValue = widgetValue# to disable calling handle_value_changed
        super().setValue(widgetValue)

    def contextMenuEvent(self, _event):
        """Handle right-click context menu event for the widget."""
        C_.Win.rightClick(self.dao)

class LED(QW.QWidget):
    """LED widget for indicating multiple states"""
    defaultColors = {
        None: 'gray',       # Disconnected
        0:    '#303030',    # OFF
        1:    'lime',       # ON
        2:    'yellow',     # Warning
        3:    'red',        # Fault
        4:    'cyan',       # Standby
    }
    def __init__(self, dao, parent=None, colors=None, size=24):
        super().__init__(parent)
        self.dao = dao
        self.colors = self.defaultColors.copy() if colors is None else colors
        self._value = None
        self.setFixedSize(size, size)

    @QtCore.pyqtSlot(object)
    def setValue(self, value):
        if self._value != value:
            self._value = value
            self.update()

    def value(self):
        return self._value

    def paintEvent(self, event):
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)

        d = min(self.width(), self.height())
        rect = QtCore.QRectF(1, 1, d - 2, d - 2)

        color = QtGui.QColor(self.colors.get(self._value, 'magenta'))

        gradient = QtGui.QRadialGradient(d * 0.35, d * 0.30, d * 0.7)
        gradient.setColorAt(0.0, color.lighter(180))
        gradient.setColorAt(0.4, color)
        gradient.setColorAt(1.0, color.darker(200))

        painter.setPen(QtGui.QPen(QtGui.QColor('#505050'), 1.5))
        painter.setBrush(gradient)
        painter.drawEllipse(rect)

    def contextMenuEvent(self, _event):
        """Handle right-click context menu event for the widget."""
        C_.Win.rightClick(self.dao)

#,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,
#''''''''''''''''''Main Window````````````````````````````````````````````````
def currentDaTable():
    return Window.tabWidget.currentWidget().daTable

class Window(QW.QMainWindow):
    """Main window"""
    bottomLine = None
    InitializationFinished = False
    tabWidget = None
    tableWidgets = []

    def __init__(self):
        QW.QWidget.__init__(self)
        menubar = self.menuBar()

        if pargs.restore:
            self.restorableParameters = []
            menubar.setStyleSheet('QMenuBar {'+StyleSheet_darkBackground+'}')
            fileMenu =  menubar.addMenu('&Snapshots')
            reloadItem = QW.QAction("&Reload", self\
            , triggered = self.reload_table)
            fileMenu.addAction(reloadItem)
            rpaItem = QW.QAction("Restore &all parameters", self\
            , triggered = self.restore_allParameters)
            fileMenu.addAction(rpaItem)
            rpItem = QW.QAction("Restore &selected parameters", self\
            , triggered = self.restore_parameters)
            fileMenu.addAction(rpItem)
        else:
            fileMenu =  menubar.addMenu('&File')
            reloadItem = QW.QAction("&Reload", self\
            , triggered = self.reload_table)
            fileMenu.addAction(reloadItem)

            editItem = QW.QAction("&Edit", self\
            , triggered = self.edit_table)
            fileMenu.addAction(editItem)

            commitItem = QW.QAction("&Commit", self\
            , triggered = self.commit_table)
            fileMenu.addAction(commitItem)

            saveItem = QW.QAction("&Save", self\
            , triggered = self.save_snapshot)
            fileMenu.addAction(saveItem)

            restoreItem = QW.QAction("Rest&ore", self\
            , triggered = self.restore_snapshot)
            fileMenu.addAction(restoreItem)

        self.load_tables()

        Window.tabWidget = detachable_tabs.DetachableTabWidget()
        if len(pargs.files) > 1:
            printv('tabWidget created')
        else:
            printv('tabWidget is hidden')
            Window.tabWidget.tabBar.hide()
        self.setCentralWidget(Window.tabWidget)
        #Window.tabWidget.addTab(self.tableWidget, self.tableWidget.daTable.pypage.title)
        #tab2 = QW.QLabel('Test Widget 2')
        #Window.tabWidget.addTab(tab2, 'Tab2')
        for _i,tableWidget in enumerate(Window.tableWidgets):
            title = tableWidget.daTable.pypage.title
            #print(f'Adding tab{i}: {title}')
            Window.tabWidget.addTab(tableWidget, tableWidget.daTable.pypage.title)

        exitItem = QW.QAction("E&xit", self, triggered = self.closeEvent)
        fileMenu.addAction(exitItem)

        viewMenu = menubar.addMenu('&View')
        self.tableHeaders = QW.QAction('&Table headers',
            self, checkable=True)
        self.tableHeaders.triggered.connect(self.update_headers)
        viewMenu.addAction(self.tableHeaders)
        self.hideMenubar = QW.QAction('&Hide Menubar and Statusbar',
            self, triggered = self.hide_menuBar)
        viewMenu.addAction(self.hideMenubar)
        plotItem = QW.QAction('&Plot selected items', self,
            triggered = self.plot_selectedAdopars)
        viewMenu.addAction(plotItem)
        corplotItem = QW.QAction('&Correlation plot', self,
            triggered=partial(self.plot_selectedAdopars, 'Correlation'))
        viewMenu.addAction(corplotItem)

        dataMenu = menubar.addMenu('&Data')
        dataMenu.addSection('Delivery')
        self.deliveryCombo = QW.QComboBox(self)
        #self.deliveryCombo.addItem('Delivery')
        for m in DataDeliveryModes:
            self.deliveryCombo.addItem(m)
        self.deliveryCombo.currentIndexChanged.connect(self.deliveryActionChanged)
        self.deliveryCombo.view().pressed.connect(self.deliveryActionPressed)
        self.objectTest1 = QtCore.QObject()# self is necessary here
        deliveryAction = QW.QWidgetAction(self.objectTest1)
        deliveryAction.setDefaultWidget(self.deliveryCombo)
        dataMenu.addAction(deliveryAction)

        helpMenu = menubar.addMenu('&Help')
        def wikiMenuAct():
            os_system(f'{Browser} https://github.com/ASukhanov/pypeto')
        wikiMenu = QW.QAction(f"About &{AppName}", self\
        , triggered = wikiMenuAct)
        helpMenu.addAction(wikiMenu)
        try:
            pageHelp = self.tableWidget.daTable.pypage.pageHelp
            helpMenu.addSeparator()
            def pageHelpAct():
                os_system(f'{Browser} {pageHelp}')
            pageHelpMenu = QW.QAction("About this &page", self\
            , triggered = pageHelpAct)
            helpMenu.addAction(pageHelpMenu)
        except Exception as e:
            printw(f'in pageHelp menu: {e}')

        self.update_statusBar(f'{AppName} version {__version__}')
        self.lostConnections = set()
        self.widgetColor = {}

        title = 'pypet '
        if pargs.device:
            title += pargs.device
        else:
            title += ','.join(pargs.files).replace('_pp','')
        self.setWindowTitle(title)
        #C_.Win.resize(350, 300)
        self.screenGeometry = QW.QDesktopWidget().screenGeometry().getRect()
        self.show()
        if pargs.geometry:
            self.move_mainWindow(np.fromstring(pargs.geometry, sep=','))

        self.timer = QtCore.QTimer()
        self.timer.timeout.connect(self.heartBeat)
        self.heartBeatTime = time.time()
        self.timer.start(1000)
        if pargs.restore:
            self.deliveryCombo.setCurrentText('Stopped')

    def move_mainWindow(self, relativeXY):
        """Move main window to relative position on the screen"""
        wh = self.screenGeometry[2:]
        #print(f'relativeXY:{relativeXY}, {wh}')
        xy = (np.array(relativeXY)*wh).astype('int')
        #print(f'xy = {xy}')
        self.move(*xy)

    def reload_table(self):
        currentMode = dataAccessMonitor.setup_dataDelivery('Stopped')# by some reason the __del__ is not always called in destructor
        self.load_table()
        dataAccessMonitor.setup_dataDelivery(currentMode)

    def load_tables(self):
        """Load table from saved snapshot"""
        for f in pargs.files:
            daTable = DaTable(f)
            self.tableWidget = MyTableWidget(*daTable.shape, self)
            self.tableWidget.set_daTable(daTable)
            self.tableWidget.setShowGrid(False)
            self.tableWidget.setSizeAdjustPolicy(
                QW.QAbstractScrollArea.AdjustToContents)
            self.tableWidget.verticalHeader().setVisible(True)
            try:
                self.columnAttributes = self.tableWidget.daTable.pypage.columns
            except Exception as e:
                printw(f'exception with columnAttributes {e}')
                self.columnAttributes = {}
            #self.tableWidget.setAlternatingRowColors(True)
            #self.tableWidget.setStyleSheet("alternate-background-color: red; background: lightGray; color: #6b6d7b; ")

            printv(f'```````````````````````Processing table {daTable.pypage.title}')
            self._process_daTable(daTable)
            printv(',,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,')
            self.tableWidget.cellClicked.connect(self.handleCellClicked)
            Window.tableWidgets.append(self.tableWidget)

        if pargs.hidemenubar:
            self.hide_menuBar()
        Window.InitializationFinished = True

    def edit_table(self):
        """Edit page file externally"""
        daTable = currentDaTable()
        cmd = f'xdg-open {daTable.file}'
        printi(f'executing: {cmd}')
        subprocess.Popen(cmd.split())

    def commit_table(self):
        """Commit and push changed page to github"""
        import getpass
        user = getpass.getuser()
        cf = currentDaTable().file
        cmd = (f'cd {pargs.configDir};'
        f' git commit {cf} -m"by {user} using {AppName}";'
        f' git push')
        printi(f'executing: {cmd}')
        os_system(cmd)

    def update_statusBar(self,msg):
        #print(f'update_statusBar:{msg}')
        self.statusBar().showMessage(msg)

    def _process_daTable(self, daTable):
        """Part of the load_table. Build par2objAndPos from pos2obj"""
        rows, columns = daTable.shape
        #print('>_process_daTable}')
        try:
            defaultColor = daTable.pypage.page['color']
        except AttributeError:# No page or color in the config module
            defaultColor = 'white'
        for row in range(rows):
            self.tableWidget.setRowHeight(row,20)# This setting has no effect, even for height=1
            #try:
            #  if daTable.pos2obj[(row,0)][0] is None:
            #          continue
            #except:   continue
            for col in range(columns):
                try: obj,cellAttribute = daTable.pos2obj[(row,col)]
                except Exception as e:
                    printv(f'Not an object @{row,col}: {e}')
                    continue
                if col == 0:
                    #print(f'col0: row{row} {cellAttribute}' )
                    height = cellAttribute.get('height')
                    if height is not None:
                        self.tableWidget.setRowHeight(row,height)

                for attribute,value in cellAttribute.items():
                    #if pargs.verbose: #printv(croppedText(f'handle cellAttributes{row,col}:{attribute,value}'))
                    if attribute == 'span':
                        try: spanCol,spanRow = value
                        except: spanRow,spanCol = 1,value
                        #print(f'merging {value} cells starting at {row,col}')
                        self.tableWidget.setSpan(row,col,spanRow,spanCol)

                if obj is None:
                    continue
                fgc = 'darkBlue'
                if isinstance(obj,str):
                    item = QW.QTableWidgetItem(str(obj))
                    #print(f'set cell{row,col} to {obj}')
                    flags = item.flags() & ~QtCore.Qt.ItemIsEditable
                    item.setFlags(flags)
                    item.setBackground(configColor(defaultColor))
                    self.set_tableItem(row,col, item,cellAttribute,fgColor=fgc)
                    continue
                elif isinstance(obj,list):
                    print (f'####rowCol{row,col} is list: {obj}')
                    self.set_tableItem(row,col,obj, cellAttribute, fgColor=fgc)
                    continue
                if not issubclass(type(obj), DataAccess):
                    msg = f'Unknown object@{row,col}: {type(obj)}'
                    raise NameError(msg)

                #``````the object is DataAccess```````````````````````````````````
                dataAccess = obj
                vslice = dataAccess.vslice
                #printv(f'DA object @{row,col}:{dataAccess.name}, vslice:{vslice}')
                gt = dataAccess.get_guiType(cellAttribute.get('attr'))
                if gt:
                    if not 'widget' in cellAttribute:
                        cellAttribute['widget'] = gt

                # store a list of row,col's as the same object may be addressed from several cells
                entry = daTable.par2objAndPos.get(dataAccess.name)
                if entry is None:
                    daTable.par2objAndPos[dataAccess.name] = (dataAccess, [((row,col),vslice)])
                else:
                    entry[1].append(((row,col),vslice))

                try:
                    item = QW.QTableWidgetItem(dataAccess.name)
                except Exception as e:
                    printw(f'Could not define Table[{row,col}]: {e}')
                    print('Traceback: '+repr(traceback.format_exc()))
                    continue

                # deduct the cell type from DAO
                self.set_tableItem(row, col, item, cellAttribute, dataAccess)
        #printv(croppedText(f'par2objAndPos: {daTable.par2objAndPos}'))
        self.tableWidget.resizeColumnsToContents()
        #self.tableWidget.setColumnWidth(0,60)
        if self.columnAttributes:
            try:
                #print(f'columnAttributes:{self.columnAttributes}')
                for column,form in self.columnAttributes.items():
                    width = form.get('width')
                    if not width:
                        continue
                    #printv(f'setting columnWidth{type(column),column-1,type(width),width}')
                    self.tableWidget.setColumnWidth(column-1, width)
            except Exception as e:
                printe(f'wrong ColumnWidths: {column,width}')
        self.tableWidget.horizontalHeader().setVisible(False)
        self.tableWidget.verticalHeader().setVisible(False)

    def update_headers(self):
        self.tableWidget.horizontalHeader().setVisible(self.tableHeaders.isChecked())
        self.tableWidget.verticalHeader().setVisible(self.tableHeaders.isChecked())

    def hide_menuBar(self):
        self.menuBar().setVisible(False)
        self.statusBar().setVisible(False)

    def set_tableItem(self,row,col,item,attributes,dataAccess=None,fgColor=None):
        """Set table item according to cell or DAO attributes""" 
        cellName = item.text()
        #printv(f'set_tableItem {cellName}@{row,col}: attributes:{attributes}')

        # collect item attributes from columnAttributes, and update them with cell attributes
        cattr = self.columnAttributes
        fmt = cattr.get('format')
        try:
            fullAttributes = cattr[col+1].copy()
        except:
            fullAttributes = {}
        fullAttributes.update(attributes)
        #if pargs.verbose: #printv(croppedText(f'fullAttr of {cellName}: {fullAttributes}'))

        paintItDark = False
        iValue = '?'
        description = None
        if dataAccess:
            # overwrite DAO description with the cell description
            try:    dataAccess.attr['desc'] = fullAttributes['desc']
            except: pass

            initial = attributes.get('initial')
            v = dataAccess.attr.get('value')
            if v is None:
                #printv(f'Not settable: {cellName}')
                # should not return here
                pass
            iValue = iterable(v)
            printv(f'initial of {cellName}:{iValue}')
            if pargs.restore:
                writable = 'W' in attributes['features']
                try:
                    if writable:
                        printv(f'initial of {cellName}: {initial}, now:{v}')
                        if initial != v:
                            self.restorableParameters.append((row,col))
                            #print(f'parameter {cellName}={v} differs from snapshot={initial}')
                            paintItDark = True
                except Exception as e:
                    printw(f'in writable initial: {e}')
            if initial is not None:
                iValue = iterable(initial)
            txt = v2t(iValue, fmt=fmt)
            units = dataAccess.attr.get('units')
            if units is not None:
                printv(f'units:{units}')
                txt += ' '+units

            # this section is valid only for non-scalar daoPars
            try:
                #print(f'QTableWidgetItem({txt})')
                item = QW.QTableWidgetItem(txt)
                item.setBackground(QtGui.QColor(*rgbColorCode(txt)))
            except Exception as e: 
                printw(f'in re-item {cellName}@{row,col}:{e}')
            if not dataAccess.is_editable():
                #print(f'item {dataAccess.name} is not editable')
                flags = item.flags() & ~QtCore.Qt.ItemIsEditable
                item.setFlags(flags)

            description = dataAccess.attr.get('desc')
            #print(f'desc of {cellName}: {description}')

        cellFgColor = fullAttributes.get('fgColor')
        if cellFgColor:
            fgColor = cellFgColor
            del fullAttributes['fgColor']
        if fgColor:
            item.setForeground(QtGui.QBrush(QtGui.QColor(fgColor)))

        font = fullAttributes.get('font')
        if font:
            try:
                font = QtGui.QFont(*font)
            except:
                printw(f'font not accepted for {row+1,col+1}:{font}')
                font = None
        isItemWidget = False
        bgColor = attributes.get('color')
        for attribute,value in fullAttributes.items():
            #item.setTextAlignment(QtCore.Qt.AlignCenter)
            if attribute in ('span','width','text', 'font', 'desc',
              'attr', 'initial', 'features', 'opLimits', 'height', 'format'):
              # these are processed in the _process_daTable()
                continue
            if attribute == 'color':
                item.setBackground(configColor(value))
            elif attribute[:4] == 'just':# justify
                d = {'l':QtCore.Qt.AlignLeft, 'c':QtCore.Qt.AlignCenter\
                , 'r':QtCore.Qt.AlignRight}
                a = d.get(value[0])
                if a:
                    #print(f'justify {cellName} {value}')
                    item.setTextAlignment(a)
            elif attribute == 'launch':
                #print(f'launch@{row,col}: {attributes}')
                isItemWidget = True
                pbutton = QPushButtonCmd(cellName, value)
                pbutton.setStyleSheet(
                    "background-color: qlineargradient(x1: 0, y1: 0, x2: 0, y2: 1,"
                    f"stop: 0 white, stop: 1 {bgColor});"
                )
                if font:
                    pbutton.setFont(font)
                self.tableWidget.setCellWidget(row, col, pbutton)
                #DNW#description = 'Launch: '+value
                continue
            elif attribute == 'widget':
                isItemWidget = True
                printv(f"widget at {row,col}: {value}, color:{attributes.get('color')}")
                if dataAccess is None:
                    return
                if value == 'spinbox':
                    #print(f'ivalue: {iValue}')
                    ##TODO fix for LITE:
                    try:
                        v = iValue[0]
                    except:
                        print('FixMe')
                        v = iValue['value'][0]
                    i = isinstance(v,int)
                    printv(f'>spinbox in {row,col} changed to {("float","int")[i]} {v}')
                    widget = QDoubleSpinBoxDAO(dataAccess,bgColor)
                    bgColor = None
                    #widget.setOpts(format=fmt)# does not work
                    widget.setValue(v)
                elif value == 'combo':
                    widget = QComboBoxDAO(dataAccess)
                    widget.setText(txt)
                elif value == 'lineEdit':
                    printv( f'>lineEdit:{row,col}')
                    widget = QLineEditDAO(dataAccess)
                    widget.setText(v2t(iValue, fmt=fmt))
                elif value == 'button':
                    printv( f">button: {cellName.rsplit(':',1)[-1]}")
                    txt = fullAttributes.get('text')
                    widget = QPushButtonDAO(dataAccess,txt)
                elif value == 'hslider':
                    printv(f'setValue {value} for slider in {row,col}')
                    opLimits = fullAttributes.get('opLimits')
                    widget = QSliderDAO('horizontal',dataAccess, opLimits)
                    widget.setValue(iValue[0])
                elif value == 'vslider':
                    opLimits = fullAttributes.get('opLimits')
                    widget = QSliderDAO('vertical',dataAccess, opLimits)
                    widget.setValue(iValue[0])
                elif value == 'led':
                    widget = LED(dataAccess)
                    widget.setValue(iValue[0])
                else:
                    printw('Not supported widget(%i,%i):'%(row,col)+value)
                    return
                if paintItDark:
                    widget.setStyleSheet(StyleSheet_darkBackground)
                if font:
                    widget.setFont(font)
                    font = None
                if description is not None:
                    widget.setToolTip(description)
                if bgColor is not None:
                    widget.setStyleSheet(f'background-color:{bgColor}')
                self.tableWidget.setCellWidget(row, col, widget)
            elif attribute == 'embed':
                isItemWidget = True
                self.embed(row, col, value)
            else:
                printw('not supported attribute(%i,%i):'%(row,col)+attribute)

        if font:
            #print(f'setting font {font} for {cellName}')
            item.setFont(font)

        #printv('setting item(%i,%i): '%(row,col)+str(item))
        if not isItemWidget:
            self.tableWidget.setItem(row, col, item)
        if description is not None:
            item.setToolTip(description)

    def closeEvent(self, *_args):
        """Called when the window is closed"""
        printi('>closeEvent')
        EventExit.set()
        print('Waiting for dataAccessMonitor thread to exit')
        if C_.embeddedProcess is not None:
            try:
                print('killing the embedded process')
                C_.embeddedProcess.kill()
            except: pass
        print('popupWindow:',C_.popupWindow)
        if C_.popupWindow is not None:
            print('closing the popup window')
            C_.popupWindow.close()
        #print('>sys.exit(1)')
        #sys.exit(1)
        print('<closeEvent')

    def handleItemPressed(self, _item):
        #printv('pressed[%i,%i]'%(item.row(),item.column()))
        return

    def handleItemDoubleClicked(self, _item):
        #print(f'DoubleClicked {item.row(),item.column()}')
        return

    def handleItemClicked(self, item):
        #print(f'Clicked {item.row(),item.column()}')
        self.handleCellClicked(item.row(),item.column())

    def handleCellDoubleClicked(self, _x,_y):
        #print(f'Cell DoubleClicked {x,y}')
        return

    def handleCellClicked(self, row,column):
        self.tableWidget.item(row,column)
        #print(f'Cell clicked {row,column}')

    def update(self,a):
        #printv('window update',a)
        tableItem = self.tableWidget.item(2,1)
        try:
            tableItem.setText(str(a[0]))
        except Exception as e:
            printw('in tableItem.setText:'+str(e))

    def rightClick(self, dataAccess):   #TODO: do not use QMessageBox
        """Handle right click on DataAccess object"""
        attributes = dataAccess.attr
        #print(f'RightClick on {dataAccess.name}, attr:{attributes}')
        devPar = dataAccess.name
        l = list(attributes.keys())
        l.remove('value')
        l.append('value')
        l.remove('desc')
        l.insert(0,'desc')
        txt = 'PV: '+devPar+'\n'
        for attr in l:
            v = attributes[attr]
            vv = datetime.fromtimestamp(v).strftime('%y-%m-%d_%H:%M:%S')\
              if attr.startswith('timestampS') else v2t(v, 300, fmt='%.12g')
            try:
                if attr == 'value' and len(v) > 1:
                    attr = f'value[{len(v)}]'
            except: pass
            txt += attr+':\t'+vv+'\n'
        #print(f'popup text:\n{txt}')
        # popupWindow.setDetailedText(txt)
        C_.popupWindow = PopupWindow(f'Info on {dataAccess.name}', txt)
        features = attributes.get('features','RWE')
        #print(f'features of {dataAccess.name}: {features}')
        if 'R' in features:
            # readable parameter can be plotted
            btPlot = QW.QPushButton('Plot', self)
            #plotType = 'StripChart' if attributes['count'] == 1 else 'Snapshot'
            plotType = None # pvplot is smart enough
            vslice = dataAccess.vslice
            #print(f'pvplot {devPar}, {vslice}')
            if dataAccess.vslice is not None:
                devPar += f'[{vslice[0]}:{vslice[1]}]'
            if len(self.tableWidget.selectedItems()) == 0:
                btPlot.clicked.connect(partial(pvplot, [devPar], plotType, C_.popupWindow))
            else:
                btPlot.clicked.connect(self.plot_selectedAdopars)
            C_.popupWindow.layout().addWidget(btPlot)
        if 'W' in features:
            btHistory = QW.QPushButton('History', self)
            btHistory.clicked.connect(partial(self.parameterHistory, C_.popupWindow, devPar))
            C_.popupWindow.layout().addWidget(btHistory)

    def heartBeat(self):
        """Heartbeat task, connected to QT timer. It checks if all devices are alive"""
        t = time.time()
        if t - self.heartBeatTime < 10.:
            return
        self.heartBeatTime = t
        #print('>heartBeat')
        daTable = currentDaTable()
        namespace = get_namespace()
        #print(f'>heartbeat namespace: {namespace}')

        # determine the parameter name to check for heartbeat based on the namespace
        if namespace == 'ADO':
            parName = 'version'
        elif namespace == 'LITE':
            parName = 'run'
        elif namespace in ['EPICS','PVA']:
            parName = 'HEARTBEAT'# server should post IocStats PVs
        else:
            printe(f'Not supported namespace: {namespace}')
            return

        # 
        for devName,daoDict in daTable.deviceMap.items():
            # check if device is alive by requesting parName parameter
            dao = list(daoDict.values())
            #print(f'HB, devName, devPar: {devName,firstDevPar}')
            try:
                access = dao[0].Access
                _r = access.get((devName,parName), timestamp=False)
                if devName in self.lostConnections:
                    printw(f'Heartbeat on {devName} is recovered')
                    self.lostConnections.remove(devName)
                    self.connectionRecovered(devName, daTable)
            except Exception as e:
                if not devName in self.lostConnections:
                    printw(f'No heartbeat from {devName}: {e}')
                    self.lostConnections.add(devName)
                    self.connectionLost(devName, daTable)
        #printvv('<heartbeat')

    def connectionLost(self, host, daTable):
        """Handle lost connection to a device, paint all its cells pink"""
        printw(f'Lost connection to {host}')
        for devPar,ObjAndPos in daTable.par2objAndPos.items():
            dev,_par = devPar.rsplit(':',1)
            _obj,rowCols = ObjAndPos
            if dev == host:
                #print(f'paint it pink: {rowCols}')
                for rowColSlice in rowCols:
                    rowCol,_vslice = rowColSlice
                    item = self.tableWidget.item(*rowCol)
                    widget = self.tableWidget.cellWidget(*rowCol)
                    #print(f'item: {item}, widget:{widget}')
                    if widget:
                        #print(f'widget at {rowCol} color:{widget.style()}')
                        widget.setStyleSheet('background-color:pink')
                    else:
                        item.setBackground(QtGui.QColor('pink'))

    def connectionRecovered(self, host, daTable):
        """Handle recovered connection to a device, paint all its cells white"""
        printw(f'Connection to {host} is restored')
        for devPar,ObjAndPos in daTable.par2objAndPos.items():
            dev,_par = devPar.rsplit(':',1)
            _obj,rowCols = ObjAndPos
            if dev == host:
                #print(f'paint it white: {rowCols}')
                for rowColSlice in rowCols:
                    rowCol,_vslice = rowColSlice
                    item = self.tableWidget.item(*rowCol)
                    widget = self.tableWidget.cellWidget(*rowCol)
                    if widget:
                        widget.setStyleSheet('background-color:white')
                    else:
                        item.setBackground(QtGui.QColor('white'))

    def embed(self, row, col, program):
        """Embed external window into a cell."""
        if pargs.dont_embed:
            return
        print(f'Executing: "{program}"')
        try:
            C_.embeddedProcess = subprocess.Popen(
                program.split(), stdout=subprocess.PIPE) # pylint: disable=consider-using-with
        except Exception as e:
            printe(f'Could not launch process "{program}": {e}')
            sys.exit(0)
        self.embedArgs = (row,col,program)
        self.embedCountdown = 10
        self.embedTimer = QtCore.QTimer()
        self.embedTimer.timeout.connect(self.embed_later)
        self.embedTimer.start(1000)

    def embed_later(self):
        """Try to embed the external window into the cell."""
        row,col,program = self.embedArgs
        self.embedCountdown -= 1
        #print(f'embed_later({self.embedArgs} {self.embedCountdown})')
        if not self.embedCountdown:
            printe(f'Failed to embed {program}')
            self.embedTimer.stop()
        try:
            # using pid2winid.sh
            #winid_bytes = subprocess.check_output(['pid2winid.sh', f'{C_.embeddedProcess.pid}'])
            # using xdotool, much faster:
            winid_bytes = subprocess.check_output(['xdotool','search','--pid',\
            f'{C_.embeddedProcess.pid}'])
            printi(f'WinId of the "{program}" identified: {winid_bytes}')
            winid_txt = winid_bytes.decode().replace('\n','')
            #winid = int(winid_txt,16)#pid2winid.sh
            winid = int(winid_txt)
        except:#Exception as e:
            printi((f'Will try {self.embedCountdown} more times to embed "'\
            f'{program}" to cell {row,col}'))#: {e}')
            return
        embed_window = QtGui.QWindow.fromWinId(winid)
        embed_widget = QW.QWidget.createWindowContainer(embed_window,
            self)#, QtCore.Qt.FramelessWindowHint)
        self.tableWidget.setCellWidget(row, col, embed_widget)
        self.embedTimer.stop()

    def plot_selectedAdopars(self, plotType=None):
        """Plot selected parameters using pvplot"""
        devPars = []
        selecteItems = self.tableWidget.selectedItems()
        daTable = currentDaTable()
        for item in selecteItems:
            row,col = item.row(), item.column()
            dao = daTable.pos2obj[(row,col)][0]
            if not isinstance(dao, DataAccess):
                continue
            devPar = dao.name
            vslice = dao.vslice
            if vslice is None:
                devPars.append(devPar)
            else:
                devPars.append(f'{devPar}[{vslice[0]}:{vslice[1]}]')
        pvplot(devPars, plotType)

    def parameterHistory(self, dialog, devPar):
        """Launch setHistory viewer"""
        printi(f'launch: setHistory {devPar}')
        try:
            subprocess.Popen(['setHistory',devPar])
            if dialog:  dialog.accept()
        except FileNotFoundError as e:
            printw('setHistory app is not available')
        except Exception as e:
            printe(f'Could not launch setHistory for "{devPar}": {e}')

    def deliveryActionChanged(self,*_):
        mode = self.deliveryCombo.currentText()
        #print(f'deliveryActionChanged: {mode, DataAccessMonitor.currentDeliveryMode}')
        dataAccessMonitor.setup_dataDelivery(mode)

    def deliveryActionPressed(self,*_):
        mode = self.deliveryCombo.currentText()
        #print(f'deliveryActionPressed: {mode}')
        if mode == 'Stopped':
            dataAccessMonitor.setup_dataDelivery(mode)

    def get_snapshotDirectory(self):
        """Get snapshot directory according to pargs"""
        snapshotDir = os.path.abspath(pargs.configDir)
        #printv(f'pargs.file:{pargs.file}, pargs.device:{pargs.device}')
        if pargs.files:
            daTable = currentDaTable()
            daTable.file.rsplit('/',1)
            relativeFilename = daTable.file.rsplit('/',1)[-1].replace('_pp.py','')
            snapshotDir += '/Snapshots/' + relativeFilename
            snapshotDir += '/'
        else: # should not happen
            snapshotDir += 'devices/'
        if pargs.device:
            snapshotDir += pargs.device+'/'
        snapshotDir = snapshotDir.replace('.','_')# filename with dot cannot be included
        printv(f'snapshotDir: {snapshotDir}')
        return snapshotDir

    def save_snapshot(self):
        snapshotDir = self.get_snapshotDirectory()
        # module name cannot have dots in the name
        fnamePart = time.strftime(f'pp%Y%m%d_%H%M')
        fname = self.confirm_snapshot(snapshotDir, fnamePart+'_pp.py')
        if fname is None:
            return
        check_path(snapshotDir)
        fname = snapshotDir + fname
        row = []
        rows = [row]
        prevrowNumber, prevcolNumber = 0,0
        daTable = currentDaTable()
        for key, value in daTable.pos2obj.items():
            #print(f'row,col:{key}, obj:{value[0]}, attr:{value}')
            rowNumber,colNumber = key
            if rowNumber > prevrowNumber:
                # append empty rows, if any
                for _i in range(prevrowNumber, rowNumber):
                    rows.append([])
                prevrowNumber = rowNumber
                prevcolNumber = 0
            # accumulate cells in the row
            row = rows[-1]
            if colNumber > prevcolNumber:
                # append empty columns, if any
                for _i in range(prevcolNumber, colNumber-1):
                    row.append(' ')
                prevcolNumber = colNumber
            obj,attr = value
            # do not need initial values for non-writable parameters
            #print(f'attr: {attr}')
            #features = attr.get('features','RWE')
            features = attr.get('features','')
            writable = 'W' in features
            if writable:
                value = obj.get()
                if isinstance(value,dict):# LITE case
                    value = value['value']
                if obj.vslice is None:
                    attr['initial'] = value
                #else: #TODO
                #    attr['initial'] = value[vslice[0]:vslice[1]]
            if not writable:
                #print(f'deleting initial from {obj,attr}')
                try:    del attr['initial']
                except: pass
            txt = value[0] if isinstance(obj,str) else obj.name
            _v = {txt:attr}
            #print(f'Appending row {len(row)}: {v}')
            row.append({txt:attr})
            #except Exception as e:
            #    printe(f'in save_snapshot:{e}')
        content = (
f'#Saved pypet snapshot.\n'
f'class PyPage():\n'
f'    def __init__(self, **_):\n'
#f'        dev = "{cnsName}"\n'
f'        self.namespace = "{daTable.pypage.namespace}"\n'
f'        self.title = "{fnamePart}"\n'
 '        self.rows = [\n'
    )
        for row in rows:
            content += f'{row},\n'
        content += ']\n'

        try:
            with open(fname,'w', encoding="utf-8") as of:
                of.write(content)
            msg = f'Snapshot saved to {fname}'
            C_.Win.update_statusBar(msg)
            printi(f'Snapshot saved to {fname}')
        except Exception as e:
            C_.Win.update_statusBar(f'ERROR: saving {fname}: {e}')

    def confirm_snapshot(self, dirname, fname):
        """Confirm snapshot file name and directory"""
        d = QW.QMessageBox(self)
        #d.setIcon(QW.QMessageBox.Information)
        d.setStandardButtons(QW.QMessageBox.Save | QW.QMessageBox.Cancel)
        d.setWindowTitle('Confirm snapshot')
        txt = f'Please confirm to save snapshot to directory:\n{dirname}\n'
        txt += 'under following file name:'
        #d.setText(txt)
        lb = QW.QLabel(txt, self)
        d.layout().addWidget(lb,0,0)
        #d.setInformativeText('Please confirm:')
        le = QW.QLineEdit(fname, self)
        d.layout().addWidget(le,1,0)
        ok = d.exec_() == QW.QMessageBox.Save
        return le.text() if ok else None

    def restore_snapshot(self):
        """Restore snapshot by launching a new pp process"""
        snapshotDir = self.get_snapshotDirectory()
        #print(f'rsnap: {pargs.file}')
        #snapshotDir = ConfigDirectory+'Snapshots/'+pargs.file[:-3]#remove _pp
        x,y,w,_h = self.geometry().getRect()
        x += w
        rx = round(x/self.screenGeometry[2],3)
        ry = round(y/self.screenGeometry[3],3)
        cmd = f'python3 -m {AppName} -r -e -g{rx},{ry} -c{snapshotDir}'
        printi(f'cmd: {cmd}')
        subprocess.Popen(cmd.split())#,stdout=subprocess.PIPE)

    def restore_parameters(self):
        """Restore selected parameters to their initial values from snapshot"""
        selectedParameters = self.tableWidget.selectedItems()
        printi(f'selectedPPars:{selectedParameters}')
        for item in selectedParameters:
            row,col = item.row(), item.column()
            self.restore_parameter(row, col)
        self.reload_table()

    def restore_allParameters(self):
        """Restore all restorable parameters to their initial values from snapshot"""
        for row,col  in self.restorableParameters:
            self.restore_parameter(row, col)
        self.reload_table()

    def restore_parameter(self, row, col):
        """Restore parameter at (row,col) to its initial value from snapshot"""
        try:
            dao,attr = Window.daTable.pos2obj[(row,col)]
            devPar = dao.devPar
            val = attr['initial']
            #print(f'restore {devPar, val}')
            #r = Access.set(parName.rsplit(':',1) + [val])
            _r = dao.Access.set(list(devPar) + [val])
            widget = self.tableWidget.cellWidget(row,col)
            widget.setStyleSheet(StyleSheet_lightBackground)
        except Exception as e:
            printw(f'in restore_parameter:{e}')
#,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,
#``````````````````Reactor on data change`````````````````````````````````````
def MySlot(listOfParNames):
    """Slot to process data ready from DataAccessMonitor.
    If listOfParNames is None, update all parameters.
    """
    with Process_data_Lock:
        printv(f'>MySlot received event: {listOfParNames}')
        tableWidget = Window.tabWidget.currentWidget()
        daTable = tableWidget.daTable
        printv(f'daTable: {daTable.pypage.title}')
        if listOfParNames is None:
            daRowCols = daTable.par2objAndPos.values()
        else:
            daRowCols = [daTable.par2objAndPos[i] for i in  listOfParNames]
        errMsg = ''
        if dataAccessMonitor.Perf:
            ts = timer()
        for datAccess,rowCols in daRowCols:
            for rowColSlice in rowCols:
                printv(f'dao {datAccess.name}, rowColSlice: {rowColSlice}')
                rowCol,vslice = rowColSlice
                # datAccess is DataAccess object, rowCol is (row,column)
                try:
                    currentValue = datAccess.currentValue if vslice is None else\
                    datAccess.currentValue[vslice[0]:vslice[1]]
                except:
                    #printw(f'currentValue not available for {datAccess.name}')
                    continue
                #if pargs.verbose:#do not use #printv here, could be time consuming
                #    print(croppedText(f'updating DA{rowColSlice}: {datAccess.name, currentValue}'))
                try:
                    if 'R' not in datAccess.attr['features']:
                        #print(f'not readable {datAccess.name}')# cannot rely on this, many parameters are not properly marked
                        pass
                except:
                    pass
                if isinstance(datAccess,str):
                    printw('logic error')
                    continue
                try:
                    #val = datAccess.currentValue['v']# 'liteServer
                    val = [currentValue]
                    #printv('val:%s'%str(val)[:100])
                    if val is None:
                        try:
                            tableWidget.item(*rowCol).setText('none')
                        except:  pass
                        continue
                    if datAccess.guiType == 'spinbox':
                        #print('DAO '+datAccess.name+' is spinbox '+str(val[0]))
                        #try:    v = int(val[0])#DNW with QDoubleSpinBox
                        #except: v = float(val[0])
                        v = val[0]
                        if isinstance(v,(list,tuple)):
                            #printw('mySlot: spinbox value is iterable (lite issue)?')
                            v = v[0]
                        oldVal = tableWidget.cellWidget(*rowCol).value()
                        #print(f'spinbox {datAccess.name} change from {oldVal} to {v}')
                        if oldVal == v:
                            #print('no need to change spinbox')
                            continue
                        #try:       v = v[0]
                        #except:    pass
                        tableWidget.cellWidget(*rowCol).setValue(v)
                        continue
                    if datAccess.guiType =='bool':
                        #printv('DAO '+datAccess.name+' is bool')
                        state = tableWidget.item(*rowCol).checkState()
                        #printv('DAO '+datAccess.name+' is bool = '+str(val)+', state:'+str(state))
                        if val[0] != (state != 0):
                            #print('flip')
                            tableWidget.item(*rowCol).setCheckState(val[0])
                        continue

                    # get text presentation of the item
                    if len(val) > 1:
                        #printv('DAO '+datAccess.name+' is list')
                        txt = v2t(val)
                    else:
                        val = val[0]
                        #printv('DAO '+datAccess.name+' is '+str(type(val)))
                        _obj,cellAttr = daTable.pos2obj[rowCol]
                        fmt = cellAttr.get('format')
                        txt = v2t(val, fmt=fmt)
                        units = datAccess.attr.get('units')
                        if units:
                            txt += ' '+units

                    widget =  tableWidget.cellWidget(*rowCol)
                    if not widget:
                        widget = tableWidget.item(*rowCol)
                    widget.setText(txt)
                    if isinstance(val, str):
                        try: widget.setBackground(QtGui.QColor(*rgbColorCode(txt)))##TODO:restore old color
                        except: pass
                except Exception as e:
                    errMsg = 'MySlot ' + str(e)
                    printw(errMsg)
                    print('Traceback: '+repr(traceback.format_exc()))
                    break
        if dataAccessMonitor.Perf: print('GUI update time: %.4f'%(timer()-ts))
        #printv(f'<MySlot processed data')
        if errMsg:
            C_.Win.update_statusBar('WRN: '+errMsg) #Issue, it could be long delay here
#,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,
#````````````````````````````Data provider````````````````````````````````````
class DataAccessMonitor(QtCore.QObject):
    """Data provider. Class attributes:
    Perf:       enables performance monitoring if True.
    SignalSourceDataReady: signal that data ready from the source.
    hostDAOs:   map of host:aggregatedDAO, the aggregatedDAO is a list of all
                data access objects, requested from this host
    currentDeliveryMode:  current data delivery mode.
    ---------------
    Methods:
    __init__:   initializes the object.
    setup_dataDelivery(modeTxt):  sets up data delivery mode.
    _stop():    stops data delivery.
    _setup_asyncDelivery():  sets up asynchronous data delivery.
    _stop_asyncDelivery(): stops asynchronous data delivery.
    _callback(*args, **kwargs):  callback from ADO on data ready.
    _setup_pollingDelivery():  sets up polling data delivery.
    _stop_pollingDelivery(): stops polling data delivery.
    _thread_proc():  thread procedure for polling data delivery.
    _process_data(dataDict):  process data dictionary received from ADO or EPICS.

    Inheritance from QtCore.QObject is needed for qt signal/slot paradigm.
    """
    Perf = False
    #SignalSourceDataReady = QtCore.Signal(object)# for qtpy
    SignalSourceDataReady = QtCore.pyqtSignal(object)# for PyQt5/6
    hostDAOs = {}##TODO: why not to use Window.daTable.deviceMap directly
    currentDeliveryMode = 'Stopped'
    def __init__(self):
        # for signal/slot paradigm we need to call the parent init
        super().__init__()
        #printv('connecting to MySlot')
        self.SignalSourceDataReady.connect(MySlot)
        self.pollingInterval = 0.

    def setup_dataDelivery(self, modeTxt:str):
        """modeTxt legal values:
        Asynchronous:  for asynchronous,
        Polling 1 s:    polling with 1 s interval
        Polling 10 s:   polling with 10 s interval
        Polling 1 min:  polling with 1 min interval
        Stopped:        stop data delivery
        """
        #print(f'>setup_dataDelivery {modeTxt}')
        mode = modeTxt[:4]
        if mode not in ['','Stop']:
            #print('Calling _stop')
            self._stop()

        if len(self.hostDAOs) == 0:
            for _i,tableWidget in enumerate(Window.tableWidgets):
                #print(f'Adding ado PVs for tab{i}')
                daTable = tableWidget.daTable
                #print(f'setup_dataDelivery: {daTable.deviceMap}')
                self.hostDAOs.update(daTable.deviceMap)
        #print(f'hostDAOs: {self.hostDAOs}')
        self.pollingInterval = DataDeliveryModes[modeTxt]
        func = {'Asyn':self._setup_asyncDelivery,
                'Poll':self._setup_pollingDelivery,
                'Stop':self._stop}.get(mode)
        if func:
            func()
        previousMode = DataAccessMonitor.currentDeliveryMode
        DataAccessMonitor.currentDeliveryMode = modeTxt
        return previousMode

    def _stop(self):
        #print('Call _stop_asyncDelivery from _stop')
        self._stop_asyncDelivery()
        self._stop_pollingDelivery()

    def _setup_asyncDelivery(self):
        #print(f'>_setup_asyncDelivery {list(self.hostDAOs.keys())}')
        self._stop_pollingDelivery()
        #print(self.hostDAOs.items())
        for _host,daoDict in self.hostDAOs.items():
            aggregatedDAO = list(daoDict.values())
            for dao in aggregatedDAO:
                #print(f'_setup_asyncDelivery {dao}')
                devPar = dao.devPar
                try:
                    _r = dao.Access.subscribe(self._callback, devPar)
                    printv(f'subscribed to {devPar}')
                except Exception as e:
                    printw(f'Could not subscribe for {devPar}: {e}')
                    #sys.exit(1)
        #print('<setup_async')

    def _stop_asyncDelivery(self):
        # cancell all subscriptions
        #print(f'>_stop_asyncDelivery {list(self.hostDAOs.keys())}')
        for _host,daoDict in self.hostDAOs.items():
            aggregatedDAO = list(daoDict.values())
            for dao in aggregatedDAO:
                #print(f'_stop_asyncDelivery {dao}')
                if isinstance(dao,str):
                    continue
                try:
                    dao.Access.unsubscribe()#dao.devPar)
                except Exception as e:
                    printw(f'In unsubscribing {dao.devPar}: {e}')

    def _callback(self, *args, **kwargs):
        """Note. ADO provides data dictionary as args[0].
        But EPICS - all in kwargs."""
        with Process_data_Lock:
            #printv(croppedText(f'>DataAccessMonitor.cb:{args,kwargs}'))
            pars = None
            if len(args) > 0:# ADO way
                pars = self._process_data(args[0])
            if len(kwargs) > 0:
                pars = self._process_data(kwargs)
            #print(f'>DataAccessMonitor pars:{pars}')
            if pars is not None:
                self.SignalSourceDataReady.emit(pars)

    def _setup_pollingDelivery(self):
        # start the receiving thread
        #print('Call stop_asyncDelivery from setup_pollingDelivery')
        self._stop_asyncDelivery()
        thread = threading.Thread(target=self._thread_proc)
        thread.start()

    def _stop_pollingDelivery(self):
        self.pollingInterval = 0.# this will terminate the polling hread_proc
        time.sleep(.1)

    def _thread_proc(self):
        printi('>polling delivery thread ------------------------------')
        while not EventExit.is_set() and self.pollingInterval != 0.:
            # collect data from all hosts and fill daTable with data
            dataReceived = True
            for host,daoDict in self.hostDAOs.items():
                # get values of all parameters from the host
                aggregatedDAO = list(daoDict.values())
                try:
                    access = aggregatedDAO[0].Access
                except KeyError:
                    printw('in _thread_proc: DAO disappeared')
                    self.pollingInterval = 0.
                    break
                #print(f'host,dao:{host,aggregatedDAO}')
                if DataAccessMonitor.Perf: ts = timer()
                devPars = [i.devPar for i in aggregatedDAO]
                #printv(f'devPars: {devPars}')
                try:
                    r = access.get(*devPars)
                    #print(f'got:{r}'[:300])
                except Exception as e:
                    msg = f'ERR.PP: failed to get parameters from device {host}: {e}'
                    printw(msg)
                    if C_.Win:
                        C_.Win.update_statusBar(msg)
                        C_.Win.connectionLost(host)
                    dataReceived = False
                    break
                if not isinstance(r,dict):
                    printw('ERR.PP. unexpected response: '+str(r)[:80])
                    break
                if DataAccessMonitor.Perf:
                    print(f'retrieval time from {host} = {timer()-ts:.4f}')

                printv('>thread_proc._process_data')
                self._process_data(r)

            if dataReceived:
                #print(f'SignalSourceDataReady')
                self.SignalSourceDataReady.emit(None)
            EventExit.wait(self.pollingInterval)
        printi('<thread_proc')

    def _process_data(self, devDict):
        # update GUI elements
        #print(f'got:\n{devDict}')
        datAccess = []
        for hostDevParTuple,parDict in devDict.items():
            if hostDevParTuple == 'ppmuser':
                continue
            #if pargs.verbose>1: printv(croppedText(f'update GUI objects of {hostDevParTuple,parDict}'))
            # liteServer returns {'host:dev':{par1:{prop1:{},...},...}},
            def update_pv(hostDevPar, valDict):
                """Update data dictionary of the hostDevPar in the daTable.
                Use dict.append to replace old values"""
                #if pargs.verbose: printv(croppedText(f'par,valDict:{hostDevPar,valDict}'))
                try:
                    daTable = currentDaTable()
                    dataAccess = daTable.par2objAndPos[hostDevPar][0]
                    dataAccess.currentValue = valDict
                    dataAccess.attr['value'] = valDict
                    datAccess.append(hostDevPar)
                except KeyError as _e:
                    #printv(f'The hostDevPar {_e} is not for current tableWidget')
                    pass

            if isinstance(hostDevParTuple,tuple):
                hostDevPar = ':'.join(hostDevParTuple)
                valDict = parDict['value']
                update_pv(hostDevPar, valDict)
            else: #liteServer provide data keyed with hostDev, not devPar
                hostDev = hostDevParTuple
                for par, pd in parDict.items():
                    hostDevPar = hostDev+':'+par
                    update_pv(hostDevPar, pd['value'])
        return datAccess
dataAccessMonitor = DataAccessMonitor()
#,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,
#``````````````````Data access object`````````````````````````````````````````
class DataAccess():
    """Base class for accessing Data Access Object (aka EPICS PV).
    Exception is thrown if anything gets wrong.
    """
    Access = None
    Namespace = 'None'

    def __init__(self, cnsNameDev, parName='*', vslice=None):
        self.name = ':'.join((cnsNameDev,parName))
        self.devPar = cnsNameDev,parName
        #printv(f'>DataAccess constructor {self.devPar}')
        self.attr = self.info()
        #printv(f'attr of {self.name}: {self.attr}')
        self.vslice = vslice

    def __str__(self):
        return f'DA({self.name})'

    def info(self):
        """Return all attributes of the DAO: value, description etc."""
        return {}

    def set(self,val):
        """Set value of the DAO"""
        printv(f'>set {self.name} to {type(val)} {val}')
        if pargs.readonly:
            printw(f'Cannot set {self.name}: readonly mode')
            return False
        try:
            ok = DataAccess.Access.set(self.name.rsplit(':',1) + [val])
            printv(f'ok={ok}')
        except Exception as e:
            msg = f'in DataAccess:{e}'
            printw(msg)
            C_.Win.update_statusBar('WRN: '+msg)
            ok = False
        return ok

    def get(self):
        """Get value of the DAO"""
        r = DataAccess.Access.get(self.devPar)
        return tuple(next(iter(r.values())).values())[0]

    def get_guiType(self, features=None):
        """Determine GUI type of the Data Access Object"""
        #self.attr.update(features)
        if features:
            self.attr['features'] = features
        self.guiType = None
        try:    
            v = self.attr['value']
        except: 
            return self.guiType
        #print(f'>gui_type of {self.name}={v}')
        iv = iterable(v)
        #printv(croppedText(f'iv:{iv}'))
        if self.is_editable():
            #printv(croppedText(f'guitype attr:{self.name,self.attr}'))
            if iv[0] is None:
                self.guiType = 'button'
            elif 'legalValues' in self.attr:
                self.guiType =  'combo'
            elif isinstance(iv[0], (int, float)):
                self.guiType =  'spinbox' if len(iv) == 1 else 'lineEdit'
            elif isinstance(iv[0], str):
                self.guiType =  'lineEdit'
            elif isinstance(iv[0], bool):
                self.guiType =  'bool'
        #print(f'guiType of {self.name}:{self.guiType}')
        return self.guiType
        
    def is_editable(self):
        #printv(croppedText(f"is_ed {self.name}\n{self.attr}"))
        try:
            page_is_editable = DaTable.CurrentPage.page['editable']
        except Exception as _e:
            page_is_editable = True
        if not page_is_editable:
            return False
        try:    r = 'E' in self.attr['features']
        except: r = True
        try:
            if self.name[-4:].upper() == '_RBV':
                r = False
        except: pass
        return r

    def is_readable(self):
        r = 'R' in self.attr['features']
        return r

class DataAccess_epics(DataAccess):
    """Access to EPICS namespace"""
    def info(self):
        if not DataAccess.Access:
            try:
                from . import cad_epics# This is standard location
            except:
                from cad_epics import epics as cad_epics
            DataAccess.Access = cad_epics
            printi(f'Imported cad_epics {DataAccess.Access.__version__}')
            DataAccess.Namespace = 'EPICS'
        #devParName = self.name.rsplit(':',1)
        devPar = self.devPar
        r = DataAccess.Access.info(devPar)
        #print(f'info:{r}')
        ret = next(iter(r.values()))
        #print(f'ret:{ret}')
        return ret

class DataAccess_pva(DataAccess):
    """Access to EPICS PVAccess namespace"""
    def info(self):
        if not DataAccess.Access:
            try:
                from . import cad_pvaccess# This is standard location
            except:
                from cad_pvaccess import pvaccess as cad_pvaccess
            DataAccess.Access = cad_pvaccess
            printi(f'Imported cad_pvaccess {DataAccess.Access.__version__}')
            DataAccess.Namespace = 'PVA'
        devPar = self.devPar
        r = DataAccess.Access.info(devPar)
        ret = next(iter(r.values()))
        return ret

class DataAccess_lite(DataAccess):
    """Access to liteServer parameters through liteAccess.Access"""
    def info(self):
        if not DataAccess.Access:
            import liteaccess
            printi(f'Imported liteaccess {liteaccess.__version__}')
            DataAccess.Access = liteaccess.Access
            DataAccess.Access.set_dbg(max(pargs.verbose-1,0))
            if DataAccess.Access.__version__ < '3.0.0':
                print(f'liteAccess version should be > 3.0.0, not {DataAccess.Access.__version__}')
                sys.exit(1)
            DataAccess.Namespace = 'LITE'
        try:
            info = DataAccess.Access.info(self.devPar)
        except Exception as e:
            printe(f'exception getting info for {self.devPar}: {e}')
            sys.exit(1)
        if self.devPar[1] != '*':
            # add 'value' to info
            vdict = DataAccess.Access.get(self.devPar)
            v = vdict[self.devPar]['value']
            info[self.devPar[1]]['value'] = v
        printv(croppedText(f'LITE info({self.devPar}):{info}',300))
        #r = info[self.devPar[0]] if self.devPar[1] == '*'\
        #    else info[self.devPar[0]][self.devPar[1]]
        r = info if self.devPar[1] == '*' else info[self.devPar[1]]
        return r

class DataAccess_ado(DataAccess):
    """Access to ADO parameters"""
    def info(self):
        if not DataAccess.Access:
            try:
                from cad_io import adoaccess
            except:
                printe('The cad_io module is not available in the python environment.')
                sys.exit(1)
            printi(f'Imported cad_io.adoaccess {adoaccess.__version__}')
            DataAccess.Access = adoaccess.IORequest()
            #self.namespace = 'ADO'
            DataAccess.Namespace = 'ADO'
        ret = {}
        dev,par = self.name.rsplit(':',1)

        # essential properties:
        essProps = {'value':'value', 'description':'desc'\
        , 'legalValues':'legalValues', 'opLow':'opLow', 'opHigh':'opHigh'\
        , 'engLow':'engLow', 'engHigh':'engHigh'}

        devInfo = DataAccess.Access.info(dev)
        if par == '*':
            return devInfo
        if len(devInfo) == 0:
            raise LookupError(f'No such name {dev}')
        self.props = devInfo[par]
        #print(f'props:{self.props}')
        if len(self.props) == 0:
            printw(f'parameter {dev,par} discarded')
            sys.exit(0)
        if self.props['value']['type'] == 'VoidType':
            val = None
        else:
            # do not catch exception here, it will be handled one level up
            val = DataAccess.Access.get((dev,par), timestamp=False)
            val = val[(dev,par)]['value']
        ret['value'] = val
        ret['type'] = self.props['value']['type']
        ret['count'] = self.props['value']['count']
        ret['features'] = self.props['value']['features']
        ret['ppmSize'] = self.props['value']['ppmSize']
        for prop in self.props:
            #printv(f'adding property for {dev,par}: {prop}')
            if prop == 'value':
                continue
            try:
                propVal = DataAccess.Access.get((dev,par,prop), timestamp=False)
                #print(f'propVal:{propVal}')
                propVal = propVal[(dev,par)][prop]
                ret[prop] = propVal
            except Exception as e:
                printw(f'Could not get {dev,par,prop}: {e}')
                continue

        if essProps['engLow'] in ret:
            ret['engLimits'] = ret.get('engLow'), ret.get('engHigh')
        if essProps['opLow'] in ret:
            ret['opLimits'] = ret.get('opLow'), ret.get('opHigh')

        if 'legalValues' in ret:
            #printv(f"lv:{ret['legalValues']}")
            ret['legalValues'] = (ret['legalValues']).split(',')
            #ret['legalValues'] = (ret['legalValues']).split(',')
        #if pargs.verbose: printv(croppedText(f'info of {dev,par}:{ret}'))
        return ret
#,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,
#``````````````````Data access table``````````````````````````````````````````
class DaTable():
    """DataAccess table maps: parameter to (row,col) and (row,col) to object"""
    def __init__(self, moduleFile):
        self.par2objAndPos = {}# map of {parameterName:dataAccessObject,[(row,col),vslice]}
        self.pos2obj = {}#      map of {(row,col):dataAccessObject}
        self.deviceMap = {}#    map of {deviceName:[dataAccessObject,...]}
        self.pypage = None
        self.file = None

        self._configModule = None
        maxcol = 0
        configDir = pargs.configDir

        #``````````read conguration file into config dictionary```````````````
        from importlib import import_module, reload
        moduleFile = moduleFile.replace(configDir,'',1)
        module = moduleFile.replace('/','.')
        if len(module) == 0:
            sys.exit(0)

        try:
            if self._configModule is not None:
                self._configModule = reload(self._configModule)
                printi(f'Module {module} reloaded')
            else:
                printi(f'importing {configDir}/{moduleFile}.py')
                self._configModule = import_module(module)
        except ModuleNotFoundError as e:
            printe(f'Trying to import {configDir}/{moduleFile}.py: {e}')
            sys.exit(0)
        self.file = self._configModule.__file__
        printv(f'Importing {self.file}')
        try:
            if pargs.instance is None:
                self.pypage = self._configModule.PyPage()
            else:
                self.pypage = self._configModule.PyPage(instance=pargs.instance)
        except AttributeError as e:
            m = self._configModule
            printi(f'Making pypage from old-formatted module {m.__name__}')
            class PyPage():
                pass
            pypage = PyPage()
            pypage.title = m.__name__
            pypage.namespace = m._Namespace
            pypage.rows = m._Rows
            try:    pypage.columns = m._Columns
            except: pass
            self.pypage = pypage

        print('='*79)
        #print(f'file: {self.file}')
        try:
            rows = self.pypage.rows
            _title = self.pypage.title
            #print(f'title: {_title}')
        except:
            printe('No rows in the PyPage')
            sys.exit(1)
        printi(f'Imported: {self.file}')
        #,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,
        dead_devices = set()
        def evaluate_string(key):
            # detect if it is a data object, return object and attributes
            rdict = {'obj':key, 'attr':{}}
            printv(f'evaluating string:{key}')
            if key == '':
                return rdict

            try:
                ns = self.pypage.namespace.upper()
                pvInfo = {'LITE':DataAccess_lite, 'EPICS':DataAccess_epics,
                'PVA':DataAccess_pva, 'ADO':DataAccess_ado}[ns]
            except Exception as e:
                printe(f'Exception in setting namespace. {e}')
                sys.exit(1)

            # Check if the string refers to a data object
            # The data object string should contain ':' in the middle       
            lettersAndDigits = string.ascii_letters+string.digits
            specialChars = '_-.:[];!@#$%&?{}'
            isdao = all(e in lettersAndDigits+specialChars for e in key)
            edgeAreOk = not any(e in ':.<>();\'\"' for e in key[0]+key[-1])
            #printv(f'isdao {key}: {isdao}, edgeAreOk {edgeAreOk}')
            isdao = (isdao and edgeAreOk and ':' in key)

            if isdao:
                printv(f'dao:{key}')
                devPar, vslice = split_slice(key)
                dev,par = devPar.rsplit(':',1)
                #printv(f'dev,par,vslice: {dev,par,vslice}')
                if dev in dead_devices:
                    txt = '?'
                    return {'obj':'?', 'attr':{'color':rgbColorCode(txt)}}
                try:
                    #print(f'pvInfo: {pvInfo}')
                    obj = pvInfo(dev, par, vslice)
                    rdict['obj'] = obj
                    #printv(croppedText(f'ns:{obj.namespace}, obj {obj.name}:{obj}, attr:{obj.attr}'))
                except ConnectionRefusedError:
                    printw(f'connection refused to {key}')
                    #check if whole device is in question
                    printi(f'check for dead device: {dev,par}')
                    try: #if we cannot access the device version then it is assumed dead
                        _r = pvInfo(dev, 'version')
                    except:
                        dead_devices.add(dev)
                    return {'obj':'?', 'attr':{}}
                except Exception as e:
                    # do not comment the next line or loose an exception
                    printe(f'Could not access object {key}')
                    sys.exit(1)
                    # try: #if we cannot access the device version then it is assumed dead
                    #     print(f'try to get info on device version')
                    #     r = pvInfo(dev, 'version')
                    # except:
                    #     print(f'no version, device assumed dead')
                    #     dead_devices.add(dev)
                    # return {'obj':'?', 'attr':{}}

                # for table we need only obj, desc, initial and features
                value = obj.attr.get('value')
                #print(f'vslice: {vslice}, value:{value}')
                if vslice is not None:
                    initial = value[vslice[0]:vslice[1]]
                else:
                    initial = value
                rdict['attr'] = {
                  'desc': obj.attr.get('desc',''),
                  'initial': initial}
                #print(croppedText(f"ra:{rdict['attr']}, {obj.attr.get('features')}"))
                try:
                    rdict['attr']['features'] = obj.attr['features']
                except: pass
            return rdict

        def evaluate_cell(cell):
            """Evaluate cell detect if it is data access object,
            collect object's features and combine them with the cell's 
            attributes."""
            if isinstance(cell, str):
                return evaluate_string(cell)
            rdict = {'obj':None, 'attr':{}}
            if isinstance(cell, int):   # ignore int
                return rdict
            printv(f'cell:{cell}')
            if not isinstance(cell, dict):
                printw(f'Cell is {type(cell)} not dict: {cell}')
                return rdict

            # cell is  dict
            key,attr = next(iter(cell.items()))
            #printv(f'key,attr:{key,attr}')
            rdict = evaluate_string(key)
            # combine (and replace if same) with the cell's attributes
            rdict['attr'].update(attr)
            return rdict

        for row,rlist in enumerate(rows):
            if rlist is None:
                continue
            #if pargs.verbose: printv(croppedText(f'row,rlist:{row,rlist}', 500))
            nCols = len(rlist)

            rowAttr = {}
            col = -1
            for cell in rlist:
                col += 1
                #if pargs.verbose:
                #printv( croppedText(f'processing cell:{cell}'))
                cdict = evaluate_cell(cell)
                #if pargs.verbose: print(croppedText(f'registered obj{row,col}: {cdict}'))
                obj = cdict['obj']

                if col == 0 and obj == 'ATTRIBUTES':
                    rowAttr = cdict['attr']
                    col -= 1
                    nCols -= 1
                    continue

                cellAttr = rowAttr.copy()
                cellAttr.update(cdict['attr'])
                #print(f'cellAttr:{row,col,cellAttr}')
                self.pos2obj[(row,col)] = obj, cellAttr.copy()

                if issubclass(type(obj), DataAccess):
                    dev,par = obj.name.rsplit(':',1)

                    # do not request configuration parameters
                    try:
                        printv(f"features:{obj.attr['features']}")
                        f = obj.attr.get('features')
                        if f:
                            if 'C' in f:
                                printi(f'Not requested config parameter {dev,par}')
                                continue
                        if obj.attr['value'] is None:
                            printv(f'Not requested None parameter {dev,par}')
                            continue
                    except Exception as e:
                        printw(f'exception in attr of {dev,par}: {e}')
                        continue

                    #if pargs.verbose: print(croppedText(f'requesting dev.par:{dev,par}, {obj.attr}'))
                    if dev in self.deviceMap:
                        self.deviceMap[dev][obj.name] = obj
                    else: self.deviceMap[dev] = {obj.name:obj}

            maxcol = max(maxcol,nCols)
            row += 1

        self.shape = row,maxcol
        printv( f'daTable created, shape: {self.shape}')
        #for key,value in self.pos2obj.items(): print(f'{key}:{value}')
        printv(croppedText(f'deviceMap:{self.deviceMap}'))

def build_temporary_pvfile(cnsName):
    module = '_Device_pp'
    fname = pargs.configDir+f'{module}.py'
    def open_tmpFile():
        f = open(fname,'w')
        return f

    #printi('>build_temporary_pvfile for namespace {pargs.access} CNS: {cnsName}')
    ns = pargs.access.upper()
    if ns in ['EPICS','PVA']:
        printe('-EPICS does not support device introspection')
        sys.exit(1)
    elif    ns == 'ADO':
        da = DataAccess_ado(cnsName)
        cnsInfo = da.attr
    elif    ns == 'LITE':
        da = DataAccess_lite(cnsName)
        cnsInfo = da.attr
    else:
        printe(f'Not supported data object access interface: {pargs.access}')
        sys.exit(None)
    if len(cnsInfo) == 0:
        printe(f'The {cnsName} is not a valid data object')
        sys.exit(None)
    printv(croppedText(f'cnsInfo: {cnsInfo}'))

    f = open_tmpFile()
    content = (
f'#Automatically created configuration file for {AppName}, Version 3.0.0.\n'
f'class PyPage():\n'
f'    def __init__(self, **_):\n'
f'        dev = "{cnsName}"\n'
f'        self.namespace = "{ns}"\n'
f'        self.title = "{cnsName}"\n'
 '        self.columns = {\n'
 '          1: {"justify": "center", "color": [220,220,220]},\n'
 '          2: {"width": 100},\n'
 '        }\n'
 '        self.rows = [\n'
    )
    #ignored = []#('fecName',)
    for parName in cnsInfo:
        #if parName in ignored:
        #    continue
        content += f'["{parName}", dev+":{parName}"],\n'

    content  += ']\n'
    f.write(content)
    f.close()
    printi(f'Temporary module created: {fname}')
    return module
#,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,
#`````````````````````````````````````````````````````````````````````````````
def run():
    """Main function to run the application"""
    #global Win
    sys.path.append(pargs.configDir)

    # the --zoom should be handled prior to QtWidgets.QApplication
    for i,argv in enumerate(sys.argv):
        if argv.startswith('-z'):
            zoom = argv[2:]
            if zoom == '':
                zoom = sys.argv[i+1]
            print(f'zoom: `{zoom}`')
            os.environ["QT_SCALE_FACTOR"] = zoom
            break
    qApp = QApplication([])

    if pargs.files:
        # add _pp suffix to filenames
        for i,f in enumerate(pargs.files):
            if pargs.files[i][-3:] != '_pp':
                pargs.files[i] += '_pp'
    else:
        if pargs.device:
            printw(('The dao have been provided in the command line,\n'\
            ' local configuration will be build'))
            moduleFile = build_temporary_pvfile(pargs.device)
            pargs.files = [moduleFile]
        else:
            pargs.files = select_files_interactively(pargs.configDir)
            printv(f'pargs.files: {pargs.files}')
            l = len(pargs.configDir)
            if pargs.files[0][:l] == pargs.configDir:
                pargs.files[0] = pargs.files[0][l:]

    # Instantiate the GUI
    C_.Win = Window()

    if pargs.restore:
        #dataAccessMonitor.setup_dataDelivery('Stopped')
        pass
    else:
        dataAccessMonitor.setup_dataDelivery('Asynchronous')

    # arrange keyboard interrupt to kill the program
    import signal
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    
    #start GUI
    try:
        qApp.instance().exec_()
        #sys.exit(qApp.exec_())
    except Exception as _e:#KeyboardInterrupt:
        # # This exception never happens
        printi('keyboard interrupt: exiting')
    dataAccessMonitor.setup_dataDelivery('Stopped')
    EventExit.set()

