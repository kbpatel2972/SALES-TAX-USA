"""State rates, sourcing, filing schedules, penalties, tax authorities and physical nexus."""
from datetime import date as d

from .common import BASELINE, NO_TAX, S, STATES, U, V

TF = ("Tax Foundation, State and Local Sales Tax Rates, Midyear 2026",
      "https://taxfoundation.org/data/all/state/2026-sales-tax-rates-midyear/")

# Statewide rate in percent (with uniform statewide local add-ons, as noted).
RATES = {
    "AL": 4, "AK": 0, "AZ": 5.6, "AR": 6.5, "CA": 7.25, "CO": 2.9, "CT": 6.35, "DC": 6, "FL": 6, "GA": 4, "HI": 4, "ID": 6,
    "IL": 6.25, "IN": 7, "IA": 6, "KS": 6.5, "KY": 6, "ME": 5.5, "MD": 6, "MA": 6.25, "MI": 6, "MN": 6.875, "MS": 7,
    "MO": 4.225, "NE": 5.5, "NV": 6.85, "NJ": 6.625, "NY": 4, "NC": 4.75, "ND": 5, "OH": 5.75, "OK": 4.5, "PA": 6, "RI": 7,
    "SC": 6, "TN": 7, "TX": 6.25, "UT": 6.1, "VT": 6, "VA": 5.3, "WA": 6.5, "WV": 6, "WI": 5, "WY": 4,
}
# No general local sales tax, so the statewide rate is the whole rate.
UNIFORM = {"CT", "DC", "IN", "KY", "ME", "MD", "MA", "MI", "RI"}
RATE_NOTES = {
    "CA": "Includes the 1.25% uniform statewide local tax.", "UT": "Includes uniform statewide local taxes.",
    "VA": "Includes the 1% uniform local tax. Some regions add more.",
    "NJ": "Reduced rates apply in Salem County and Urban Enterprise Zones.",
    "AK": "No state tax. Many municipalities levy their own.", "HI": "General excise tax. Most counties add a 0.5% surcharge.",
}
RATE_OFFICIAL = {  # read on the state's own page
    "CT": ("Connecticut DRS", "https://portal.ct.gov/DRS/Nexus/Sales-and-Use-Taxes---Nexus"),
    "ND": ("North Dakota Tax Commissioner", "https://www.tax.nd.gov/business/sales-and-use-tax"),
    "RI": ("Rhode Island Division of Taxation", "https://tax.ri.gov/tax-sections/sales-excise-taxes/remote-sellers"),
}
SST_FILES = "https://www.streamlinedsalestax.org/ratesandboundry/Rates/"
RATE_OFFICIAL |= {st: ("State rate file published through the Streamlined Governing Board", SST_FILES)
                  for st in "AR GA IN IA KS KY MI MN NE NJ NC OH OK TN VT WA WV WI WY".split()}
RATE_OFFICIAL |= {  # the statewide part of the agency's own local rate list
    "TX": ("Texas Comptroller, city rate file", "https://comptroller.texas.gov/taxes/sales/city.php"),
    "CA": ("CDTFA, city and county rates", "https://cdtfa.ca.gov/taxes-and-fees/sales-use-tax-rates.htm"),
    "IL": ("Illinois DOR, rate files", "https://tax.illinois.gov/research/taxrates/sales-tax-rate-machine-readable-files.html"),
    "NY": ("New York State, Publication 718", "https://www.tax.ny.gov/pdf/publications/sales/pub718.pdf"),
}
RATE_HISTORY = {
    "LA": [(4.45, BASELINE, d(2024, 12, 31), S, *TF), (5, d(2025, 1, 1), None, S, *TF)],
    "SD": [(4.5, BASELINE, d(2023, 6, 30), S, *TF),
           (4.2, d(2023, 7, 1), d(2027, 6, 30), V, "South Dakota Department of Revenue", "https://dor.sd.gov/businesses/taxes/sales-use-tax/"),
           (4.5, d(2027, 7, 1), None, S, *TF)],
    "NM": [(5.0, BASELINE, d(2023, 6, 30), U, *TF), (4.875, d(2023, 7, 1), None, S, *TF)],
}


def rate_rules():
    for st in STATES:
        rows = RATE_HISTORY.get(st)
        if not rows:
            name, url = RATE_OFFICIAL.get(st, TF)
            rows = [(RATES.get(st, 0), BASELINE, None, V if st in RATE_OFFICIAL else S, name, url)]
        for pct, frm, to, conf, name, url in rows:
            yield dict(state=st, category="STATE_RATE", key="", frm=frm, to=to, conf=conf, name=name, url=url,
                       notes=("No general sales tax." if st in NO_TAX else RATE_NOTES.get(st)),
                       value={"rate": str(round(pct / 100, 6)), "uniform": st in UNIFORM or st in NO_TAX, "has_tax": st not in NO_TAX})


