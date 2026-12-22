"""Product and service taxability by state. treatment: YES, NO or CONDITIONAL."""
from datetime import date as d

from .common import BASELINE, NO_TAX, S, STATES, U, V

CATEGORIES = {
    "physical": "Physical products", "clothing": "Clothing", "food": "Food and beverages (groceries)", "software": "Software (prewritten)",
    "saas": "SaaS", "digital": "Digital products", "downloaded_software": "Downloadable software", "consulting": "Consulting services",
    "professional": "Professional services", "accounting": "Accounting services", "marketing": "Marketing services",
    "advertising": "Advertising services", "installation": "Installation services", "repair": "Repair services",
    "construction": "Construction services", "shipping": "Shipping and handling", "subscription": "Subscription services",
}
NON_GOODS = {"saas", "digital", "consulting", "professional", "accounting", "marketing", "advertising", "installation", "repair", "construction", "subscription"}

DIG = ("Galvix, SaaS and software taxability by product and state (2026)", "https://www.galvix.com/saas-sales-tax/by-product/")
SHIP = ("Kintsugi, Sales Tax on Shipping by State (2026)", "https://trykintsugi.com/blog/shipping-taxability-by-state")
SVC = ("TaxHero, Sales tax on services by state", "https://taxhero.net/blog/sales-tax-on-services/")
GRO = ("Zamp, Sales tax on groceries by state", "https://zamp.com/blog/sales-tax-on-groceries")
CLO = ("TaxesLedger, Grocery and clothing sales tax by state (2026)", "https://taxesledger.com/guides/grocery-and-clothing-sales-tax-by-state")
CDTFA = ("CDTFA, Notice L-1049", "https://cdtfa.ca.gov/formspubs/L1049.pdf")
COLO = ("Sales Tax Institute, Colorado HB 26-1223", "https://www.salestaxinstitute.com/resources/colorado-sales-tax-downloaded-software-saas")

NO_TAX_SRC = ("Tax Foundation, Midyear 2026 rates", "https://taxfoundation.org/data/all/state/2026-sales-tax-rates-midyear/")
TAXED = [s for s in STATES if s not in NO_TAX]


def expand(spec: str) -> dict[str, str]:
    """'YES: AZ TX | NO: AL' -> {'AZ': 'YES', ...}"""
    out = {}
    for part in spec.split("|"):
        treatment, states = part.split(":")
        out |= {s: treatment.strip() for s in states.split()}
    return out


SAAS = expand("YES: AZ CT DC HI KY LA MD MA NM NY PA RI SC SD TN TX UT VT WA WV | CONDITIONAL: AK IA IL OH MS"
              "| NO: AL AR CA CO FL GA ID IN KS ME MI MN MO NE NV NJ NC ND OK VA WI WY")
DOWNLOADED = expand("YES: AL AK AZ CT DC HI IN KS KY LA ME MD MA MI MN MS NE NM NY NC ND OH PA RI SD TN TX UT VT WA WV WI WY"
                    "| CONDITIONAL: IL IA NJ | NO: AR CA CO FL GA ID MO NV OK SC VA")
DIGITAL = expand("YES: AK AR CT DC HI IA KY LA ME MD MN MS NE NJ NM NC OH PA RI SD TN TX UT VT WA WI"
                 "| CONDITIONAL: AL AZ GA ID IN SC WV WY | NO: CA CO FL IL KS MA MI MO NV NY ND OK VA")
DIGITAL_NOTES = {
    ("saas", "TX"): "Taxed as data processing on 80% of the charge.", ("saas", "MD"): "3% for business use, 6% for personal use.",
    ("saas", "CT"): "1% for business use, 6.35% for personal use.", ("saas", "IA"): "Exempt when bought for business use.",
    ("saas", "OH"): "Taxable for business use only.", ("saas", "IL"): "Not taxed by the state. Chicago taxes it at 15%.",
    ("saas", "MS"): "Sources differ. Hosted inside Mississippi may be taxable.", ("saas", "AK"): "Local tax only, in some areas.",
    ("downloaded_software", "IL"): "Taxable unless a five-part licence test is met.", ("downloaded_software", "IA"): "Exempt when used only for business.",
    ("downloaded_software", "NJ"): "Exempt when used only in the buyer's business.", ("downloaded_software", "CT"): "1% for business use.",
    ("digital", "GA"): "Taxable with permanent use, not by subscription.", ("digital", "ID"): "Taxable with permanent use only.",
    ("digital", "IN"): "Taxable with permanent use only.", ("digital", "WY"): "Taxable with permanent use only.",
    ("digital", "SC"): "Taxable when streamed.",
}
SHIPPING = expand("YES: AR CT GA IN KY LA MN MS NE NJ NM NY NC ND OH PA RI SD TN TX VT WA WV WI"
                  "| CONDITIONAL: AL AK AZ CA CO DC FL HI ID IL IA KS ME MD MA MI MO NV OK SC UT VA WY")
