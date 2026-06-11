"""Shared constants for the Streamlit analytics layer."""

CACHE_TTL_SECONDS = 3600
GEOJSON_TTL_SECONDS = 86400

OBSIDIAN_COLORWAY = [
    "#66FCF1",
    "#45A29E",
    "#C5A059",
    "#7C4DFF",
    "#FF5252",
    "#00E676",
]

REGION_STATES: dict[str, list[str]] = {
    "North": [
        "Jammu and Kashmir", "Himachal Pradesh", "Punjab", "Uttarakhand",
        "Haryana", "Delhi", "NCT of Delhi", "Rajasthan", "Uttar Pradesh", "Chandigarh",
    ],
    "East": ["Bihar", "Jharkhand", "Odisha", "West Bengal", "Sikkim"],
    "North-East": [
        "Assam", "Arunachal Pradesh", "Manipur", "Meghalaya",
        "Mizoram", "Nagaland", "Tripura",
    ],
    "West": ["Maharashtra", "Gujarat", "Goa", "Madhya Pradesh", "Chhattisgarh"],
    "South": [
        "Karnataka", "Kerala", "Tamil Nadu", "Andhra Pradesh", "Telangana",
        "Puducherry", "Lakshadweep", "Andaman and Nicobar Islands",
    ],
}

EXAMPLE_AI_QUESTIONS = [
    "What are the top 5 emerging topics this week?",
    "Which categories had the highest growth yesterday?",
    "Show top publishers by article count in the last 30 days",
    "Which states have the most negative sentiment articles?",
    "List trending topics with growth rate above 50%",
]