SRC = ("Avalara, Origin vs. destination sales tax", "https://www.avalara.com/us/en/blog/origin-vs-destination-sales-tax-a-guide-for-small-businesses.html")
ORIGIN = {"AZ", "IL", "MS", "MO", "OH", "TN", "TX", "UT", "VA"}


def sourcing_rules():
    base = dict(category="SOURCING", key="", to=None, notes=None)
    for st in STATES:
        if st in NO_TAX or st == "PA":
            continue
        intra = "ORIGIN" if st in ORIGIN else "MIXED" if st == "CA" else "DESTINATION"
        notes = {"CA": "State, county and city tax follow the seller's location; district taxes follow the delivery address.",
                 "TX": "Remote sellers may elect the single local use tax rate."}.get(st)
        r = {**base, "state": st, "frm": BASELINE, "conf": S, "name": SRC[0], "url": SRC[1], "notes": notes,
             "value": {"intrastate": intra, "interstate": "DESTINATION"}}
        if st == "NM":
            r |= dict(conf=V, name="New Mexico TRD, Gross Receipts Overview", url="https://www.tax.newmexico.gov/businesses/gross-receipts-overview/",
                      notes="Sourced to where the goods or the product of the service is delivered. Professional services have exceptions (FYI-200).")
        yield r
    pa = ("Avalara, Pennsylvania changes local sales tax sourcing rules",
          "https://www.avalara.com/blog/en/north-america/2026/08/pennsylvania-changes-local-sales-tax-sourcing-rules-october-2026.html")
    yield {**base, "state": "PA", "frm": BASELINE, "to": d(2026, 9, 30), "conf": S, "name": SRC[0], "url": SRC[1],
           "value": {"intrastate": "ORIGIN", "interstate": "DESTINATION"},
           "notes": "Act 21 of 2026 is retroactive to January 1, 2026, but the Department does not enforce it before October 1, 2026."}
    yield {**base, "state": "PA", "frm": d(2026, 10, 1), "conf": S, "name": pa[0], "url": pa[1],
           "value": {"intrastate": "DESTINATION", "interstate": "DESTINATION"},
           "notes": "Act 21 of 2026. Local tax applies only in Allegheny County (1%) and Philadelphia (2%)."}


