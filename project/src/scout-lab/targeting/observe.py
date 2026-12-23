"""Interface between an offline simulator and a planning algorithm.

All acquisitions are specified in physical RAS millimetres. A Planning module only
receives a copy of a finite stack and its geometry, never a volume or a simulator.
"""
from dataclasses import dataclass
import numpy as np
from geometry import Stack

@dataclass
class Request:
    kind: str
    stack: Stack
    pitch: float
    def __post_init__(self):
        expected={"midline":9,"target":9}
        if self.kind not in expected or self.stack.count!=expected[self.kind] or not (.5<=self.pitch<=2):
            raise ValueError("Outside the localizer budget")
        if self.stack.thickness>2 or np.max(self.stack.fov)>220:
            raise ValueError("Unexpected localizer geometry")
    def export(self):
        return {"kind":self.kind,"pitch_mm":self.pitch,"virtual":self.stack.export(self.pitch)}

@dataclass
class Observation:
    request: Request
    signal: np.ndarray
    def __post_init__(self):
        expected,_=self.request.stack.pixel_grid(self.request.pitch)
        self.signal=np.array(self.signal,dtype=np.float32,copy=True)
        if self.signal.shape!=expected or not np.isfinite(self.signal).all():
            raise ValueError("Invalid follow-up images")
        if np.ptp(self.signal)<1e-4:
            raise ValueError("No contrast in follow-up images")
        self.signal.setflags(write=False)
