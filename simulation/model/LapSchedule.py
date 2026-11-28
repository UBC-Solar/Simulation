from dataclasses import dataclass
from typing import Optional

import numpy as np
from numpy.typing import NDArray

from simulation.model.LapGIS import LapGIS
from simulation.race import IDLE_TIME, Race


@dataclass
class _Lap:
    """One scheduled lap or wait, while `LapSchedule` builds its arrays. Times in seconds since midnight on day 0."""
    day: int
    start: float
    duration: float
    speed_kmh: float
    segment_speeds: NDArray[np.float64]  # m/s per stretch
    segment_times: NDArray[np.float64]  # seconds per stretch


class LapSchedule:
    """
    When every lap of the race happens (timing only), from the one-lap track, the race's driving
    hours and one speed per lap. Lap mode's version of tick mode's `reshape_speed_array`.

    Rules: speeds are used in order, one per lap; 0 means wait `IDLE_TIME`; a lap that won't finish
    before driving stops for the day is tried again the next day; speeds left over when the race
    ends are ignored. Results are arrays, one entry per lap (waits included).
    """

    def __init__(self, gis: LapGIS, race: Race, speeds_kmh: NDArray[np.float64], start_time: float = 0.0,
                 micro_strategy_kmh: Optional[NDArray[np.float64]] = None):
        """
        :param gis: one-lap track, `LapGIS.from_gis(model.gis)`.
        :param race: `model.race`, for its driving hours.
        :param start_time: seconds since midnight on day 0 (`model.start_time`).
        :param micro_strategy_kmh: optional km/h added to each stretch (the micro-strategy, from `micro_strategy/optimization_results/`).
        """
        num_points = len(gis.path_distances)
        if micro_strategy_kmh is None:
            micro_strategy_kmh = np.zeros(num_points)
        elif len(micro_strategy_kmh) != num_points:
            raise ValueError("micro_strategy_kmh needs one value per track point.")

        laps: list[_Lap] = []
        plan_index = 0  # next entry of speeds_kmh to drive
        for day, window_start, window_end in race.driving_windows(start_time):
            clock = window_start
            while plan_index < len(speeds_kmh):
                speed_kmh = float(speeds_kmh[plan_index])
                segment_speeds, segment_times, duration = self._lap_timing(gis, speed_kmh, micro_strategy_kmh)

                if clock + duration > window_end:
                    break  # doesn't fit today: same plan entry, next day

                laps.append(_Lap(day, clock, duration, speed_kmh, segment_speeds, segment_times))
                clock += duration
                plan_index += 1

        if not laps:
            raise ValueError("No lap fits in the race's driving hours. Check that speeds_kmh isn't empty, that "
                             "start_time is before the last day's driving ends, and that the speeds are fast "
                             "enough for a lap to finish within one day's driving window.")

        self.lap_length_m = gis.path_length
        self.day = np.array([lap.day for lap in laps], dtype=int)  # race day (starting from 0)
        self.start = np.array([lap.start for lap in laps], dtype=float)  # start time in seconds since midnight day 0
        self.duration = np.array([lap.duration for lap in laps], dtype=float)  # seconds
        self.end = self.start + self.duration  # end time in seconds since midnight day 0
        self.speed_kmh = np.array([lap.speed_kmh for lap in laps], dtype=float)  # the plan's speed; 0 or less is a wait
        self.is_wait = self.speed_kmh <= 0
        # N x M matrices: N = number of laps, M = number of track points (stretches, numbered as in LapGIS). Zeros for a wait.
        self.segment_speeds = np.array([lap.segment_speeds for lap in laps], dtype=float)  # m/s per stretch
        self.segment_times = np.array([lap.segment_times for lap in laps], dtype=float)  # seconds per stretch

    @staticmethod
    def _lap_timing(gis: LapGIS, speed_kmh: float,
                    micro_strategy_kmh: NDArray[np.float64]) -> tuple[NDArray[np.float64], NDArray[np.float64], float]:
        """
        How long one lap takes at `speed_kmh`, worked out stretch by stretch.

        :returns: `(segment_speeds, segment_times, duration)`: speed on each stretch (m/s), time on each
            stretch (s), both one entry per track point, and the lap's total time (s). A speed of 0 or less
            is a wait instead: zeros, zeros and `IDLE_TIME`.
        """
        if speed_kmh <= 0:
            zeros = np.zeros(len(gis.path_distances))
            return zeros, zeros, float(IDLE_TIME)
        segment_speeds_kmh = speed_kmh + micro_strategy_kmh
        if (segment_speeds_kmh <= 0).any():
            raise ValueError(
                f"Lap speed {speed_kmh} km/h plus the micro-strategy gives {segment_speeds_kmh.min():.2f} km/h on "
                f"stretch {int(segment_speeds_kmh.argmin())}. Every stretch must be faster than 0 km/h: raise the "
                f"lap speed or use a gentler micro-strategy.")
        segment_speeds = segment_speeds_kmh / 3.6
        segment_times = gis.path_distances / segment_speeds
        return segment_speeds, segment_times, float(segment_times.sum())

    def position_at(self, times) -> NDArray[np.float64]:
        """
        Metres driven by each of `times` (seconds since midnight on day 0): steady within a lap, still between laps.

        Assumes steady speed within a lap (straight line from lap start to lap end), so with the micro-strategy
        on it's only exact at lap ends; mid-lap it can be off by about 100 m.
        """
        times = np.asarray(times, dtype=float)
        driving = ~self.is_wait
        if not driving.any():
            return np.zeros_like(times)
        starts, ends = self.start[driving], self.end[driving]
        laps_done = np.arange(len(starts))
        knot_times = np.column_stack([starts, ends]).ravel()
        knot_laps = np.column_stack([laps_done, laps_done + 1]).ravel()
        return np.interp(times, knot_times, knot_laps * self.lap_length_m, left=0.0)