# --- Filing ---------------------------------------------------------------------------------------
DUE = ("VATAxus, 2026 US Sales Tax Due Dates by State", "https://vataxus.com/en/resources/blog/2026-us-sales-tax-due-dates/")
LAST = "LAST"
# monthly/quarterly day; annual as (month, day) of the following year, None where no source gave it
FILING = {
    "AL": (20, (1, 20)), "AK": (LAST, None), "AZ": (20, (1, 20)), "AR": (20, None), "CA": (LAST, (1, 31)), "CO": (20, (1, 20)),
    "CT": (LAST, None), "DC": (20, (10, 20)), "FL": (20, None), "GA": (20, (1, 20)), "HI": (20, (4, 20)), "ID": (20, (1, 20)),
    "IL": (20, (1, 20)), "IN": (30, (1, 31)), "IA": (LAST, (1, 31)), "KS": (25, (1, 25)), "KY": (20, None), "LA": (20, None),
    "ME": (15, (1, 15)), "MD": (20, (1, 20)), "MA": (30, (1, 30)), "MI": (20, (2, 28)), "MN": (20, (2, 5)), "MS": (20, None),
    "MO": (LAST, (1, 31)), "NE": (20, None), "NV": (20, (1, 20)), "NJ": (20, None), "NM": (25, None), "NY": (20, (3, 20)),
    "NC": (20, None), "ND": (LAST, (1, 31)), "OH": (23, None), "OK": (20, None), "PA": (20, None), "RI": (20, None),
    "SC": (20, (1, 20)), "SD": (20, None), "TN": (20, (1, 20)), "TX": (20, (1, 20)), "UT": (LAST, (1, 31)), "VT": (25, None),
    "VA": (20, None), "WA": (25, (4, 15)), "WV": (20, None), "WI": (LAST, (1, 31)), "WY": (LAST, (1, 31)),
}
FILING_OFFICIAL = {
    "LA": ("Louisiana Remote Sellers Commission, FAQ", "https://remotesellers.louisiana.gov/FAQ"),
    "MN": ("Minnesota DOR, Sales Tax Return Filing Due Dates", "https://www.revenue.state.mn.us/sales-tax-return-filing-due-dates"),
    "MS": ("Mississippi Administrative Code Title 35, Part IV", "https://www.sos.ms.gov/adminsearch/ACCode/00000159c.pdf"),
    "AK": ("Alaska Remote Seller Sales Tax Commission, FAQ", "https://arsstc.org/faqs-for-sellers/"),
    "NV": ("Nevada Department of Taxation, new sales tax filing date", "https://tax.nv.gov/wp-content/uploads/2026/01/Department-of-Taxation-New-Sales-Tax-filing-date.pdf"),
}
ROLL_UNSURE = {"AL", "IL", "KY", "LA", "VA"}  # source advises filing before the weekend
SEMIANNUAL = {"HI", "MD", "ND", "NM", "OH", "PA"}
FREQ_NOTES = {
    "AL": "Monthly once annual tax passes $2,400.", "AZ": "Monthly once estimated annual tax passes $8,000.",
    "CA": "Quarterly by default; prepayments once average monthly tax reaches $17,000.", "CO": "Monthly once tax passes $600 a month.",
    "FL": "Monthly once annual tax passes $1,000.", "GA": "Quarterly on request when average tax is under $200 a month.",
    "ID": "Quarterly on request when tax is under $750 a quarter.", "IL": "Monthly once tax passes $200 a month.",
    "IA": "Monthly once annual tax passes $1,200.", "MS": "Monthly once annual tax passes $3,599.",
    "NV": "Monthly once taxable sales pass $10,000 a month.", "NJ": "Quarterly returns; monthly payments once prior-year tax passes $30,000.",
    "NM": "Monthly once tax passes $200 a month.", "NY": "Monthly once taxable sales reach $300,000 in a quarter. Quarters end February, May, August and November.",
    "AK": "Monthly by default; quarterly under $100,000 of taxable sales.",
}
ZERO_YES = {"AZ": S, "CA": S, "CO": S, "KS": S, "DC": S, "MD": S, "SC": S, "TN": S, "IL": S, "MI": S, "VA": S, "WI": S}
ZERO_SRC = "TaxJar, zero-return filing rules (modified 10/5/2026): https://www.taxjar.com/blog/file/zero-return-sales-tax"


def filing_rules():
    for st, (day, annual) in FILING.items():
        name, url = FILING_OFFICIAL.get(st, DUE)
        value = {"day": day, "quarterly_day": day, "annual": list(annual) if annual else None,
                 "roll": "PRECEDING" if st in ROLL_UNSURE else "NEXT",
                 "frequencies": ["Monthly", "Quarterly", "Annual"] + (["Semiannual"] if st in SEMIANNUAL else []),
                 "quarters": "NY" if st == "NY" else "CALENDAR", "payment_day": 25 if st == "SD" else None,
                 "payment_preceding_business_day": st == "FL",
                 "day_overrides": {"1": 23} if st == "VT" else {},
                 "zero_return": "YES" if st in ZERO_YES else "CONFIRM",
                 "frequency_note": FREQ_NOTES.get(st, "Assigned by the state when the account is opened.")}
        notes = {"IN": "Larger filers are due on the 20th.", "KY": "Some larger accounts are due on the 25th.", "WI": "Larger filers are due on the 20th.",
                 "SD": "Return due on the 20th, electronic payment due on the 25th.", "FL": "Electronic payment is due the business day before.",
                 "HI": "An annual reconciliation (Form G-49) is due April 20 in addition to periodic returns."}.get(st, "")
        if annual is None:
            notes = (notes + " No source found for an annual due date.").strip()
        if st in ROLL_UNSURE:
            notes = (notes + " Weekend rule not confirmed, so the earlier business day is shown.").strip()
        common = dict(state=st, category="FILING", key="", conf=V if st in FILING_OFFICIAL and st != "NV" else S, name=name, url=url,
                      notes=(notes + " Zero returns: " + ZERO_SRC).strip())
        if st == "NV":
            yield {**common, "frm": BASELINE, "to": d(2025, 12, 31), "value": {**value, "day": LAST, "quarterly_day": LAST, "annual": [1, 31]}}
            yield {**common, "frm": d(2026, 1, 1), "to": None, "value": value, "notes": "Due date moved to the 20th for 2026. " + common["notes"]}
        else:
            yield {**common, "frm": BASELINE, "to": None, "value": value}


