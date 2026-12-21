import sched
import time
import sys
import math
import random
from threading import Thread, Lock, Event

from control.eurotherm.process import (
    Segment,
    SegmentType,
    Interface,
    SampleConf
)
from control.data import (
    EurothermData
)
from control.eurotherm.signals import (
    Data,
    SampleSignals,
)
from util.const import (
    RAMP_INTERVAL_S
)


# TODO adjust priorities and actually use them
SAMPLE_PRIORITY = 1
MOVE_PRIORITY = 1
PULSE_PRIORITY = 1


class ProcessRunner(Thread):
    """
    Generic segmented process controller. Uses functions passed as
    arguments to ramp or hold set points. Also capable of pulsed
    operation.
    """
    def __init__(self,
                segs : list[Segment],
                start_value : float,
                interface : Interface,
                sample : SampleConf
    ):
        """
        Initialize the process thread.

        Args:
            segs (list[Segment]): list of process segments
            start_value (float): initial setpoint
            pulse (PulseConfNative | PulseConfEmulated): pulse configuration
            interface (Interface): functions and object used to interface with the process
            sample (SampleConf): data collection configuration
        """
        # TODO start value?
        # TODO end behavior?
        super().__init__()

        self.segs = segs
        self.start_value = start_value
        self.interface = interface
        self.events = interface.events
        self.sample_interval = sample.interval
        self.data_queue = sample.data_queue
        self.sample_signals = sample.sample_signals

        self.new_segs : list[Segment] = None
        self.new_start : float | None = None
        self.new_segs_lock = Lock()
        self.next_move : sched.Event = None
        self.update_event = Event()

        self.idx = 0
        self.paused = False

    def run(self):
        sc = sched.scheduler(time.monotonic, time.sleep)
        self.start_time = time.monotonic()
        sc.enterabs(self.start_time + self.sample_interval,
                    SAMPLE_PRIORITY, self.sample, 
                    (sc, self.start_time + self.sample_interval)
        )

        self.interface.set_val(self.start_value)
        self.schedule_next_move(sc)

        while not self.events.stop.is_set():

            if self.update_event.is_set():
                # if we are told to start again / change segments
                self.handle_update(sc)
                    
                self.update_event.clear()

            if self.events.jump.is_set():
                # if we are told to jump to the next segment
                print('jump!')
                try:
                    sc.cancel(self.next_move)
                except ValueError:
                    pass
                self.idx += 1
                self.events.jump.clear()
                self.schedule_next_move(sc)

            if not self.paused and self.events.pause.is_set():
                # we have just now entered pause
                print('paused')
                self.paused = True
                try:
                    sc.cancel(self.next_move)
                except ValueError:
                    pass
                # TODO notify of pause?
                
                if self.segs[self.idx].type == SegmentType.HOLD:
                    # if we are in a hold, subtract the time we have already held
                    #   from the prescribed hold time
                    elapsed = time.monotonic() - self.segs[self.idx].entered
                    self.segs[self.idx].time -= elapsed

            elif self.paused and not self.events.pause.is_set():
                # we have just been unpaused, so schedule next change
                print('unpausing')
                self.paused = False
                self.schedule_next_move(sc)

            sc.run(False) # run any pending actions

        # if we are here, we received stop signal
        with self.interface.lock:
            self.interface.set_val(0)
        sc.queue.clear() # clear scheduler queue
        sys.exit() # close thread



    def update(self, segs : list[Segment], start : float | None = None):
        """
        Inform process thread to update segments continue with the
        first segment. If start is None, start from current value.
        Otherwise, set value to start then continue. Intended for external use.

        Args:
            segs (list[Segment]): new segments
        """ 
        with self.new_segs_lock:
            self.new_segs = segs
            self.new_start = start
        self.update_event.set()

    def handle_update(self, sc : sched.scheduler):
        """
        Handle updates. For internal use.

        Args:
            sc (sched.scheduler): scheduler
        """
        with self.new_segs_lock:
            if not self.new_segs is None:
                self.segs = self.new_segs
                self.idx = 0
                if not self.new_start is None:
                    with self.interface.lock:
                        self.interface.set_val(self.start)
                if not self.next_move is None:
                    sc.cancel(self.next_move) # cancel old next move
        self.schedule_next_move(sc) # schedule next move

    def schedule_next_move(self, sc : sched.scheduler):
        """
        Determine when next setpoint change needs to occur, based
        on current segment. Schedule the next change. For internal use.

        Args:
            sc (sched.scheduler): scheduler
        """
        # TODO maybe use enterabs with target time for less drift
        if self.paused:
            # if we are paused, don't schedule next move
            return

        match self.segs[self.idx].type:
            case SegmentType.RAMP:
                # we are ramping, so schedule next increment
                self.next_move = sc.enter(RAMP_INTERVAL_S, MOVE_PRIORITY, self.ramp, (sc, time.monotonic()))
            case SegmentType.HOLD:
                # we are holding
                self.segs[self.idx].entered = time.monotonic()
                self.next_move = sc.enter(self.segs[self.idx].time, MOVE_PRIORITY, self.hold_end, (sc,))
            case SegmentType.END:
                with self.interface.lock:
                    self.interface.set_val(0)

    def ramp(self, sc : sched.scheduler, last : float):
        """
        Increment setpoint towards target based on rate. If target has
        been reached, advance to next segment. Finally, schedule the next change.
        Called at each ramp time step. For internal use.

        Args:
            sc (sched.scheduler): scheduler
            last (float): time of last change
        """
        elapsed = time.monotonic() - last
        val : float
        with self.interface.lock:
            val = self.interface.get_val()
        if (abs(self.segs[self.idx].target - val)
        <= abs(elapsed * self.segs[self.idx].rate)):
            # we are within one step of the target, so just jump to it
            with self.interface.lock:
                self.interface.set_val(self.segs[self.idx].target)
            # go to next segment
            self.idx += 1
        elif self.segs[self.idx].target > val:
            # we are below the target, so increase set point
            with self.interface.lock:
                self.interface.set_val(val + elapsed * self.segs[self.idx].rate)
        elif self.segs[self.idx].target < val:
            # we are above the target, so decrease set point
            with self.interface.lock:
                self.interface.set_val(val - elapsed * self.segs[self.idx].rate)

        self.schedule_next_move(sc) # schedule next change

    def hold_end(self, sc : sched.scheduler):
        """
        Advance to the next segment then schedule the next change.
        Called at the end of a hold. For internal use.

        Args:
            sc (sched.scheduler): scheduler
        """
        # a hold has ended
        self.idx += 1 # go to next segment
        self.schedule_next_move(sc) # schedule next change

    def sample(self, sc : sched.scheduler, target_time : float):
        """
        Take a measurement, process it, then forward it to control thread
        and data queue. Called at regular intervals for sampling.
        For internal use.

        For now, only supports eurotherm.

        Args:
            sc (sched.scheduler): scheduler
            target_time (float): time this sample was scheduled for
        """
        # print('sample!')
        with self.interface.lock:
            raw = self.interface.meas()
        raw.time -= self.start_time

        # send to control to forward to gui
        self.sample_signals.newDataSig.emit(Data(
            time=raw.time,
            segment=self.segs[self.idx],
            segment_index=self.idx,
            set_point=raw.setpoint,
            process_value=raw.process_value,
            paused=self.paused
        ))
        # send to queue for saving
        self.data_queue.put(raw)

        # check event to see if we should continue
        if not self.events.stop.is_set():
            # schedule next sample
            next_time = target_time + self.sample_interval
            sc.enterabs(next_time, SAMPLE_PRIORITY, self.sample, argument=(sc, next_time))