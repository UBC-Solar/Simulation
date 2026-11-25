import numpy as np
from numpy.typing import NDArray
from physics.environment.gis import GIS


class LapGIS(GIS):
    """
    The track as a single lap, with no copies of it stacked end to end. Build it with `LapGIS.from_gis(gis)`.

    Per-stretch arrays have one entry per track point. Entry i is the stretch from point i-1 to point i,
    and entry 0 runs from the last point back to the start line. That covers `path_distances` (m) and
    `path_gradients` from `GIS`, and `headings` (degrees) added here.
    """

    def __init__(self, route_data, origin_coord, current_coord=None):
        super().__init__(route_data, origin_coord, current_coord)

        if len(self.path) != self.num_unique_coords:
            raise ValueError("LapGIS holds one lap, but this route has copies of the lap stacked end to end. "
                             "Build it with LapGIS.from_gis(gis), which keeps only the first lap.")

        repeated = np.flatnonzero(self.path_distances <= 0)
        if len(repeated):
            i = int(repeated[0])
            raise ValueError(f"Track points {(i - 1) % len(self.path)} and {i} are at the same spot, so the stretch "
                             f"between them has zero length (lap timing divides by it, and its slope would be NaN). "
                             f"Remove the repeated point from the route.")

        self.headings = self._arriving_headings(self.path)

    @classmethod
    def from_gis(cls, gis: GIS) -> "LapGIS":
        """The first lap of `gis`, as a `LapGIS`. Copies the data, so the two never share arrays."""
        n = gis.num_unique_coords
        route_data = {
            "path": gis.path[:n].copy(),
            "elevations": gis.path_elevations[:n].copy(),
            "time_zones": gis.path_time_zones[:n].copy(),
            "num_unique_coords": n,
        }
        return cls(route_data, gis.launch_point)

    def calculate_current_heading_array(self):
        """Not available on one lap. Use `headings`."""
        raise NotImplementedError("GIS's version gives each point the heading of the stretch leaving it, and gets "
                                  "the last stretch wrong on one lap. Use LapGIS.headings instead.")

    @staticmethod
    def _arriving_headings(coords: NDArray[np.float64]) -> NDArray[np.float64]:
        """Compass heading (degrees) of each stretch, point i-1 to point i. Same formula as `GIS`."""
        lat, lon = np.radians(coords[:, 0]), np.radians(coords[:, 1])
        prev_lat, prev_lon = np.roll(lat, 1), np.roll(lon, 1)
        y = np.sin(lon - prev_lon) * np.cos(lat)
        x = np.cos(prev_lat) * np.sin(lat) - np.sin(prev_lat) * np.cos(lat) * np.cos(lon - prev_lon)
        return (np.degrees(np.arctan2(y, x)) + 360) % 360