PEN = ("Taxwire, Sales Tax Penalties and Interest by State (September 2026)", "https://www.taxwire.com/blog/sales-tax-penalties-and-interest-by-state")
C = "Confirm with the state"
PENALTIES = {  # late filing, late payment, interest
    "AL": ("Greater of 10% of tax or $50", "10% of unpaid tax", C),
    "AK": ("$25 a month, up to $100 (Commission code)", "5% a month, up to 20%", "15% a year"),
    "AZ": ("4.5% a month, $25 minimum, 25% cap", "0.5% a month, 10% cap", "About 10% (unconfirmed)"),
    "AR": ("5% a month, 35% combined cap", "1% a month, 35% combined cap", "10% a year"),
    "CA": ("10% of tax (combined cap with late payment)", "10% of tax (combined cap)", "Federal underpayment rate plus 3%"),
    "CO": ("Greater of $15 or 10%, plus 0.5% a month", "Same penalty", "Federal underpayment rate plus 3%"),
    "CT": (C, "Greater of 15% of tax or $50", "1% a month"), "DC": ("5% a month, 25% cap", "Same penalty", "10% a year, compounded daily"),
    "FL": ("10% of tax, $50 minimum", "Same penalty", "11% (July to December 2026)"),
    "GA": ("5% of unpaid tax, 25% cap", "0.5% a month, 25% cap", "9.75% (2026)"),
    "HI": ("5% a month, 25% cap", "20% if unpaid 60 days after timely filing", "Two-thirds of 1% a month"),
    "ID": ("5% a month, 25% cap, $10 minimum", "0.5% a month, 25% cap", "Set each year"),
    "IL": ("Lesser of $250 or 2% of tax; more after notice", "2% (1-30 days), 10% (31+ days)", C),
    "IN": ("Greater of 10% of tax or $5", "Same penalty", "7% (2026)"), "IA": ("5%", "5%, can stack", C),
    "KS": ("1% a month, 24% cap", "Same structure", "About 9%"), "KY": ("2% per 30 days, 20% cap, $10 minimum", "Same structure", "About 9% (2026)"),
    "LA": ("5% per 30 days, 25% cap", "Same penalty", "10.5% (2026)"), "ME": ("Greater of 10% of tax or $25; 25% after demand", "1% a month, 25% cap", "7%, compounded monthly"),
    "MD": ("Up to 25%", "Up to 25%", "11.4825% (2025)"), "MA": ("0.5% a month, 25% cap", "Same structure", "Federal short-term rate plus 4%"),
    "MI": ("5%, then 5% a month, 25% cap", "Same structure", "Prime plus 1%"), "MN": ("5% of tax", "5% to 15%", "7% (2026)"),
    "MS": ("10%, 25% cap with interest", "Same penalty", "0.5% a month"), "MO": ("5% a month, 25% cap", "5% flat if filed but unpaid", "7% (2026)"),
    "NE": ("Greater of 10% of tax or $25", "Same penalty", "8% a year"), "NV": ("Graduated, up to 10%", "Same scale", "0.75% a month"),
    "NJ": ("5% a month, 25% cap, plus $100 a month", "5% of tax", "Prime plus 3%"), "NM": ("2% a month, 20% cap", "Same penalty", "7% (Q3 2026)"),
    "NY": ("10% first month, 1% each further month, 30% cap", C, "Set quarterly"), "NC": ("5% a month, 25% cap", "5% a month, 25% cap", "About 7% (2026)"),
    "ND": ("5% a month, 25% cap", "Same structure", "12% a year after the first month"), "OH": ("Up to 15%", "Up to 50% of tax collected but not remitted", C),
    "OK": (C, "10%, up to 25% after demand", "1.25% a month"), "PA": ("5% a month, 25% cap, $5 minimum", "Same structure", "Set each year"),
    "RI": (C, "10% of tax", "18% a year on collected tax"), "SC": ("5% a month, 25% cap", "0.5% a month, 25% cap", "Federal rate plus an add-on"),
    "SD": ("Greater of 10% of tax or $10 after 30 days", "Same structure", "1% a month"), "TN": ("5% a month, 25% cap, $15 minimum", "Same structure", "11.5% (to June 30, 2026)"),
    "TX": ("5% (1-30 days) or 10% (after 30), plus $50 per late report", "Same tiers", "Prime plus 1% from day 61"),
    "UT": ("2%, 5% or 10% by days late, $20 minimum", "Same tiers", "7% (2026)"), "VT": ("5% a month, 25% cap", "Same structure", "7.75% (2026)"),
    "VA": ("6% a month, 30% cap, $10 minimum", "Same structure", "Federal underpayment rate plus 2%"), "WA": ("9%, 19%, then 29%", "Same structure", "6% (2026)"),
    "WV": ("5% a month, 25% cap", "0.5% a month", "Set twice a year, 8% floor"), "WI": ("$20 plus 5% a month, 25% cap", "Same structure", "1.5% a month"),
    "WY": (C, C, C),
}