SHIPPING_NOTES = {
    "AL": "Exempt by common carrier or USPS when billed separately.", "AZ": "Exempt when separately stated and equal to actual cost.",
    "CA": "Exempt when shipped by carrier, separately stated and not above actual cost. Handling is taxable.", "CO": "State exempt when separable and separately stated.",
    "FL": "Exempt only when separately stated and avoidable by the buyer.", "ID": "Exempt when separately stated.", "IL": "Depends on whether the buyer could avoid the charge.",
    "IA": "Exempt when separately stated.", "KS": "Exempt since July 1, 2023 when separately stated.", "ME": "Exempt when separately stated and shipped by carrier to the buyer.",
    "MD": "Exempt when separately stated. Combined shipping and handling is taxable.", "MA": "Exempt when separately stated and reasonable.",
    "MI": "Exempt since April 26, 2023 when separately stated.", "MO": "Exempt when usual, customary and separately stated.", "NV": "Transportation exempt when separately stated. Handling is taxable.",
    "OK": "Exempt when separately stated.", "SC": "Depends on delivery terms.", "UT": "Exempt when separately stated.", "VA": "Exempt when separately stated.", "WY": "Transportation is not taxable.",
    "AK": "Local rules apply.", "DC": "No clear guidance found.", "HI": "No exclusion found.",
}
GROCERY_RATE = {"AL": 2, "MS": 5, "MO": 1.225, "TN": 4, "UT": 1.75, "HI": 4, "ID": 6, "SD": 4.2}
CLOTHING = {
    "MN": ("NO", "Generally exempt."), "NJ": ("NO", "Generally exempt."), "VT": ("NO", "Generally exempt."),
    "PA": ("CONDITIONAL", "Everyday clothing is exempt. Formal wear, sportswear and accessories are commonly taxable."),
    "NY": ("CONDITIONAL", "Items under $110 are exempt from state tax. At $110 or more the full price is taxable. Local treatment varies."),
    "MA": ("CONDITIONAL", "Exempt up to $175 an item; tax applies to the excess."), "RI": ("CONDITIONAL", "Exempt up to $250 an item; tax applies to the excess."),
    "CT": ("CONDITIONAL", "Sources disagree on the exemption. Confirm with DRS."),
}
BROAD = {"HI", "NM"}  # tax reaches services by default
SERVICE_NO = {"AZ", "KS", "MD", "NJ", "NY", "OH", "OK", "PA", "UT", "VA", "CA", "CO", "GA", "IL", "IN", "MA", "ME", "MI", "MN", "MO", "NV",
              "VT", "WY", "NC", "ND", "LA", "FL", "ID", "IA", "RI", "SC"}
ADV_NO = (SERVICE_NO - {"KS", "OH", "OK"}) | {"SD", "WV"}
REPAIR_YES = {"LA", "NY", "NC", "SD", "HI", "NM", "WA", "WI", "TN", "WY"}
INSTALL_YES = {"NC", "TN", "SD", "HI", "NM"}


