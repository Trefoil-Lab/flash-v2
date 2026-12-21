"""
Utility classes for the process control thread.
"""

from dataclasses import dataclass
from enum import Enum
from typing import NamedTuple, Callable, ClassVar
from threading import Lock, Event
from queue import SimpleQueue
from PyQt6.QtCore import QObject

from control.data import (
    EurothermData
)


class SegmentType(Enum):
    """
    Type of process segment: END, HOLD, or RAMP.
    * `END`: end of process
    * `HOLD`: maintain value for set duration
    * `RAMP`: ramp from current value to target value at rate
    """
    END = 0
    HOLD = 1
    RAMP = 2

@dataclass
class Segment:
    """
    Specify segment of a process.
    """
    type : SegmentType
    target : float | None
    rate : float | None # / sec
    time : float | None # hold time
    entered : float | None = None # time hold entered, for internal use

class Interface(NamedTuple):
    """
    Callback functions and other objects used by the process thread to
    interface with the process.
    """
    lock : Lock
    set_val : Callable[[float], None]
    get_val : Callable[[], float]
    meas : Callable[[], EurothermData]
    events : Events

class SampleConf(NamedTuple):
    """
    Configuration of sample collection.
    """
    interval : float
    sample_signals : QObject
    data_queue : SimpleQueue

class Events(NamedTuple):
    """
    Events used to communicate with the process thread.
    """
    stop : Event
    pause : Event
    jump : Event