def penalty_rules():
    for st, (late, pay, interest) in PENALTIES.items():
        yield dict(state=st, category="PENALTY", key="", frm=BASELINE, to=None, conf=U if late == C and pay == C else S, name=PEN[0], url=PEN[1],
                   notes="Summary only. Confirm current amounts before advising a client.", value={"late_filing": late, "late_payment": pay, "interest": interest})


# --- Authorities ----------------------------------------------------------------------------------
# name, website, registration page, filing and payment page. Every address was returned by a search of the
# agency's own domain on 2026-12-22. None means no page was confirmed.
W = "https://www."
AUTH = {
    "AL": ("Alabama Department of Revenue", W + "revenue.alabama.gov/", W + "revenue.alabama.gov/faqs/how-do-i-apply-or-register-for-a-sales-tax-number/", "https://myalabamataxes.alabama.gov/tap/_/"),
    "AK": ("Alaska Remote Seller Sales Tax Commission", "https://arsstc.org/", "https://arsstc.munirevs.com/", "https://arsstc.munirevs.com/"),
    "AZ": ("Arizona Department of Revenue", "https://azdor.gov/", "https://azdor.gov/business/transaction-privilege-tax/retail-sales-subject-tpt/out-of-state-sellers/licensing-and", "https://azdor.gov/transaction-privilege-tax/tpt-license/tpt-filing-frequency"),
    "AR": ("Arkansas Department of Finance and Administration", W + "dfa.arkansas.gov/office/taxes/excise-tax-administration/sales-use-tax/", W + "dfa.arkansas.gov/office/taxes/excise-tax-administration/sales-use-tax/register-for-a-tax-account/", W + "dfa.arkansas.gov/office/taxes/excise-tax-administration/sales-use-tax/electronic-filing-and-payment-options/"),
    "CA": ("California Department of Tax and Fee Administration", "https://cdtfa.ca.gov/", "https://cdtfa.ca.gov/industry/out-of-state-retailers/registration.htm", "https://cdtfa.ca.gov/taxes-and-fees/sales-use-tax-returns-filing-dates.htm"),
    "CO": ("Colorado Department of Revenue", "https://tax.colorado.gov/", "https://tax.colorado.gov/standard-retail-license", "https://tax.colorado.gov/sales-tax-filing-information"),
    "CT": ("Connecticut Department of Revenue Services", "https://portal.ct.gov/drs/sales-tax/tax-information", "https://portal.ct.gov/drs/businesses/new-business-resource-center/registering-with-drs", "https://portal.ct.gov/DRS/Sales-Tax/Filing-Timely-Returns"),
    "DC": ("DC Office of Tax and Revenue", None, None, None),
    "FL": ("Florida Department of Revenue", "https://floridarevenue.com/taxes/taxesfees/Pages/sales_tax.aspx", "https://floridarevenue.com/taxes/eservices/Pages/registration.aspx", "https://floridarevenue.com/taxes/taxesfees/Pages/sales_tax.aspx"),
    "GA": ("Georgia Department of Revenue", "https://dor.georgia.gov/taxes/sales-use-tax", "https://dor.georgia.gov/how-register-sales-and-use-tax-account", "https://dor.georgia.gov/taxes/business-taxes/sales-use-tax/file-pay"),
    "HI": ("Hawaii Department of Taxation", "https://tax.hawaii.gov/geninfo/get/", "https://tax.hawaii.gov/geninfo/licensing/", "https://hitax.hawaii.gov/_/"),
    "ID": ("Idaho State Tax Commission", "https://tax.idaho.gov/", "https://tax.idaho.gov/taxes/sales-use/guides-for-certain-groups/online-sellers/steps/", "https://tax.idaho.gov/taxes/sales-use/stfiling/"),
    "IL": ("Illinois Department of Revenue", "https://tax.illinois.gov/", "https://tax.illinois.gov/content/dam/soi/en/web/tax/research/taxinformation/sales/documents/pio-104.pdf", "https://tax.illinois.gov/research/publications/pubs/retailers-overview-of-sales-and-use-tax/requirements-for-retailers-who-file-form-st-1.html"),
    "IN": ("Indiana Department of Revenue", W + "in.gov/dor/i-am-a/business-corp/sales-tax/", W + "in.gov/dor/i-am-a/business-corp/remote-sellers/", W + "in.gov/dor/i-am-a/business-corp/sales-tax/"),
    "IA": ("Iowa Department of Revenue", "https://revenue.iowa.gov/", "https://revenue.iowa.gov/permits-licensing/business-permit-registration", "https://revenue.iowa.gov/taxes/frequently-asked-questions/govconnectiowa"),
    "KS": ("Kansas Department of Revenue", W + "ksrevenue.gov/faqs-taxsales.html", W + "ksrevenue.gov/pdf/pub1216.pdf", W + "ksrevenue.gov/faqs-taxsales.html"),
    "KY": ("Kentucky Department of Revenue", "https://revenue.ky.gov/Business/Sales-Use-Tax/Pages/default.aspx", "https://revenue.ky.gov/Business/Pages/Register-Business.aspx", "https://revenue.ky.gov/Business/Sales-Use-Tax/Pages/default.aspx"),
    "LA": ("Louisiana Sales and Use Tax Commission for Remote Sellers", "https://remotesellers.louisiana.gov/", "https://remotesellersfiling.la.gov/", "https://remotesellersfiling.la.gov/"),
    "ME": ("Maine Revenue Services", W + "maine.gov/revenue/faq/sales-use-service-provider-tax", W + "maine.gov/revenue/sites/maine.gov.revenue/files/inline-files/25_Central_reg_app_booklet%20.pdf", W + "maine.gov/revenue/taxes/sales-use-service-provider-tax/rates-due-dates"),
    "MD": ("Comptroller of Maryland", W + "marylandcomptroller.gov/", W + "marylandcomptroller.gov/content/dam/mdcomp/tax/filing-online/maryland-tax-connect/Register-Business-Maryland-Guide.pdf", "https://services.marylandcomptroller.gov/taxes?id=kb_article_view&sysparm_article=KB0010107"),
    "MA": ("Massachusetts Department of Revenue", W + "mass.gov/guides/sales-and-use-tax", W + "mass.gov/info-details/register-your-business-with-masstaxconnect", W + "mass.gov/info-details/filing-returns-in-masstaxconnect"),
    "MI": ("Michigan Department of Treasury", W + "michigan.gov/taxes/business-taxes/sales-use-tax", W + "michigan.gov/taxes/business-taxes/new-business-registration", W + "michigan.gov/taxes/business-taxes/sales-use-tax"),
    "MN": ("Minnesota Department of Revenue", W + "revenue.state.mn.us/", W + "revenue.state.mn.us/minnesota-tax-id-requirements", W + "revenue.state.mn.us/sales-tax-return-filing-due-dates"),
    "MS": ("Mississippi Department of Revenue", W + "dor.ms.gov/sales-and-use-tax", W + "dor.ms.gov/business/sales-use-tax/register-taxes", W + "dor.ms.gov/business/sales-use-tax/online-filing"),
    "MO": ("Missouri Department of Revenue", "https://dor.mo.gov/taxation/business/tax-types/sales-use/", "https://dor.mo.gov/register-business/", "https://mytax.mo.gov/rptp/portal/home/fileandpaybusinesstaxesonline"),
    "NE": ("Nebraska Department of Revenue", "https://revenue.nebraska.gov/businesses/sales-and-use-tax/information-remote-sellers-and-marketplace-facilitators", "https://revenue.nebraska.gov/businesses/starting-business-nebraska", None),
    "NV": ("Nevada Department of Taxation", "https://tax.nv.gov/", "https://tax.nv.gov/wp-content/uploads/2025/07/SEID-Handouts-For-Print.pdf", "https://tax.nv.gov/"),
    "NJ": ("New Jersey Division of Taxation", W + "nj.gov/treasury/taxation/onlinebus.shtml", W + "nj.gov/treasury/revenue/gettingregistered.shtml", W + "nj.gov/treasury/taxation/su_12.shtml"),
    "NM": ("New Mexico Taxation and Revenue Department", W + "tax.newmexico.gov/businesses/gross-receipts-overview/", "https://realfile.tax.newmexico.gov/FYI-102%20Information%20for%20New%20Businesses", None),
    "NY": ("New York State Department of Taxation and Finance", W + "tax.ny.gov/bus/doingbus/sell.htm", W + "tax.ny.gov/e-services/elcoa/", W + "tax.ny.gov/pubs_and_bulls/tg_bulletins/st/filing_requirements_for_sales_and_use_tax_returns.htm"),
    "NC": ("North Carolina Department of Revenue", W + "ncdor.gov/taxes-forms/sales-and-use-tax/sales-and-use-tax-frequently-asked-questions", W + "ncdor.gov/taxes-forms/sales-and-use-tax/sales-and-use-tax-forms-and-certificates/sales-and-use-tax-registration-applications/sales-tax-guidance-newly-registered-taxpayers", W + "ncdor.gov/taxes-forms/sales-and-use-tax/sales-and-use-tax-filing-requirements-payment-options/filing-frequency-and-due-dates"),
    "ND": ("North Dakota Office of State Tax Commissioner", W + "tax.nd.gov/business/sales-and-use-tax", W + "tax.nd.gov/business/sales-and-use-tax", W + "tax.nd.gov/business/sales-and-use-tax"),
    "OH": ("Ohio Department of Taxation", "https://tax.ohio.gov/business/sales-and-use-tax/sales-and-use-tax", "https://tax.ohio.gov/business/ohio-business-taxes/sales-and-use/registration/", "https://tax.ohio.gov/help-center/faqs/sales-and-use-information-for-vendors-licensing-and-filing/"),
    "OK": ("Oklahoma Tax Commission", "https://oklahoma.gov/tax/helpcenter/businesses.html", "https://oklahoma.gov/content/dam/ok/en/tax/documents/forms/businesses/general/Packet-A.pdf", "https://oktap.tax.ok.gov/oktap/web/webfiles/Registering_for_OkTAP.pdf"),
    "PA": ("Pennsylvania Department of Revenue", W + "pa.gov/agencies/revenue/resources/tax-types-and-information/sales-use-and-hotel-occupancy-tax", W + "pa.gov/services/revenue/register-my-business-for-taxes", W + "pa.gov/agencies/revenue/resources/tax-types-and-information/sales-use-and-hotel-occupancy-tax"),
    "RI": ("Rhode Island Division of Taxation", "https://tax.ri.gov/tax-sections/sales-excise-taxes/sales-use-tax", "https://tax.ri.gov/online-services/register-your-business-online", "https://tax.ri.gov/tax-sections/sales-excise-taxes/sales-use-tax"),
    "SC": ("South Carolina Department of Revenue", "https://dor.sc.gov/sales-use-tax-index/sales-tax", "https://dor.sc.gov/businesses/apply-business-tax-account/licensing-retail-license", "https://dor.sc.gov/sales-use-tax-index/sales-tax"),
    "SD": ("South Dakota Department of Revenue", "https://dor.sd.gov/businesses/taxes/sales-use-tax/", "https://dor.sd.gov/businesses/taxes/sales-use-tax/", "https://dor.sd.gov/media/nm5nsnun/epath-payments_082025.pdf"),
    "TN": ("Tennessee Department of Revenue", W + "tn.gov/revenue/taxes/sales-and-use-tax/due-dates-and-tax-rates.html", W + "tn.gov/revenue/taxes/sales-and-use-tax/out-of-state-dealers-marketplace-facilitators.html", "https://revenue.support.tn.gov/hc/en-us/articles/360058589911-SUT-9-Sales-and-Use-Tax-Filing-Filing-Due-Dates"),
    "TX": ("Texas Comptroller of Public Accounts", "https://comptroller.texas.gov/taxes/sales/", "https://comptroller.texas.gov/taxes/sales/remote-sellers.php", "https://comptroller.texas.gov/taxinfo/sales/sales_webfile_payment.html"),
    "UT": ("Utah State Tax Commission", "https://tax.utah.gov/business/sales-tax/sales/", "https://tax.utah.gov/sales/remote-sellers", "https://tax.utah.gov/due-dates/"),
    "VT": ("Vermont Department of Taxes", "https://tax.vermont.gov/business/sales-and-use-tax", "https://tax.vermont.gov/business/register", "https://tax.vermont.gov/business/sales-and-use-tax"),
    "VA": ("Virginia Department of Taxation", W + "tax.virginia.gov/retail-sales-and-use-tax", W + "tax.virginia.gov/business-account-faqs", W + "tax.virginia.gov/retail-sales-and-use-tax"),
    "WA": ("Washington Department of Revenue", "https://dor.wa.gov/doing-business/business-types/out-state-businesses", "https://dor.wa.gov/open-business/new-business-information", "https://dor.wa.gov/file-pay-taxes/filing-frequencies-due-dates"),
    "WV": ("West Virginia Tax Division", "https://tax.wv.gov/business/salesandusetax/pages/salesandusetax.aspx", "https://tax.wv.gov/Business/BusinessRegistration/Pages/BusinessRegistrationQuestionsAndAnswers.aspx", "https://tax.wv.gov/business/salesandusetax/pages/salesandusetax.aspx"),
    "WI": ("Wisconsin Department of Revenue", W + "revenue.wi.gov/Pages/FAQS/pcs-sales.aspx", W + "revenue.wi.gov/Pages/FAQS/pcs-seller.aspx", W + "revenue.wi.gov/Pages/FAQS/pcs-sales.aspx"),
    "WY": ("Wyoming Department of Revenue", "https://revenue.wyo.gov/", "https://excise-wyifs.wy.gov/", "https://excise-wyifs.wy.gov/"),
}


