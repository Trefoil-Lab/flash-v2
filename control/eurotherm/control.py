from PyQt6.QtCore import QObject, QRunnable, QEventLoop, pyqtSignal, pyqtSlot
import time
import sched
import random
import math
import sys
import datetime
from threading import Thread, Lock, Event
from queue import SimpleQueue, Empty
from .eurotherm2400 import Eurotherm2400, Eurotherm2400Sim
from .signals import (
    GuiSignals, 
    ControlSignals,
    SampleSignals,
    Status,
    Data,
)
from .process import (
    SegmentType,
    Segment,
    SampleConf,
    Interface,
    Events,
)
from .processor import ProcessRunner
from control.data import EurothermData
from control.saver import SaveRunner

RAMP_INTERVAL_S = 1
LOOP_SLEEP_S = 0.05
SIM = False

class ControlRunner(QRunnable):
    def __init__(
        self,
        gui_signals : GuiSignals,
        control_signals : ControlSignals
    ):
        super().__init__()
        self.signals = control_signals
        self.gui_signals = gui_signals
        self.status = Status()

        # events for communication with process control thread
        self.sample_signals = SampleSignals()
        self.sample_signals.newDataSig.connect(self.receiveState)
        self.events = Events(Event(), Event(), Event())

        # connect gui events to handlers
        self.gui_signals.jumpSig.connect(self.jump)
        self.gui_signals.startSig.connect(self.start)
        self.gui_signals.stopSig.connect(self.stop)
        self.gui_signals.pauseSig.connect(self.pause)
        self.gui_signals.resumeSig.connect(self.resume)
        self.gui_signals.connectSig.connect(self.connect)
        self.gui_signals.exitSig.connect(self.exit)

        # eurotherm lock object for thread safety
        self.eurotherm_lock = Lock()

        # set up saving
        self.data_queue = SimpleQueue()

    def run(self):
        print('Control thread starting.')

        self.eventloop = QEventLoop()
        self.eventloop.exec()

    ######################
    # GUI event handlers #
    ######################

    def exit(self):
        self.stop()
        self.eventloop.exit()

    def connect(self, eurotherm_port : str, eurotherm_addr : int,):
        self.signals.connectingSig.emit()
        if SIM:
            self.eurotherm = Eurotherm2400Sim(
                eurotherm_port,
                eurotherm_addr
            )
        else:
            self.eurotherm = Eurotherm2400(
                eurotherm_port,
                eurotherm_addr,
            )
        self.eurotherm.target_setpoint = 0
        self.status.connected = True
        self.signals.connectedSig.emit()

    def start(self):
        self.events.stop.clear()

        def set_sp(val):
            self.eurotherm.target_setpoint = val
        def meas() -> EurothermData:
            return EurothermData(
                timestamp=datetime.datetime.now().timestamp(),
                time=time.monotonic(),
                setpoint=self.eurotherm.target_setpoint,
                process_value=self.eurotherm.process_value
            )
        
        self.signals.startingSig.emit()

        self.process_thread = ProcessRunner(
            segs=self.segments,
            start_value=self.eurotherm.process_value,
            interface=Interface(
                lock=self.eurotherm_lock,
                set_val=set_sp,
                get_val=lambda: self.eurotherm.target_setpoint,
                meas=meas,
                events=self.events
            ),
            sample=SampleConf(
                interval=1,
                sample_signals=self.sample_signals,
                data_queue=self.data_queue
            )
        )

        self.save_thread = SaveRunner(
            filepath=datetime.datetime.now().strftime('%y-%m-%d-%H%M_eurotherm.csv'),
            memo=f'eurotherm {self.segments=}',
            data_queue=self.data_queue,
            stop_event=self.events.stop
        )

        self.save_thread.start()
        self.process_thread.start()

        self.status.running = True
        self.signals.startedSig.emit()

    def stop(self):
        self.signals.stoppingSig.emit()

        self.events.stop.set()
        try:
            self.process_thread.join() # wait for process thread to stop
            self.save_thread.join()
        except AttributeError:
            pass
        self.events.pause.clear()
        self.events.jump.clear()
        self.status.running = False

        self.signals.stoppedSig.emit()

    def pause(self):
        self.signals.pausingSig.emit()
        self.events.pause.set()
        self.status.paused = True
        self.signals.pausedSig.emit()

    def resume(self):
        self.signals.resumingSig.emit()
        self.events.pause.clear()
        self.status.paused = False
        self.signals.resumedSig.emit()

    def jump(self):
        self.signals.jumpingSig.emit()
        self.events.jump.set()

    ###################################
    # process control thread handlers #
    ###################################

    def receiveState(self, data : Data):
        # receive ramp/hold status, rate, and process value from
        #   process control thread. calculate estimated time remaining
        #   etc and forward to gui
        status = f'{data.segment_index + 1} '
        if data.paused:
            status += 'PAUSED '
        status += f'{data.segment.type.name}'
        match data.segment.type:
            case SegmentType.RAMP:
                rem = abs(data.set_point - data.segment.target) / abs(data.segment.rate)
                status += f' to {data.segment.target} at {data.segment.rate}\N{DEGREE SIGN}C/s, {rem:.1f}s remaining'
            case SegmentType.HOLD:
                elapsed = time.monotonic() - data.segment.entered
                rem = data.segment.time - elapsed
                status += f' {rem:.1f}s remaining'
        
        self.signals.statusSig.emit(
            status, # status string
            data,
        )
