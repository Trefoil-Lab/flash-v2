from dataclasses import dataclass
from enum import Enum
from PyQt6.QtCore import QObject, QRunnable, pyqtSignal, pyqtSlot
from .process import Segment

@dataclass
class Status:
    connected : bool = False
    running : bool = False
    paused : bool = False

@dataclass
class Data:
    time : float
    segment : Segment
    segment_index : int
    set_point : float
    process_value : float
    paused : bool

class GuiSignals(QObject):
    jumpSig = pyqtSignal()
    startSig = pyqtSignal()
    stopSig = pyqtSignal()
    pauseSig = pyqtSignal()
    resumeSig = pyqtSignal()
    connectSig = pyqtSignal(str, int) # com port, address
    exitSig = pyqtSignal()

class ControlSignals(QObject):
    connectingSig = pyqtSignal()
    connectedSig = pyqtSignal()
    startingSig = pyqtSignal()
    startedSig = pyqtSignal()
    stoppingSig = pyqtSignal()
    stoppedSig = pyqtSignal()
    pausingSig = pyqtSignal()
    pausedSig = pyqtSignal()
    resumingSig = pyqtSignal()
    resumedSig = pyqtSignal()
    jumpingSig = pyqtSignal()
    jumpedSig = pyqtSignal()
    statusSig = pyqtSignal(str, Data)

class SampleSignals(QObject):
    """
    Signals from sampler thread
    """
    newDataSig = pyqtSignal(Data)