def authority_rules():
    for st in STATES:
        name, site, reg, file = AUTH.get(st, (None, None, None, None))
        yield dict(state=st, category="AUTHORITY", key="", frm=BASELINE, to=None, conf=V if site else U, name=name, url=site,
                   notes="No general sales tax." if st in NO_TAX else (None if site else "Official links still to be added by an administrator."),
                   value={"name": name, "website": site, "register_url": reg, "file_url": file, "pay_url": file})


# --- Physical nexus -------------------------------------------------------------------------------
CASES = "U.S. Supreme Court: National Geographic (1977), Scripto v. Carson (1960), Tyler Pipe (1987), South Dakota v. Wayfair (2018)"
PHYSICAL = {
    "office": ("ESTABLISHED", "An office or other place of business in the state creates physical nexus.", ["Lease or deed", "Date the location opened"]),
    "employee": ("ESTABLISHED", "Employees who live or regularly work in the state, including remote staff, generally create physical nexus.", ["Work location and duties", "Hire date in the state"]),
    "warehouse": ("ESTABLISHED", "Owning or leasing a warehouse creates physical nexus.", ["Lease or deed", "Date first used"]),
    "property": ("ESTABLISHED", "Owning or leasing real or tangible property in the state generally creates physical nexus.", ["Description of the property", "Dates of ownership or lease"]),
    "third_party_inventory": ("REVIEW", "Inventory held in someone else's warehouse usually creates physical nexus in the state where it sits.", ["Warehouse provider and address", "First date stock arrived"]),
    "fba_inventory": ("REVIEW", "Amazon may move stock between states. Stock usually creates physical nexus, but several states relieve sellers whose only sales are through a marketplace that collects.",
                      ["Amazon inventory event report by state", "Whether there are any sales outside the marketplace"]),
    "representative": ("REVIEW", "In-state contractors or sales representatives who help make or keep a market can create physical nexus.", ["Contract and duties", "Time spent in the state"]),
    "installation": ("REVIEW", "Installing, repairing or servicing goods in the state often creates physical nexus.", ["Who performs the work", "Number of visits a year"]),
    "trade_show": ("REVIEW", "Rules differ by state on the number of days and whether sales or orders are taken. A temporary seller's permit may be needed even without full nexus.",
                   ["Days attended a year", "Whether orders were taken or goods sold"]),
    "other": ("REVIEW", "Describe the activity for a professional to assess.", ["Description of the activity"]),
}


