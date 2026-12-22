"""Shared constants for the seeded rule library.

Confidence:
  VERIFIED    the value was read on a government page (state agency, statute or code) or in a state's own rate file on VERIFIED_ON
  SECONDARY   taken from professional publications or the Streamlined Governing Board; confirm before relying on it
  UNVERIFIED  no usable source found; the value is a placeholder an administrator must complete
"""
from datetime import date

VERIFIED_ON = date(2026, 12, 22)
V, S, U = "VERIFIED", "SECONDARY", "UNVERIFIED"
BASELINE = date(2023, 1, 1)  # start of the supported look-back for rules with no known earlier change

STATES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California", "CO": "Colorado",
    "CT": "Connecticut", "DE": "Delaware", "DC": "District of Columbia", "FL": "Florida", "GA": "Georgia",
    "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "IA": "Iowa", "KS": "Kansas",
    "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts",
    "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi", "MO": "Missouri", "MT": "Montana",
    "NE": "Nebraska", "NV": "Nevada", "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico",
    "NY": "New York", "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma",
    "OR": "Oregon", "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota",
    "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont", "VA": "Virginia", "WA": "Washington",
    "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming",
}
NO_TAX = {"DE", "MT", "NH", "OR"}

STI = ("Sales Tax Institute, Economic Nexus State by State Chart (as of 8/1/2026)",
       "https://salestaxinstitute.com/resources/economic-nexus-state-guide")
SST = ("Streamlined Sales Tax Governing Board, Remote Seller State Guidance",
       "https://www.streamlinedsalestax.org/for-businesses/remote-seller-faqs/remote-seller-state-guidance")
