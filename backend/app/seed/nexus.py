"""Economic nexus rules.

Fields of a rule value:
  sales, sales_op      dollar threshold and how it is compared ("gt": more than, "gte": at least)
  txns, txns_op        transaction threshold or None
  join                 "OR" / "AND" when both tests exist
  period               see engine/periods.py
  basis                GROSS (all sales), RETAIL (excludes wholesale and resale) or TAXABLE
  basis_alt            a second reading of the basis where sources differ; the engine tests both
  marketplace          INCLUDE or EXCLUDE sales a marketplace facilitator collected on
  goods_only           True when only tangible personal property counts
  start                how the registration / collection date follows from the crossing date
  register_days        days to register when the state sets a separate registration deadline
  confidence_by_field  overrides where one part of the rule is less certain than the rest
"""
from datetime import date as d

from .common import S, SST, STI, V

NEXT = {"type": "NEXT_DAY"}


def month_after(days):  # first day of the first month that begins at least `days` after crossing
    return {"type": "MONTH_BEGINNING_AFTER_DAYS", "days": days}


def nth_month(n):  # first day of the nth calendar month after the crossing month
    return {"type": "NTH_MONTH", "n": n}


def within(days):  # latest first-of-month that is no more than `days` after crossing
    return {"type": "MONTH_WITHIN_DAYS", "days": days}


SAME_DAY = {"type": "SAME_DAY"}


def rule(frm, url, name, *, sales=100_000, op="gt", txns=None, txns_op="gte", join=None, period="PREV_OR_CURR_CY",
         basis="GROSS", alt=None, mkt="INCLUDE", goods=False, start=NEXT, reg=None, to=None, conf=V, soft=(),
         notes="", exclusions=()):
    return {
        "from": frm, "to": to, "confidence": conf, "url": url, "name": name, "notes": notes,
        "value": {
            "sales": sales, "sales_op": op, "txns": txns, "txns_op": txns_op,
            "join": join or ("OR" if txns else None), "period": period, "basis": basis, "basis_alt": alt,
            "marketplace": mkt, "goods_only": goods, "start": start, "register_days": reg,
            "exclusions": list(exclusions), "confidence_by_field": {f: S for f in soft},
        },
    }


RESALE = "Sales for resale and wholesale sales"
MKT = "Sales on which a marketplace facilitator collects the tax"
R = "Department of Revenue"

