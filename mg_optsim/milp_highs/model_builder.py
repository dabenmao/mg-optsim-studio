"""Vectorized sparse LP/MILP builder for SciPy HiGHS (scipy.optimize.milp) / highspy."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Union

import numpy as np
from scipy.sparse import csc_matrix


@dataclass
class VarIndexMap:
    """Column indices for all scalar and vector MILP decision variables."""

    # Sizing scalars
    pv_dc: int
    pv_ac: int
    bess_e: int
    pcs_p: int
    dg_y: np.ndarray            # (G,)
    dg_max_unit: int            # scalar auxiliary for AIDC N+1

    # Time-series vectors (length N_T_agg)
    p_imp: np.ndarray
    p_exp: np.ndarray
    q_imp: np.ndarray
    q_pcs: np.ndarray
    p_pv: np.ndarray
    p_pv_curt: np.ndarray
    p_pv_to_bess: np.ndarray
    p_ch: np.ndarray            # AC-side PCS charging
    p_dis: np.ndarray           # AC-side PCS discharging
    e_soc: np.ndarray           # end-of-step SOC energy (kWh)
    e_block_init: np.ndarray    # (B,) initial SOC energy per block
    p_dg: np.ndarray            # (G, N)
    u_dg: np.ndarray            # (G, N)
    v_start: np.ndarray         # (G, N)
    m_fuel: np.ndarray          # (G, N)
    p_flex: np.ndarray          # (N,)
    p_shed1: np.ndarray         # (N,)
    p_shed2: np.ndarray         # (N,)
    p_shed3: np.ndarray         # (N,)

    # Demand billing variables
    d_peak: np.ndarray          # (12, W)
    d_bill: np.ndarray          # (12,)

    # Direction 2 optional discrete BESS & wind variables
    bess_n_mod: int | None
    wind_n: int
    p_wind: np.ndarray          # (N,)
    p_wind_curt: np.ndarray     # (N,)
    bess_n_mods: np.ndarray | None = None

    # Stage 3 optional Multi-Energy Hub (Thermal/CHP & Hydrogen) variables
    chp_p: int | None = None
    tes_e: int | None = None
    p_chp: np.ndarray | None = None
    q_boiler: np.ndarray | None = None
    q_tes_ch: np.ndarray | None = None
    q_tes_dis: np.ndarray | None = None
    e_tes: np.ndarray | None = None
    e_tes_init: np.ndarray | None = None
    q_heat_dump: np.ndarray | None = None

    elz_p: int | None = None
    h2_tank_cap: int | None = None
    fc_p: int | None = None
    p_elz: np.ndarray | None = None
    p_fc: np.ndarray | None = None
    m_h2_level: np.ndarray | None = None
    m_h2_init: np.ndarray | None = None
    m_h2_sold: np.ndarray | None = None


class SparseLPBuilder:
    """Accumulates variables and sparse linear constraints in COO format for O(nnz) CSC build."""

    def __init__(self) -> None:
        self._n_vars = 0
        self._n_rows = 0
        self._lb: List[np.ndarray] = []
        self._ub: List[np.ndarray] = []
        self._obj: List[np.ndarray] = []
        self._int: List[np.ndarray] = []
        self._var_slices: Dict[str, np.ndarray] = {}

        self._r_idx: List[np.ndarray] = []
        self._c_idx: List[np.ndarray] = []
        self._vals: List[np.ndarray] = []
        self._row_lb: List[np.ndarray] = []
        self._row_ub: List[np.ndarray] = []

    def add_vars(
        self,
        name: str,
        count: int,
        lb: Union[float, np.ndarray] = 0.0,
        ub: Union[float, np.ndarray] = np.inf,
        obj: Union[float, np.ndarray] = 0.0,
        integrality: Union[int, np.ndarray] = 0,
    ) -> np.ndarray:
        if count <= 0:
            arr = np.empty(0, dtype=np.int32)
            self._var_slices[name] = arr
            return arr

        start = self._n_vars
        idx = np.arange(start, start + count, dtype=np.int32)
        self._n_vars += count

        self._lb.append(np.broadcast_to(np.asarray(lb, dtype=np.float64), (count,)).copy())
        self._ub.append(np.broadcast_to(np.asarray(ub, dtype=np.float64), (count,)).copy())
        self._obj.append(np.broadcast_to(np.asarray(obj, dtype=np.float64), (count,)).copy())
        self._int.append(np.broadcast_to(np.asarray(integrality, dtype=np.int32), (count,)).copy())
        self._var_slices[name] = idx
        return idx

    def add_scalar(
        self,
        name: str,
        lb: float = 0.0,
        ub: float = np.inf,
        obj: float = 0.0,
        integrality: int = 0,
    ) -> int:
        return int(self.add_vars(name, 1, lb=lb, ub=ub, obj=obj, integrality=integrality)[0])

    def add_rows(
        self,
        n_new_rows: int,
        rows_local: np.ndarray,
        cols: np.ndarray,
        vals: np.ndarray,
        lb: Union[float, np.ndarray],
        ub: Union[float, np.ndarray],
    ) -> None:
        """Add vectorized block of rows. rows_local is 0..n_new_rows-1."""
        if n_new_rows <= 0:
            return
        base = self._n_rows
        self._n_rows += n_new_rows
        self._r_idx.append(np.asarray(rows_local, dtype=np.int32) + base)
        self._c_idx.append(np.asarray(cols, dtype=np.int32))
        self._vals.append(np.asarray(vals, dtype=np.float64))
        self._row_lb.append(np.broadcast_to(np.asarray(lb, dtype=np.float64), (n_new_rows,)).copy())
        self._row_ub.append(np.broadcast_to(np.asarray(ub, dtype=np.float64), (n_new_rows,)).copy())

    def add_single_row(
        self,
        cols: List[int] | np.ndarray,
        vals: List[float] | np.ndarray,
        lb: float,
        ub: float,
    ) -> None:
        c_arr = np.asarray(cols, dtype=np.int32)
        v_arr = np.asarray(vals, dtype=np.float64)
        r_arr = np.zeros(c_arr.shape[0], dtype=np.int32)
        self.add_rows(1, r_arr, c_arr, v_arr, lb, ub)

    def build(self) -> Dict[str, np.ndarray | csc_matrix]:
        lb = np.concatenate(self._lb) if self._lb else np.empty(0, dtype=np.float64)
        ub = np.concatenate(self._ub) if self._ub else np.empty(0, dtype=np.float64)
        obj = np.concatenate(self._obj) if self._obj else np.empty(0, dtype=np.float64)
        integrality = np.concatenate(self._int) if self._int else np.empty(0, dtype=np.int32)

        if self._n_rows > 0:
            r = np.concatenate(self._r_idx)
            c = np.concatenate(self._c_idx)
            v = np.concatenate(self._vals)
            A = csc_matrix((v, (r, c)), shape=(self._n_rows, self._n_vars))
            row_lb = np.concatenate(self._row_lb)
            row_ub = np.concatenate(self._row_ub)
        else:
            A = csc_matrix((0, self._n_vars), dtype=np.float64)
            row_lb = np.empty(0, dtype=np.float64)
            row_ub = np.empty(0, dtype=np.float64)

        return {
            "c": obj,
            "lb": lb,
            "ub": ub,
            "integrality": integrality,
            "A": A,
            "row_lb": row_lb,
            "row_ub": row_ub,
            "n_vars": self._n_vars,
            "n_rows": self._n_rows,
        }
