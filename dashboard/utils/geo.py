"""India GeoJSON loader and state name normalisation."""

from __future__ import annotations

import json
import urllib.request

import pandas as pd
import streamlit as st

from dashboard.utils.constants import GEOJSON_TTL_SECONDS

# Warehouse names → GeoJSON feature property values (NAME_1 or ST_NM)
STATE_NAME_MAP: dict[str, str] = {
    "Delhi": "NCT of Delhi",
    "NCT of Delhi": "NCT of Delhi",
    "Jammu & Kashmir": "Jammu & Kashmir",
    "Jammu and Kashmir": "Jammu & Kashmir",
    "Andaman and Nicobar": "Andaman & Nicobar Islands",
    "Andaman and Nicobar Islands": "Andaman & Nicobar Islands",
    "Pondicherry": "Puducherry",
    "Orissa": "Odisha",
    "Uttaranchal": "Uttarakhand",
}

GEOJSON_URLS = [
    "https://raw.githubusercontent.com/abhijithganesh/Indian-States-GeoJSON/master/indian_states.geojson",
    "https://raw.githubusercontent.com/datasets/geo-boundaries-india/master/data/india-states.geojson",
]


@st.cache_data(ttl=GEOJSON_TTL_SECONDS)
def load_india_geojson() -> dict:
    last_error: Exception | None = None
    for url in GEOJSON_URLS:
        try:
            with urllib.request.urlopen(url, timeout=15) as resp:
                return json.loads(resp.read().decode())
        except Exception as exc:
            last_error = exc
    raise RuntimeError(f"Failed to load India GeoJSON: {last_error}")


def get_geo_feature_key(geojson: dict) -> str:
    """Detect which property key holds state names in the GeoJSON."""
    try:
        props = geojson["features"][0]["properties"]
        for key in ("NAME_1", "ST_NM", "name", "state"):
            if key in props:
                return f"properties.{key}"
    except (KeyError, IndexError):
        pass
    return "properties.NAME_1"


def normalise_state_names(df: pd.DataFrame, col: str = "state_name") -> pd.DataFrame:
    out = df.copy()
    out[col] = out[col].replace(STATE_NAME_MAP)
    return out