def taxability_rules():
    def row(st, cat, treatment, src, conf=S, notes=None, frm=BASELINE, to=None, **extra):
        return dict(state=st, category="TAXABILITY", key=cat, frm=frm, to=to, conf=conf, name=src[0] if src else None, url=src[1] if src else None,
                    notes=notes, value={"treatment": treatment, **extra})

    for st in STATES:
        if st in NO_TAX:
            for cat in CATEGORIES:
                yield row(st, cat, "NO", NO_TAX_SRC, S, "No general sales tax.")
            continue
        ak = "Local rules apply. Alaska has no state tax." if st == "AK" else None
        yield row(st, "physical", "CONDITIONAL" if ak else "YES", SVC, S, ak or "Taxable unless a specific exemption applies.")
        t, n = CLOTHING.get(st, ("YES", None))
        yield row(st, "clothing", "CONDITIONAL" if ak else t, CLO, S, ak or n)
        if st in GROCERY_RATE:
            yield row(st, "food", "YES", GRO, S, "Reduced state rate for groceries. Prepared food takes the full rate." if st not in {"HI", "ID", "SD"} else "Groceries take the full state rate.",
                      state_rate=str(round(GROCERY_RATE[st] / 100, 6)))
        else:
            yield row(st, "food", "CONDITIONAL", GRO, S, ak or ("Exempt only at certified retail food stores." if st == "NM" else
                      "Groceries are exempt from state tax. Prepared food, candy and soft drinks are often taxable. Local tax may apply."), state_rate="0")
        for cat, table in (("saas", SAAS), ("digital", DIGITAL), ("downloaded_software", DOWNLOADED)):
            note = DIGITAL_NOTES.get((cat, st))
            if cat != "digital" and st in {"CA", "CO"}:
                yield row(st, cat, "NO", DIG, S, note, to=d(2026, 12, 31))
                if st == "CA":
                    yield row(st, cat, "YES", CDTFA, V, "Digital products (prewritten software on media, transferred electronically or accessed remotely) become taxable January 1, 2027. "
                              "Custom software and software bought solely for use outside California are excluded.", frm=d(2027, 1, 1))
                else:
                    yield row(st, cat, "CONDITIONAL" if cat == "saas" else "YES", COLO, S,
                              "HB 26-1223 repeals the downloaded software exemption January 1, 2027. SaaS is expected to be taxable but rules are pending. Negotiated licences and custom software are excluded.", frm=d(2027, 1, 1))
            else:
                yield row(st, cat, table[st], DIG, S, note)
        yield row(st, "software", "CONDITIONAL" if ak else "YES", DIG, U, ak or "Prewritten software on physical media is generally taxed as goods. Custom software often is not.")
        for cat in ("consulting", "professional", "accounting", "marketing"):
            if st in BROAD:
                yield row(st, cat, "YES", SVC, S, "The state's tax applies to services unless exempt.")
            elif st == "SD":
                yield row(st, cat, "YES", SVC, S, "Most services are taxable.")
            elif st in SERVICE_NO:
                yield row(st, cat, "NO", SVC, S, "Not among the services the state taxes, according to the source.")
            else:
                yield row(st, cat, "CONDITIONAL", None, U, "No confirmed treatment. Review needed.")
        if st in BROAD:
            yield row(st, "advertising", "YES", SVC, S)
        elif st == "WA":
            yield row(st, "advertising", "YES", SVC, S, "Taxable since October 1, 2025.", frm=d(2025, 10, 1))
            yield row(st, "advertising", "NO", SVC, S, None, to=d(2025, 9, 30))
        elif st in ADV_NO:
            yield row(st, "advertising", "NO", SVC, S)
        else:
            yield row(st, "advertising", "CONDITIONAL", SVC if st in {"CT", "OK"} else None, S if st in {"CT", "OK"} else U,
                      "The source lists advertising as taxable." if st in {"CT", "OK"} else "No confirmed treatment. Review needed.")
        yield row(st, "repair", "YES" if st in REPAIR_YES else "NO" if st == "VA" else "CONDITIONAL", SVC, S if st in REPAIR_YES | {"VA"} else U,
                  None if st in REPAIR_YES else "Separately stated labour may be treated differently from parts.")
        yield row(st, "installation", "YES" if st in INSTALL_YES else "CONDITIONAL", SVC, S if st in INSTALL_YES else U,
                  None if st in INSTALL_YES else "Often depends on whether labour is separately stated and whether the item becomes real property.")
        yield row(st, "construction", "YES" if st in BROAD | {"AZ"} else "CONDITIONAL", SVC, S if st in BROAD | {"AZ"} else U,
                  "Contractors are often treated as the consumer of materials. Review each contract type.")
        yield row(st, "shipping", SHIPPING[st], SHIP, S, SHIPPING_NOTES.get(st, "Follows the taxability of the item shipped."))
        yield row(st, "subscription", "CONDITIONAL", None, U, "Follows the item supplied: goods, software, digital content or a service.")
