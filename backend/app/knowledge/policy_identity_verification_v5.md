---
doc_id: POL-IDV-005
title: Customer Identity Verification and Disclosure Standard
doc_type: policy
authority: 1
effective_date: 2026-05-01
jurisdiction: US-ALL
owner: Trust and Privacy Office
---

# Customer Identity Verification and Disclosure Standard (v5)

## 1. Verification levels
| Level | Evidence | What may be disclosed |
|---|---|---|
| L0 — unverified | none | General product, pricing and policy information only. No account-specific data. |
| L1 — basic | account number or registered phone, plus service ZIP code | Service status, open case status, appointment windows, plan name. |
| L2 — full | L1 plus last four digits of the payment method on file or a one-time passcode | Balance, invoice detail, payment history, personal details, any account write action. |

## 2. Prohibited disclosures
Full payment card numbers, full Social Security numbers, and stored one-time passcodes are never disclosed at any verification level. Account data must never be disclosed to a caller who fails verification, including partial confirmation of whether an account exists.

## 3. Authorized users
Only the account holder and users listed as authorized on the account may receive L2 disclosures. A spouse, family member or roommate not listed on the account is treated as L0 regardless of the information they can supply.

## 4. Logging
Every verification attempt, outcome and subsequent disclosure must be written to the servicing audit log with the verification level in force at the time of disclosure.
