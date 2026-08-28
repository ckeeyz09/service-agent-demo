---
doc_id: POL-SLA-002
title: Network Availability and Outage Credit Standard
doc_type: policy
authority: 1
effective_date: 2025-09-01
jurisdiction: US-ALL
owner: Network Operations
---

# Network Availability and Outage Credit Standard (v2)

## 1. Qualifying outage
An outage qualifies for credit when service is unavailable for four (4) or more continuous hours and the interruption is recorded against a confirmed network incident in the Network Operations incident register. Interruptions caused by customer premises equipment, customer-initiated disconnection, scheduled maintenance announced 72 hours in advance, or force majeure do not qualify.

## 2. Credit formula
Outage credit equals one thirtieth (1/30) of the monthly recurring charge for each full 24-hour period of unavailability, plus a pro-rata amount for any remaining full hour. Total outage credit in a single billing cycle is capped at fifty percent (50%) of the monthly recurring charge.

Formula: `credit = (MRC / 30) * (outage_hours / 24)`, rounded to the nearest cent, capped at `0.5 * MRC`.

## 3. Automatic application
Credits for incidents affecting more than 500 premises are applied automatically within two billing cycles without customer request. When a customer contacts before the automatic run, servicing may confirm the pending credit and its amount but must not issue a second credit for the same incident.

## 4. Business-class accounts
Accounts on Business Dedicated plans are governed by the signed service level agreement, not this standard. Route these to the Enterprise Support queue.
