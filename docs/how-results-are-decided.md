# How results are decided

## Economic nexus

For each state the engine takes the rule in force on the date tested and works through:

1. **Window.** Current or previous calendar year, previous year only, rolling 12 months, rolling 12 months at quarter end, 12 months to September 30 (Connecticut), or four New York sales tax quarters.
2. **Basis.** Gross, retail (gross less wholesale and resale) or taxable sales; goods only where the state says so.
3. **Marketplace sales.** Counted or left out, state by state.
4. **Threshold.** "More than" and "at least" are different at the exact limit. A transaction test may be an alternative, an additional test, or absent.

Data is often less detailed than the law, so each figure is a range. An annual total that only partly overlaps a 12-month window counts as anything from zero to the full amount, and an unknown marketplace share does the same. The result is **met** only when the low end passes, **not met** only when the high end fails, and otherwise goes to **review**.

If one part of a rule is not confirmed on an official page, the engine also runs the test with the other reading. When that changes the answer, the state goes to review.

The state page shows every step.

## Physical nexus

Tested separately from sales. Offices, employees, warehouses and property establish nexus. Third-party stock, marketplace stock, representatives, installation work, trade shows and ended presence go to review, with the information still needed.

## Registration

- **Yes** needs established physical nexus, or a met economic threshold on a confirmed rule whose answer does not depend on an unconfirmed part.
- **Review** applies when the client sells only through marketplaces, only for resale, only exempt items, or has presence but no sales; in Alaska, which has local taxes only; and when nexus was met in the past but not now.
- Nexus, the duty to register, the permit and the start of collection are separate. Collection is never suggested before a permit is on file.

## Liability

Direct taxable sales times the state rate plus the average local rate recorded on the registration. A liability uploaded from the client's own tax engine, or entered from the return, takes its place. The amount due starts from the larger of liability and tax collected.

## Local rates

A ZIP+4 is matched to the state's boundary file and gives the exact rate. A ZIP alone gives one rate when the whole ZIP shares it, and a range when it does not. Where the state lists rates by place, the city or county is used. The app never picks one rate silently when several are possible, and it says so when nothing is loaded.

## Rules

A saved version is never edited; the database refuses it. A law change adds a version with a later start date. A correction adds a version with the same start date and marks the old one as replaced. "Applied to dates from January 1, 2023" is the start of the library's look-back unless the notes give the state's own effective date.
