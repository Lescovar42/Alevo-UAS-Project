"""Immutable configuration dataclasses and engineering constants for bridge_evo."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

import numpy as np
import pandas as pd


CONSTRAINT_NAMES: tuple[str, ...] = (
    "Stress",
    "Euler",
    "Displacement",
    "Ship clearance",
    "Height envelope",
    "Road grade",
    "Grade change",
    "Deck elevation",
    "Min upper depth",
    "Min lower depth",
    "Water freeboard",
    "Road crown",
)

CASE_NAMES: tuple[str, ...] = (
    "Full deck",
    "Left half",
    "Right half",
    "Central patch",
)

MEMBER_KEYS: tuple[str, ...] = (
    "chords",
    "verticals",
    "local_braces",
    "long_braces",
)

SHAPE_KEYS: tuple[str, ...] = (
    "upper_heights",
    "lower_depths",
    "upper_shift",
    "lower_shift",
    "deck_warp",
)


@dataclass(frozen=True)
class BridgeSpec:
    """Structural, geometric, material, and catalog specification for the 2D truss bridge."""

    span: float = 320.0
    panels: int = 32
    E: float = 200e9
    rho: float = 7850.0
    fy: float = 355e6
    gravity: float = 9.81
    safety: float = 1.5
    ke: float = 1.0
    upper_bounds: tuple[float, float] = (14.0, 58.0)
    lower_bounds: tuple[float, float] = (6.0, 32.0)
    end_upper: float = 18.0
    end_lower: float = 10.0
    shift_fraction: float = 0.18
    dead_line_load: float = 8e3
    live_joint_load: float = 140e3
    case_names: tuple[str, ...] = CASE_NAMES
    road_modes: int = 5
    road_coeff_low: tuple[float, ...] = (0.0, -0.45, -0.30, -0.20, -0.12)
    road_coeff_high: tuple[float, ...] = (6.4, 0.45, 0.30, 0.20, 0.12)
    road_max_grade: float = 0.065
    road_max_grade_change: float = 0.010
    deck_thickness: float = 1.2
    deck_height_cap: float = 68.0
    min_freeboard: float = 2.0
    height_x: tuple[float, ...] = (0.0, 60.0, 120.0, 180.0, 240.0, 280.0, 320.0)
    # Extend the original +96 m limit at midspan across the bridge.
    base_height_cap: tuple[float, ...] = (96.0,) * 7
    outer_diameters: tuple[float, ...] = (
        0.324, 0.406, 0.508, 0.610, 0.762,
        0.914, 1.016, 1.219, 1.524, 1.830,
    )
    wall_thicknesses: tuple[float, ...] = (
        0.0125, 0.016, 0.018, 0.020, 0.025,
        0.028, 0.032, 0.036, 0.045, 0.055,
    )

    @property
    def n_deck(self) -> int:
        return self.panels + 1

    @property
    def panel_length(self) -> float:
        return self.span / self.panels

    @property
    def disp_limit(self) -> float:
        return self.span / 800.0

    @property
    def shift_limit(self) -> float:
        return self.shift_fraction * self.panel_length

    @property
    def nsec(self) -> int:
        return len(self.outer_diameters)

    @property
    def outer(self) -> np.ndarray:
        return np.asarray(self.outer_diameters, dtype=np.float64)

    @property
    def wall(self) -> np.ndarray:
        return np.asarray(self.wall_thicknesses, dtype=np.float64)

    @property
    def inner(self) -> np.ndarray:
        return self.outer - 2.0 * self.wall

    @property
    def areas(self) -> np.ndarray:
        return (np.pi / 4.0) * (self.outer**2 - self.inner**2)

    @property
    def inertias(self) -> np.ndarray:
        return (np.pi / 64.0) * (self.outer**4 - self.inner**4)

    @property
    def height_x_arr(self) -> np.ndarray:
        return np.asarray(self.height_x, dtype=np.float64)

    @property
    def base_height_cap_arr(self) -> np.ndarray:
        return np.asarray(self.base_height_cap, dtype=np.float64)

    @property
    def road_coeff_low_arr(self) -> np.ndarray:
        return np.asarray(self.road_coeff_low, dtype=np.float64)

    @property
    def road_coeff_high_arr(self) -> np.ndarray:
        return np.asarray(self.road_coeff_high, dtype=np.float64)

    def catalog_dataframe(self) -> pd.DataFrame:
        """Return the 10-section tubular steel catalog as a DataFrame."""
        return pd.DataFrame({
            "state": np.arange(1, self.nsec + 1),
            "D (mm)": self.outer * 1000.0,
            "t (mm)": self.wall * 1000.0,
            "A (mm²)": self.areas * 1e6,
            "I (m⁴)": self.inertias,
            "kg/m": self.rho * self.areas,
        })

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "BridgeSpec":
        tuple_fields = {
            "upper_bounds",
            "lower_bounds",
            "case_names",
            "road_coeff_low",
            "road_coeff_high",
            "height_x",
            "base_height_cap",
            "outer_diameters",
            "wall_thicknesses",
        }
        data = {}
        for k, v in payload.items():
            data[k] = tuple(v) if k in tuple_fields else v
        return cls(**data)


@dataclass(frozen=True)
class SiteScenario:
    """Immutable site geometry, navigational clearance, and executive narrative."""

    key: str
    title: str
    subtitle: str
    location_tag: str
    is_flagship: bool
    entry: float
    exit: float
    high_water: float
    ship_height: float
    ship_margin: float
    channel: tuple[float, float]
    ceiling_offset: float
    road_crown_min: float
    narrative_en: str
    narrative_id: str
    disclaimer_en: str
    disclaimer_id: str

    @property
    def required_clearance(self) -> float:
        return float(self.ship_height + self.ship_margin)

    @property
    def channel_roof(self) -> float:
        return float(self.high_water + self.ship_height + self.ship_margin)

    def height_cap(self, spec: BridgeSpec) -> np.ndarray:
        return spec.base_height_cap_arr + self.ceiling_offset

    def roof_slope(self, spec: BridgeSpec) -> float:
        cap = self.height_cap(spec)
        return float(np.max(np.abs(np.diff(cap) / np.diff(spec.height_x_arr))))

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "SiteScenario":
        data = dict(payload)
        if "channel" in data:
            data["channel"] = (float(data["channel"][0]), float(data["channel"][1]))
        return cls(**data)


@dataclass(frozen=True)
class GARunConfig:
    """Hyperparameters for a single Genetic Algorithm run."""

    seed: int = 2027
    population: int = 64
    generations: int = 250
    crossover_rate: float = 0.65
    tournament_k: int = 3

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "GARunConfig":
        return cls(**payload)


@dataclass(frozen=True)
class SustainabilityModel:
    """Illustrative fabrication cost and embodied carbon unit factors."""

    steel_usd_per_tonne: float = 3500.0
    idr_per_usd: float = 16000.0
    co2_tonnes_per_steel_tonne: float = 1.85
    car_co2_tonnes_per_year: float = 4.6

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "SustainabilityModel":
        return cls(**payload)
