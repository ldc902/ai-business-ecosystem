# Opportunity 002 — Da Nang workflow niche screen

**Research checkpoint:** 28 November 2026  
**Status:** desk research only; no customer discovery, no validated demand, no product commitment.

## Executive decision

Do not build a generic “AI automation for SMEs” platform. The available evidence suggests that Vietnamese SMEs already have a crowded mix of CRM, accounting, ERP, POS, Zalo, spreadsheet and automation providers. A small entrant needs to solve one narrow operational problem and demonstrate a measurable outcome while fitting the tools a business already uses.

The lowest-risk first workflow to test is:

> **Inbound enquiry → structured owner queue → follow-up reminder → human-confirmed outcome**

This is a candidate workflow, not a proven Da Nang pain point. Start with a manual CSV/export or synthetic workflow. Do not assume direct access to Zalo, Facebook, OTA, email or CRM APIs. Do not automate customer replies, booking confirmation, payment, refunds or any other consequential action.

## Evidence and interpretation

### 1. Vietnamese SMEs have meaningful digital activity — but the market is not empty

CPA Australia's 2025–2026 Vietnam small-business survey reports:
- 83% of surveyed Vietnamese small businesses generated more than 10% of revenue from online sales in 2025.
- 86% received more than 10% of sales through digital payment platforms.
- 42% identified CRM as their largest technology investment, up from 30% in 2024.
- 52% sought advice from IT consultants or specialists.

These figures are directional survey evidence. They do not establish that businesses lack an enquiry queue, have missed follow-ups, or would buy a separate assurance service.

Source: https://www.cpaaustralia.com.au/-/media/project/cpa/corporate/documents/tools-and-resources/business-management/small-business-survey/2025-2026-market-summaries/vietnam---full-summary.pdf

### 2. There is a plausible follow-up management problem, but the strongest local evidence needs validation

Sonix published a 2026 survey of 200 Vietnamese SMBs, reporting 67% primarily using Excel as CRM, 78% not knowing their deal close rate, and 45% reporting at least one major deal lost due to missed follow-up in the preceding six months.

This is potentially relevant to an enquiry-to-follow-up workflow. However, the public page does not provide enough sampling detail to treat these percentages as representative of all Vietnamese SMEs. Sonix is also a CRM consultancy, so its commercial position should be considered. Treat the findings as a lead for discovery, not a market-size estimate.

Source: https://sonix.vn/en/insights/report-vietnamese-smbs-crm-the-state-sales-management/

### 3. Da Nang has active SME digital-transformation programmes and incumbent suppliers

A Da Nang government portal report describes city support for SME digital transformation and says 18 technology companies registered to offer services including ERP, CRM, HRM, accounting, AI, cybersecurity, e-commerce and tourism-related systems. A separate local government notice in August 2026 lists 21 digital technology businesses participating in support programmes and mentions trial or discounted access to existing platforms.

This is a competitive warning as much as a market signal: the project cannot assume that generic automation is underserved. Existing suppliers, subsidized offers and platform trials may satisfy many needs.

Sources:
- https://cttdt.danangportal.gov.vn/en/web/dng/w/da-nang-ho-tro-doanh-nghiep-nho-va-vua-chuyen-doi-so
- https://dailoc.danang.gov.vn/chi-tiet-tin/group/114/nid/4501/default

### 4. Tourism is locally relevant, but do not overfit the first product to it

A 2026 study of 200 small and medium tourism businesses in Da Nang reports that many are at a basic stage of digital adoption, with activity concentrated in digital communications, online travel agencies, management software and customer interaction; strategic data management and more advanced technology remain less developed.

This supports tourism as a segment worth examining. It does not show that booking enquiries are being lost or that a new tool is wanted. OTA and property-management systems may already handle parts of the workflow.

Source: https://tapchiktcatbd.vn/uploads/files/20260420092357_FF8E3J_tap-chi-vien-kinh-te-2026-so-12-t2kcs.pdf

### 5. Automation providers already describe the same use cases

Vietnam-focused service providers publicly market lead capture, CRM, follow-up reminders, customer care, Zalo integrations and workflow automation. That means “we connect Zalo and spreadsheets” is not a defensible differentiator by itself.

Examples:
- https://www.opercel.com/en/use-cases
- https://silkwires.com/en/blog/automating-an-sme-in-vietnam-where-to-start

The potentially differentiated angle is narrower: **reliability assurance for one small workflow** — duplicate prevention, visible failures, human approval, exception handling, and an auditable handoff — rather than another general-purpose automation builder. This is a positioning hypothesis only.

## Candidate workflow comparison

| Candidate | Potential measurable loss | Data sensitivity / consequence | Existing alternatives | Decision |
|---|---|---|---|---|
| Enquiry → owner queue → follow-up | Unanswered or late enquiries; owner cannot see next action | Low to moderate if only business contact metadata is used; customer data still requires consent and minimization | CRM, Excel, inbox rules, Zalo/Meta tools, agencies | **Test first** with synthetic data and a manual export |
| Tourism booking enquiry → staff handoff | Delayed response, missed handoff, unclear booking status | Moderate; avoid passport, payment and guest identity data | OTA inboxes, PMS, channel managers, booking software | Keep as a segment-specific discovery hypothesis |
| Invoice/payment reconciliation | Manual re-entry, mismatched amounts, late reminders | High financial and personal-data sensitivity | Accounting software, banks, MISA, ERP | Do not select for the first pilot |

## What the first workflow must prove

A useful experiment should measure a baseline and a proposed workflow against the same synthetic or properly consented, minimized sample:

1. Time from enquiry receipt to an assigned owner.
2. Percentage of enquiries with an explicit next action.
3. Duplicate event rate and duplicate task prevention.
4. Missed or overdue follow-up count.
5. Human correction and exception rate.
6. Minutes of operator work per enquiry.
7. Cost per correctly handled enquiry.

Do not claim revenue uplift from response-time improvements unless actual downstream outcomes are independently measured.

## Competitive and commercial guardrails

- First compare against a spreadsheet, the existing inbox, the customer's current CRM and any subsidized local platform.
- If a standard CRM workflow solves the problem at lower cost and burden, recommend that instead of building.
- No custom integration until the exact customer-owned system and its supported export/API are confirmed.
- No free-text customer messages in the first prototype; use synthetic event codes.
- No outbound messages, booking changes, payments, refunds or customer account access.
- Do not collect credentials, OTPs, buyer details, passport data or payment information.
- Do not purchase hosting, API credits or subscriptions for this experiment.
- No customer contact or invitation is sent by this research task.

## Next decision gate

Before any customer-facing build:
- Define one segment and one workflow in plain language.
- Obtain at least three independent workflow walkthroughs from relevant operators, if and when an authorized human chooses to arrange them.
- Confirm that at least two operators independently describe the same recurring failure and can quantify its frequency or cost.
- Verify that the proposed workflow is not already adequately handled by their current CRM, OTA, inbox or spreadsheet.
- Obtain explicit authorization and consent before handling any real operational export.
- If these conditions are not met, stop or change the hypothesis; do not respond by adding more agent infrastructure.

## Conclusion

The project should proceed with a **narrow, offline reliability demonstrator**, not a generic automation SaaS. Enquiry-to-owner-queue is the safest first workflow to test because its inputs and outcomes can be represented with synthetic codes and measured without handling money or making customer-facing decisions. The Da Nang tourism segment remains an option, not a selected beachhead. The evidence is not sufficient to claim product-market fit, paid willingness to pay, or a defensible market gap.
