# What the rule library holds and still lacks

Checked on December 22, 2026. "Confirmed" means the value was read on a government page that day by an AI research tool. A person has not checked it. A professional should open each source and use **Sign off** in the rule library.

| Rules in force | Confirmed | Secondary source | UNVERIFIED |
| --- | --- | --- | --- |
| Economic nexus | 45 | 2 (DC, WY) | 0 |
| Physical nexus | 2 | 468 | 0 |
| State rates | 4 | 47 | 0 |
| Sourcing | 1 | 46 | 0 |
| Taxability | 0 | 587 | 280 |
| Filing schedules | 4 | 43 | 0 |
| Penalties and interest | 0 | 46 | 1 |
| Tax authorities and links | 46 | 0 | 5 (DC and the four states with no sales tax) |

Within confirmed economic nexus rules, single parts such as marketplace treatment or the start date may still rest on a secondary source. Those parts are marked, and they send a state to review when they would change the answer.

## Gaps

- **Local rates are not loaded**, apart from four sample rows (Dallas city and transit, Philadelphia, Allegheny County). Every other address with local tax shows the state rate with a warning. Load the state files in the rule library by CSV.
- Physical nexus uses general constitutional principles. State exceptions, such as trade show days, are loaded for Connecticut and Georgia only.
- Service taxability is the weakest area: 280 entries are placeholders.
- Annual due dates are missing where no source gave one. State holidays are not included.
- Prepayments and accelerated schedules for large filers are described in notes, not calculated.
- Trailing nexus rules are not loaded. The app flags the situation for review.
- There is no live feed of law changes. An administrator adds each change.
- Alerts are shown in the app only. QuickBooks import is not built.

## Dated changes already in the library

- California and Colorado: software rules change on January 1, 2027.
- Illinois (January 1, 2026) and Kentucky (August 1, 2026) dropped the 200-transaction test.
- North Carolina: 60 days to register, from July 2, 2026.
- Pennsylvania: local tax follows the delivery address, enforced from October 1, 2026.
- Nevada: returns are due on the 20th, from 2026.
- South Dakota: 4.2% until June 30, 2027, then 4.5%.