NEXUS = {
    "AL": [rule(d(2018, 10, 1), "https://www.revenue.alabama.gov/faqs/are-all-remote-sellers-required-to-register-in-alabama/",
        f"Alabama {R}, remote seller FAQ", sales=250_000, period="PREV_CY", basis="RETAIL", mkt="EXCLUDE",
        start=SAME_DAY, soft=["start"], exclusions=[RESALE, "Sales through a marketplace in the Simplified Sellers Use Tax program"],
        notes="Eligible remote sellers may use the Simplified Sellers Use Tax (SSUT) program instead of ordinary registration. "
              "The threshold test is paired with the activities listed in Alabama Code 40-23-68. Sources place the start at January 1 after the year the threshold is passed.")],
    "AK": [
        rule(d(2020, 1, 6), *STI[::-1], txns=200, to=d(2024, 12, 31), conf=S, start=month_after(30),
             notes="Local taxes only, administered by the Alaska Remote Seller Sales Tax Commission."),
        rule(d(2025, 1, 1), "https://arsstc.org/faqs-for-sellers/", "Alaska Remote Seller Sales Tax Commission, FAQs for sellers",
             start=month_after(30), soft=["start", "marketplace", "period"],
             notes="Alaska has no state sales tax. The threshold is measured on statewide sales, but a duty exists only where goods are delivered into a "
                   "municipality that joined the Commission. The Commission's FAQ tests the previous calendar year; the Sales Tax Institute lists the current or previous year. The wider test is used here.")],
    "AZ": [rule(d(2021, 1, 1), "https://azdor.gov/business/transaction-privilege-tax/retail-sales-subject-tpt/out-state-sellers/economic-threshold",
        f"Arizona {R}, Economic Threshold", mkt="EXCLUDE", start=month_after(30), exclusions=[MKT],
        notes="Measured on Arizona gross sales before any deductions. Transaction privilege tax (TPT) is imposed on the seller.")],
    "AR": [rule(d(2019, 7, 1), "https://www.dfa.arkansas.gov/office/taxes/excise-tax-administration/sales-use-tax/remote-sellers/",
        "Arkansas DFA, Remote Sellers and Marketplace Facilitators", txns=200, basis="TAXABLE", mkt="EXCLUDE",
        soft=["basis", "marketplace", "start"], exclusions=[MKT])],
    "CA": [rule(d(2019, 4, 25), "https://cdtfa.ca.gov/industry/wayfair/frequently-asked-questions.htm",
        "CDTFA, Use Tax Collection Requirements FAQ", sales=500_000, goods=True, start=NEXT, soft=["marketplace"],
        notes="Counts all sales of tangible personal property for delivery in California, including nontaxable sales and sales for resale, by the seller and related persons. "
              "Add related persons' sales before relying on the result. The CDTFA example requires registration on the day the threshold is passed, with tax on later sales. "
              "From January 1, 2027 California taxes prewritten software and SaaS as digital products; the CDTFA notice does not say how that affects this threshold.")],
    "CO": [rule(d(2019, 4, 14), "https://tax.colorado.gov/out-of-state-businesses", f"Colorado {R}, Out-of-State Businesses",
        basis="RETAIL", mkt="EXCLUDE", start=month_after(90), soft=["marketplace"], exclusions=[RESALE, MKT],
        notes="Home-rule cities administer their own taxes and may need separate registration.")],
    "CT": [rule(d(2019, 7, 1), "https://portal.ct.gov/drs/businesses/new-business-resource-center/registering-with-drs",
        "Connecticut DRS, Registering with DRS", op="gte", txns=200, join="AND", period="CT_SEP_30", basis="GROSS", alt="RETAIL",
        start=NEXT, soft=["basis", "start"],
        notes="Both tests must be met in the 12 months ending September 30. Marketplace sales count (OCG-8).")],
    "DC": [rule(d(2019, 1, 1), *SST[::-1], txns=200, basis="RETAIL", conf=S, exclusions=[RESALE])],
    "FL": [rule(d(2021, 7, 1), "https://floridarevenue.com/taxes/tips/Documents/TIP_21A01-03.pdf",
        f"Florida {R}, TIP 21A01-03", period="PREV_CY", basis="TAXABLE", mkt="EXCLUDE", goods=True, start=SAME_DAY,
        soft=["marketplace", "start"], exclusions=[MKT], notes="Tests taxable remote sales of tangible personal property in the previous calendar year only.")],
    "GA": [rule(d(2020, 1, 1), "https://dor.georgia.gov/document/document-sut-pb/sut-2019-02/download",
        f"Georgia {R}, Policy Bulletin SUT-2019-02", txns=200, basis="RETAIL", mkt="EXCLUDE", goods=True,
        soft=["marketplace", "start"], exclusions=[RESALE, MKT])],
    "HI": [rule(d(2018, 7, 1), "https://files.hawaii.gov/tax/news/announce/ann18-10_amended.pdf",
        "Hawaii Department of Taxation, Announcement 2018-10", op="gte", txns=200, start=nth_month(1), soft=["marketplace", "start"],
        notes="Hawaii imposes a general excise tax (GET) on the business, not a sales tax. Wholesale activity is also subject to GET at a lower rate.")],
    "ID": [rule(d(2019, 6, 1), "https://tax.idaho.gov/taxes/sales-use/guides-for-certain-groups/online-sellers/online-guide/",
        "Idaho State Tax Commission, Online Sellers Guide", soft=["basis", "marketplace", "start"])],
    "IL": [
        rule(d(2018, 10, 1), *STI[::-1], op="gte", txns=200, period="ROLLING_12M_QTR", basis="RETAIL", mkt="EXCLUDE", goods=True,
             to=d(2025, 12, 31), conf=S, exclusions=[RESALE, MKT]),
        rule(d(2026, 1, 1), "https://tax.illinois.gov/research/publications/bulletins/fy-2026-12.html",
             f"Illinois {R}, Bulletin FY 2026-12", op="gte", period="ROLLING_12M_QTR", basis="RETAIL", alt="GROSS", mkt="EXCLUDE", goods=True,
             soft=["basis", "marketplace", "start"], exclusions=[RESALE, MKT],
             notes="The 200-transaction test ended January 1, 2026. Tested at each quarter end over the prior 12 months.")],
    "IN": [
        rule(d(2018, 10, 1), *STI[::-1], txns=200, mkt="EXCLUDE", to=d(2023, 12, 31), conf=S, exclusions=[MKT]),
        rule(d(2024, 1, 1), "https://www.in.gov/dor/i-am-a/business-corp/business-faq/remote-seller-faqs/",
             f"Indiana {R}, Remote Seller FAQs", mkt="EXCLUDE", soft=["start"], exclusions=[MKT])],
    "IA": [rule(d(2019, 5, 3), "https://www.legis.iowa.gov/docs/ACO/chapter/701.207.pdf", "Iowa Administrative Code 701-207",
        op="gte", start=month_after(30), notes="Collection continues through the end of that calendar year and the whole following year.")],
    "KS": [rule(d(2021, 7, 1), "https://www.ksrevenue.gov/taxnotices/notice21-17.pdf", f"Kansas {R}, Notice 21-17",
        reg=30, soft=["marketplace"], notes="Collection starts with the next sale after the threshold is passed. Registration is due within 30 days.")],
    "KY": [
        rule(d(2018, 10, 1), "https://taxanswers.ky.gov/Sales-and-Excise-Taxes/Pages/Remote-Retailers-Marketplace-Providers-FAQs.aspx",
             f"Kentucky {R}, Remote Retailers FAQ", txns=200, start=within(60), to=d(2026, 7, 31)),
        rule(d(2026, 8, 1), "https://taxanswers.ky.gov/Sales-and-Excise-Taxes/Pages/Remote-Retailers-Marketplace-Providers-FAQs.aspx",
             f"Kentucky {R}, Remote Retailers FAQ", start=within(60), notes="The 200-transaction test was repealed August 1, 2026.")],
    "LA": [
        rule(d(2020, 7, 1), "https://remotesellers.louisiana.gov/FAQ", "Louisiana Sales and Use Tax Commission for Remote Sellers, FAQ",
             txns=200, mkt="EXCLUDE", start={"type": "DAYS", "days": 60}, reg=30, to=d(2023, 7, 31), exclusions=[MKT]),
        rule(d(2023, 8, 1), "https://remotesellers.louisiana.gov/FAQ", "Louisiana Sales and Use Tax Commission for Remote Sellers, FAQ",
             mkt="EXCLUDE", start={"type": "DAYS", "days": 60}, reg=30, soft=["marketplace", "txns"], exclusions=[MKT],
             notes="The Commission's FAQ still shows a 200-transaction test. The Streamlined Governing Board and Sales Tax Institute report it was removed August 1, 2023. "
                   "The FAQ excludes marketplace sales; the Sales Tax Institute lists them as included. Remote sellers register with the Commission; sellers with physical presence register with the Department of Revenue and parishes.")],
    "ME": [rule(d(2022, 1, 1), "https://www.maine.gov/revenue/faq/marketplace", "Maine Revenue Services, Marketplace FAQ",
        mkt="EXCLUDE", start=month_after(30), exclusions=[MKT])],
    "MD": [rule(d(2018, 10, 1), "https://www.marylandcomptroller.gov/content/dam/mdcomp/tax/legal-publications/alerts/SUT_Tax_Alert_Sept2019.pdf",
        "Comptroller of Maryland, Tax Alert 09-19", txns=200, start=nth_month(1), soft=["start"],
        notes="Exempt sales, sales for resale and facilitated sales all count.")],
    "MA": [rule(d(2019, 10, 1), "https://www.mass.gov/info-details/remote-seller-and-marketplace-facilitator-faqs",
        f"Massachusetts {R}, Remote Seller FAQs (updated 2/1/2026)", mkt="EXCLUDE", start=nth_month(2), exclusions=[MKT],
        notes="Exempt sales count. Passing the threshold before November 1 of the prior year means collection from January 1.")],
    "MI": [rule(d(2018, 10, 1), "https://www.michigan.gov/taxes/business-taxes/sales-use-tax/information/remote-seller-faq",
        "Michigan Department of Treasury, Remote Seller FAQ", txns=200, period="PREV_CY", start=SAME_DAY, soft=["marketplace"],
        notes="Registration and payment start January 1 after the year the threshold is passed. A seller whose Michigan sales are all for resale has nexus but need not register.")],
    "MN": [rule(d(2019, 10, 1), "https://www.revenue.state.mn.us/sales-tax-faqs-remote-sellers",
        f"Minnesota {R}, Sales Tax for Remote Sellers", txns=200, period="ROLLING_12M", basis="RETAIL", start=within(60), exclusions=[RESALE])],
    "MS": [rule(d(2018, 9, 1), "https://www.sos.ms.gov/adminsearch/ACCode/00000159c.pdf", "Mississippi Administrative Code Title 35, Part IV, Subpart 3, Ch. 09",
        sales=250_000, period="ROLLING_12M", mkt="EXCLUDE", soft=["basis", "marketplace", "start"], exclusions=[MKT])],
    "MO": [rule(d(2023, 1, 1), "https://dor.mo.gov/faq/taxation/business/remote-seller-and-marketplace-facilitator.html",
        f"Missouri {R}, Remote Seller FAQs", period="ROLLING_12M_QTR", basis="TAXABLE", goods=True, start=nth_month(4),
        notes="Tested at the end of each calendar quarter over the preceding 12 months. Collection starts no later than three months after that quarter closes. Vendor's use tax applies.")],
    "NE": [rule(d(2019, 4, 1), "https://revenue.nebraska.gov/about/frequently-asked-questions/remote-seller-and-marketplace-facilitator-faqs",
        f"Nebraska {R}, Remote Seller FAQs", txns=200, basis="RETAIL", start=nth_month(2), exclusions=[RESALE])],
    "NV": [rule(d(2018, 11, 1), "https://tax.nv.gov/FAQs/Remote-Sellers/", "Nevada Department of Taxation, Remote Sellers FAQ",
        txns=200, basis="RETAIL", start=month_after(30), soft=["marketplace"], exclusions=[RESALE])],
    "NJ": [rule(d(2018, 11, 1), "https://www.nj.gov/treasury/taxation/remotesellers.shtml", "New Jersey Division of Taxation, Remote Sellers (4/24/2025)",
        txns=200, soft=["marketplace", "start"],
        notes="A seller above a threshold that sells only through marketplaces must register but can ask for non-reporting status.")],
    "NM": [rule(d(2021, 7, 1), "https://www.tax.newmexico.gov/businesses/gross-receipts-overview/", "New Mexico TRD, Gross Receipts Overview (11/17/2025)",
        op="gte", period="PREV_CY", basis="TAXABLE", mkt="EXCLUDE", start=SAME_DAY, soft=["marketplace", "start"], exclusions=[MKT],
        notes="Gross receipts tax is imposed on the seller and reaches most services.")],
    "NY": [rule(d(2019, 6, 24), "https://www.tax.ny.gov/pubs_and_bulls/publications/sales/nexus.htm", "New York Tax Department, Sales tax nexus (7/29/2026)",
        sales=500_000, txns=100, txns_op="gt", join="AND", period="NY_4_QTRS", goods=True, start={"type": "DAYS", "days": 50}, reg=30,
        notes="Both tests must be met in the preceding four sales tax quarters (quarters end February, May, August and November). Register within 30 days, then begin collecting 20 days later.")],
    "NC": [
        rule(d(2018, 11, 1), *STI[::-1], txns=200, to=d(2024, 6, 30), conf=S),
        rule(d(2024, 7, 1), "https://www.ncdor.gov/taxes-forms/sales-and-use-tax/remote-sales", "North Carolina DOR, Remote Sales", to=d(2026, 7, 1), soft=["start"]),
        rule(d(2026, 7, 2), "https://www.ncdor.gov/taxes-forms/sales-and-use-tax/remote-sales", "North Carolina DOR, Remote Sales", start=month_after(60),
             notes="Since July 2, 2026 a seller whose only nexus is economic starts on the first day of the first month at least 60 days after passing the threshold.")],
    "ND": [rule(d(2019, 7, 1), "https://www.tax.nd.gov/business/sales-and-use-tax", "North Dakota Tax Commissioner, Sales and Use Tax",
        basis="TAXABLE", mkt="EXCLUDE", start={"type": "EARLIER_JAN1_OR_DAYS", "days": 60}, soft=["marketplace"], exclusions=[MKT])],
    "OH": [rule(d(2019, 8, 1), "https://tax.ohio.gov/business/ohio-business-taxes/sales-and-use/out-of-state-sellers",
        "Ohio Department of Taxation, Out-of-State Sellers", txns=200, basis="RETAIL", soft=["basis", "marketplace"], exclusions=[RESALE],
        notes="Ohio's example has a seller that passes the threshold on October 15 collecting from October 16.")],
    "OK": [rule(d(2019, 11, 1), "https://oklahoma.gov/content/dam/ok/en/tax/documents/resources/rules-and-policies/letter-rulings/2026/LR-25-005.pdf",
        "Oklahoma Tax Commission, Letter Ruling LR-25-005", op="gte", basis="TAXABLE", mkt="EXCLUDE", goods=True, start=nth_month(1),
        soft=["start"], exclusions=[MKT])],
    "PA": [rule(d(2019, 7, 1), "https://www.pa.gov/agencies/revenue/resources/tax-types-and-information/sales-use-and-hotel-occupancy-tax/online-retailers",
        f"Pennsylvania {R}, Online Retailers", op="gte", period="PREV_CY", mkt="EXCLUDE", start={"type": "APRIL_1"}, exclusions=[MKT],
        notes="Sales in one calendar year create a duty from April 1 of the next year through the following March 31.")],
    "RI": [rule(d(2019, 7, 1), "https://tax.ri.gov/tax-sections/sales-excise-taxes/remote-sellers", "Rhode Island Division of Taxation, Remote Sellers",
        op="gte", txns=200, period="PREV_CY", start=SAME_DAY, soft=["marketplace", "start", "period"])],
    "SC": [rule(d(2018, 11, 1), "https://dor.sc.gov/remotesellers", "South Carolina DOR, Remote Sellers", start=nth_month(2), soft=["marketplace"])],
    "SD": [
        rule(d(2018, 11, 1), *STI[::-1], txns=200, start=month_after(30), to=d(2023, 6, 30), conf=S),
        rule(d(2023, 7, 1), "https://dor.sd.gov/businesses/taxes/sales-use-tax/", "South Dakota DOR, Sales & Use Tax", start=month_after(30),
             soft=["marketplace", "start"])],
    "TN": [rule(d(2020, 10, 1), "https://www.tn.gov/revenue/taxes/sales-and-use-tax/out-of-state-dealers-marketplace-facilitators.html",
        "Tennessee DOR, Out-of-State Dealers", op="gte", period="ROLLING_12M", basis="RETAIL", mkt="EXCLUDE", start=nth_month(3),
        soft=["marketplace", "start"], exclusions=[RESALE, MKT], notes="Exempt sales count; sales for resale do not.")],
    "TX": [rule(d(2019, 10, 1), "https://comptroller.texas.gov/taxes/sales/remote-sellers.php", "Texas Comptroller, Remote Sellers (5/18/2026)",
        sales=500_000, op="gte", period="ROLLING_12M", start=nth_month(4), soft=["marketplace"],
        notes="Total Texas revenue: taxable, nontaxable, exempt and resale sales plus separately stated freight and installation. "
              "Remote sellers may elect the single local use tax rate (1.75% in 2026) instead of destination local rates.")],
    "UT": [
        rule(d(2019, 1, 1), "https://tax.utah.gov/sales/remote-sellers", "Utah State Tax Commission, Remote Sellers", txns=200, mkt="EXCLUDE",
             to=d(2025, 6, 30), soft=["marketplace", "start"], exclusions=[MKT]),
        rule(d(2025, 7, 1), "https://tax.utah.gov/sales/remote-sellers", "Utah State Tax Commission, Remote Sellers", mkt="EXCLUDE",
             soft=["marketplace", "start"], exclusions=[MKT], notes="The 200-transaction test applied before July 1, 2025.")],
    "VT": [rule(d(2018, 7, 1), "https://tax.vermont.gov/business-and-corp/sales-and-use-tax/wayfair/faqs", "Vermont Department of Taxes, Wayfair FAQs",
        op="gte", txns=200, period="ROLLING_12M_QTR", start=month_after(30), notes="Tested at each quarter end. Taxable and exempt sales both count.")],
    "VA": [rule(d(2019, 7, 1), "https://tax.virginia.gov/remote-sellers-marketplace-facilitators-economic-nexus", "Virginia Tax, Remote Sellers",
        txns=200, basis="RETAIL", mkt="EXCLUDE", soft=["start"], exclusions=[RESALE, MKT])],
    "WA": [rule(d(2020, 1, 1), "https://dor.wa.gov/taxes-rates/retail-sales-tax/marketplace-fairness-leveling-playing-field/remote-sellers",
        "Washington DOR, Remote Sellers", start=month_after(30), notes="Counts all Washington gross receipts, including wholesale and services. The same threshold triggers business and occupation (B&O) tax.")],
    "WV": [rule(d(2019, 1, 1), "https://tax.wv.gov/business/salesandusetax/ecommerce/remotesellers/Pages/RemoteSellersAndWestVirginiaTax.aspx",
        "West Virginia Tax Division, Remote Sellers", op="gte", txns=200, soft=["marketplace", "period"])],
    "WI": [rule(d(2021, 2, 20), "https://www.revenue.wi.gov/Pages/Businesses/remote-sellers.aspx", "Wisconsin DOR, Remote Sellers (2/10/2026)",
        soft=["marketplace", "start"], notes="Counts sales for resale, taxable and exempt sales.")],
    "WY": [
        rule(d(2019, 2, 1), *STI[::-1], txns=200, mkt="EXCLUDE", to=d(2024, 6, 30), conf=S, exclusions=[MKT]),
        rule(d(2024, 7, 1), *SST[::-1], mkt="EXCLUDE", conf=S, exclusions=[MKT], notes="HB 197 (2024) removed the 200-transaction test.")],
}
