"""Survey-estimated soil metrics from SSURGO horizon rows.

All functions here are pure and unit-testable. The canonical carbon stock is a
horizon-level sum, not an average-of-averages:

    thickness_h = max(0, min(hzdepb_r, 30) - hzdept_r)
    SOC%_h      = om_r / 1.724
    SOC_h       = SOC%_h * dbthirdbar_r * thickness_h        # t C/ha

Components are weighted by ``comppct_r`` within a map unit, and map units by
clipped polygon area share. Missing horizon values are excluded and their
coverage measured; nothing is imputed or extrapolated.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

MAX_DEPTH_CM = 30.0
OM_TO_SOC = 1.724
OM_TO_SOC_SENSITIVITY = 2.0
BD_MIN_G_CM3 = 0.2
BD_MAX_G_CM3 = 2.0
BD_KG_M3_THRESHOLD = 10.0


def clip_thickness(hzdept: float, hzdepb: float, max_depth_cm: float = MAX_DEPTH_CM) -> float:
    """Thickness of a horizon inside the 0..max_depth interval, in cm."""
    top = max(0.0, float(hzdept))
    bottom = min(float(hzdepb), float(max_depth_cm))
    return max(0.0, bottom - top)


def soc_percent(om_pct: float, om_to_soc: float = OM_TO_SOC) -> float:
    """Organic carbon percent from organic matter percent."""
    if om_to_soc <= 0:
        raise ValueError("om_to_soc must be positive")
    return float(om_pct) / float(om_to_soc)


def soc_stock_t_ha(om_pct: float, bulk_density_g_cm3: float, thickness_cm: float,
                   om_to_soc: float = OM_TO_SOC) -> float:
    """Carbon stock in t C/ha for one horizon.

    Unit check: 1 ha x 1 cm of soil at 1.5 g/cm3 weighs 150 t; 2 % OM is
    1.16 % SOC, so the horizon holds 1.74 t C/ha.
    """
    return soc_percent(om_pct, om_to_soc) * float(bulk_density_g_cm3) * float(thickness_cm)


def awc_inches(awc_fraction: float, thickness_cm: float) -> float:
    """Available water in inches for a horizon (SSURGO awc_r is in/in)."""
    return float(awc_fraction) * float(thickness_cm) / 2.54


def normalize_bulk_density(value: float) -> tuple[float | None, bool]:
    """Return (g/cm3, converted_from_kg_m3).

    SSURGO ``dbthirdbar_r`` is g/cm3. A value above 10 is treated as kg/m3 and
    converted, with the conversion counted so the audit can show it.
    """
    if value is None:
        return None, False
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None, False
    if value != value:  # NaN
        return None, False
    if value > BD_KG_M3_THRESHOLD:
        return value / 1000.0, True
    return value, False


def component_metrics(rows: Iterable[Mapping[str, Any]],
                      max_depth_cm: float = MAX_DEPTH_CM) -> dict[str, Any]:
    """Compute 0..max_depth metrics for one soil component.

    ``rows`` are horizon mappings with ``hzdept_r``, ``hzdepb_r``, ``om_r``,
    ``awc_r`` and ``dbthirdbar_r``. Returns None-valued metrics when no usable
    horizon exists and reports thickness coverage explicitly.
    """
    horizons: list[dict[str, Any]] = []
    for row in rows:
        try:
            top = float(row["hzdept_r"])
            bottom = float(row["hzdepb_r"])
        except (KeyError, TypeError, ValueError):
            continue
        thickness = clip_thickness(top, bottom, max_depth_cm)
        if thickness <= 0:
            continue
        horizons.append(
            {
                "top": top,
                "bottom": bottom,
                "thickness": thickness,
                "om": _as_float(row.get("om_r")),
                "awc": _as_float(row.get("awc_r")),
                "bd_raw": _as_float(row.get("dbthirdbar_r")),
            }
        )

    horizons.sort(key=lambda item: (item["top"], item["bottom"]))
    total_thickness = sum(item["thickness"] for item in horizons)

    soc = 0.0
    soc_low = 0.0
    soc_thickness = 0.0
    om_weighted = 0.0
    om_thickness = 0.0
    awc_water = 0.0
    awc_thickness = 0.0
    bd_values: list[float] = []
    bd_converted = 0
    bd_organic = 0
    missing = {"om_r": 0, "dbthirdbar_r": 0, "awc_r": 0}

    for item in horizons:
        om = item["om"]
        bd, converted = normalize_bulk_density(item["bd_raw"])
        if item["bd_raw"] is None or (item["bd_raw"] != item["bd_raw"]):
            missing["dbthirdbar_r"] += 1
        if om is None:
            missing["om_r"] += 1
        if item["awc"] is None:
            missing["awc_r"] += 1
        if converted:
            bd_converted += 1

        if om is not None:
            om_weighted += om * item["thickness"]
            om_thickness += item["thickness"]

        if om is not None and bd is not None:
            soc += soc_stock_t_ha(om, bd, item["thickness"], OM_TO_SOC)
            soc_low += soc_stock_t_ha(om, bd, item["thickness"], OM_TO_SOC_SENSITIVITY)
            soc_thickness += item["thickness"]
            bd_values.append(bd)
            if bd < 0.8:
                bd_organic += 1

        if item["awc"] is not None:
            awc_water += awc_inches(item["awc"], item["thickness"])
            awc_thickness += item["thickness"]

    return {
        "thickness_total_cm": round(total_thickness, 6),
        "thin_profile": total_thickness < max_depth_cm - 0.1,
        "soc_stock_t_ha": soc if soc_thickness > 0 else None,
        "soc_stock_t_ha_sensitivity": soc_low if soc_thickness > 0 else None,
        "om_pct": (om_weighted / om_thickness) if om_thickness > 0 else None,
        "awc_in": awc_water if awc_thickness > 0 else None,
        "soc_coverage": (soc_thickness / total_thickness) if total_thickness > 0 else 0.0,
        "awc_coverage": (awc_thickness / total_thickness) if total_thickness > 0 else 0.0,
        "om_coverage": (om_thickness / total_thickness) if total_thickness > 0 else 0.0,
        "bulk_density_min": min(bd_values) if bd_values else None,
        "bulk_density_max": max(bd_values) if bd_values else None,
        "bulk_density_organic_horizons": bd_organic,
        "bulk_density_converted": bd_converted,
        "missing_horizon_values": missing,
        "horizon_count": len(horizons),
    }


def field_metrics(components: list[dict[str, Any]],
                  area_shares: Mapping[str, float],
                  max_depth_cm: float = MAX_DEPTH_CM) -> dict[str, Any]:
    """Aggregate component metrics to one field.

    Each component needs ``mukey``, ``comppct_r`` and the keys returned by
    :func:`component_metrics`. Weights are ``comppct_r`` normalized within a
    map unit times map-unit area share.
    """
    weights: dict[str, float] = {}
    for mukey, share in area_shares.items():
        weights[str(mukey)] = float(share)

    total_comppct: dict[str, float] = {}
    for comp in components:
        mukey = str(comp["mukey"])
        pct = _as_float(comp.get("comppct_r"))
        if pct is None or pct <= 0:
            continue
        total_comppct[mukey] = total_comppct.get(mukey, 0.0) + pct

    enriched: list[dict[str, Any]] = []
    for comp in components:
        mukey = str(comp["mukey"])
        pct = _as_float(comp.get("comppct_r"))
        if pct is None or pct <= 0 or total_comppct.get(mukey, 0.0) <= 0:
            continue
        weight = weights.get(mukey, 0.0) * pct / total_comppct[mukey]
        if weight <= 0:
            continue
        item = dict(comp)
        item["w"] = weight
        enriched.append(item)

    weight_sum = sum(item["w"] for item in enriched)

    def weighted(metric: str, coverage_key: str | None = None) -> tuple[float | None, float, float]:
        usable = [item for item in enriched
                  if item.get(metric) is not None and item["w"] > 0]
        if not usable:
            return None, 0.0, 0.0
        denominator = sum(item["w"] for item in usable)
        value = sum(item["w"] * float(item[metric]) for item in usable) / denominator
        component_coverage = denominator / weight_sum if weight_sum else 0.0
        if coverage_key:
            coverage = sum(item["w"] * float(item.get(coverage_key) or 0.0)
                           for item in usable) / denominator
        else:
            coverage = component_coverage
        return value, coverage, component_coverage

    soc, soc_coverage, soc_component_coverage = weighted("soc_stock_t_ha", "soc_coverage")
    soc_low, _, _ = weighted("soc_stock_t_ha_sensitivity")
    om, _, om_component_coverage = weighted("om_pct")
    awc, awc_coverage, awc_component_coverage = weighted("awc_in", "awc_coverage")

    dominant_soc = _dominant_metric(enriched, area_shares, "soc_stock_t_ha")
    delta_pct = None
    if soc not in (None, 0) and dominant_soc is not None:
        delta_pct = abs(dominant_soc - soc) / soc * 100.0

    return {
        "soc_stock_t_ha": soc,
        "soc_stock_t_ha_sensitivity": soc_low,
        "om_pct": om,
        "awc_in": awc,
        "soc_measurement_coverage_pct": soc_coverage * 100.0,
        "awc_measurement_coverage_pct": awc_coverage * 100.0,
        "soc_component_coverage_pct": soc_component_coverage * 100.0,
        "om_component_coverage_pct": om_component_coverage * 100.0,
        "awc_component_coverage_pct": awc_component_coverage * 100.0,
        "dominant_component_soc_t_ha": dominant_soc,
        "dominant_vs_component_delta_pct": delta_pct,
        "component_weight_sum": weight_sum,
        "components_with_data": len(enriched),
        "thin_profiles": sum(1 for item in enriched if item.get("thin_profile")),
        "bulk_density_min": _min_or_none(item.get("bulk_density_min") for item in enriched),
        "bulk_density_max": _max_or_none(item.get("bulk_density_max") for item in enriched),
        "bulk_density_organic_horizons": sum(
            int(item.get("bulk_density_organic_horizons") or 0) for item in enriched),
        "bulk_density_converted": sum(
            int(item.get("bulk_density_converted") or 0) for item in enriched),
    }


def _dominant_metric(components: list[dict[str, Any]], area_shares: Mapping[str, float],
                     metric: str) -> float | None:
    """Area-weighted metric using only each map unit's largest component."""
    best: dict[str, dict[str, Any]] = {}
    for item in components:
        mukey = str(item["mukey"])
        current = best.get(mukey)
        if current is None or float(item["comppct_r"]) > float(current["comppct_r"]):
            best[mukey] = item
    numerator = 0.0
    denominator = 0.0
    for mukey, item in best.items():
        value = item.get(metric)
        if value is None:
            continue
        share = float(area_shares.get(mukey, 0.0))
        numerator += share * float(value)
        denominator += share
    return numerator / denominator if denominator else None


def _as_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return None if number != number else number


def _min_or_none(values: Iterable[Any]) -> float | None:
    numbers = [float(v) for v in values if v is not None]
    return min(numbers) if numbers else None


def _max_or_none(values: Iterable[Any]) -> float | None:
    numbers = [float(v) for v in values if v is not None]
    return max(numbers) if numbers else None
