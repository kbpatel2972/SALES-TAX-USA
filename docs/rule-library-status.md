# What the rule library holds and still lacks

Checked on December 22, 2026. "Confirmed" means the value was read on a government page, or in a state's own rate file, that day by an AI research tool. A person has not checked it. A professional should open each source and use **Sign off** in the rule library.

| Rules in force | Confirmed | Secondary source | UNVERIFIED |
| --- | --- | --- | --- |
| Economic nexus | 45 | 2 (DC, WY) | 0 |
| Physical nexus | 2 | 468 | 0 |
| State rates | 27 | 24 | 0 |
| Sourcing | 1 | 46 | 0 |
| Taxability | 0 | 587 | 280 |
| Filing schedules | 4 | 43 | 0 |
| Penalties and interest | 0 | 46 | 1 |
| Tax authorities and links | 46 | 0 | 5 (DC and the four states with no sales tax) |

Within confirmed economic nexus rules, single parts such as marketplace treatment or the start date may still rest on a secondary source. Those parts are marked, and they send a state to review when they would change the answer.

## Gaps

- **Local rates cover 24 states from official files, plus Pennsylvania's two.** The other states with local tax are Alabama, Alaska, Arizona, Colorado, Hawaii, Idaho, Louisiana, Mississippi, Missouri, New Mexico, South Carolina and Virginia. They show the state rate with a warning until an administrator uploads rates by CSV. The Limits section below says what each file can and cannot answer.
- Physical nexus uses general constitutional principles. State exceptions, such as trade show days, are loaded for Connecticut and Georgia only.
- Service taxability is the weakest area: 280 entries are placeholders.
- Annual due dates are missing where no source gave one. State holidays are not included.
- Prepayments and accelerated schedules for large filers are described in notes, not calculated.
- Trailing nexus rules are not loaded. The app flags the situation for review.
- There is no live feed of law changes. An administrator adds each change.
- Alerts are shown in the app only. QuickBooks import is not built.

## Limits of the local rate files

| States | Look-up | Dates covered | Limits |
| --- | --- | --- | --- |
| AR, GA, IA, KS, MN, NE, NV, NC, ND, OH, OK, SD, TN, UT, VT, WA, WV, WI, WY | ZIP or ZIP+4 | From January 1, 2023 | Many ZIPs cover several rates. Without the ZIP+4 the app shows the range. Some states publish rate files only when a rate changes, so a file can be more than a year old |
| Texas | City | From October 1, 2026 | Special districts inside a city can differ. Two listed places whose parts do not add up to the state's own total are marked UNVERIFIED |
| California | City or county | From October 1, 2026 | Use the county for places that are not listed |
| Illinois | City, with county where a city spans two | The rate in force and the one before it | Business districts can add more. The rate shown is the one outside them |
| New York | County, or one of the listed cities | From March 1, 2025 | This is the state's latest list |
| Florida | County | From January 1, 2026 | |

The Utah and Nevada county rates are shown after taking out the part already in the app's statewide rate.

## Dated changes already in the library

- California and Colorado: software rules change on January 1, 2027.
- Illinois (January 1, 2026) and Kentucky (August 1, 2026) dropped the 200-transaction test.
- North Carolina: 60 days to register, from July 2, 2026.
- Pennsylvania: local tax follows the delivery address, enforced from October 1, 2026.
- Nevada: returns are due on the 20th, from 2026.
- South Dakota: 4.2% until June 30, 2027, then 4.5%.