def physical_rules():
    for st in STATES:
        if st in NO_TAX:
            continue
        for kind, (result, text, info) in PHYSICAL.items():
            conf, name, url, notes = S, CASES, None, "General constitutional principle. State-specific exceptions have not been loaded."
            value = {"result": result, "implication": text, "info_needed": info}
            if st == "CT" and kind == "fba_inventory":
                conf, name = V, "Connecticut DRS, Registering with DRS"
                url, notes = "https://portal.ct.gov/drs/businesses/new-business-resource-center/registering-with-drs", None
                value |= {"result": "ESTABLISHED", "implication": "Connecticut requires registration when goods are held at a marketplace facilitator's premises in the state, even below the economic thresholds."}
            if st == "GA" and kind == "trade_show":
                conf, name = V, "Georgia DOR, Out-of-State Sellers"
                url, notes = "https://dor.georgia.gov/taxes/sales-use-tax/out-state-sellers", None
                value |= {"implication": "Georgia has a limited trade show exemption, lost when the seller earned more than $100,000 of net income from those activities in the prior calendar year. Tax is still due on goods sold at the event."}
            if st == "AK":
                notes = "Alaska has no state tax. Register directly with each borough or city where the business is physically present."
                value["result"] = "REVIEW"
            yield dict(state=st, category="PHYSICAL_NEXUS", key=kind, frm=BASELINE, to=None, conf=conf, name=name, url=url, notes=notes, value=value)
