# Company exposure review, protocol 1

## Frozen pilot

Use the Cartesian product of the ten issuers and four cards in [universe.json](universe.json).
There are 40 decisions, including unlikely pairs. Use the CIK to identify the issuer.
Read the ledger at the pinned commit. Use only documents publicly available by the end
of December 15, 2026 (US Eastern). Preserve later revisions as separate observations.

This is a development sample. Existing mappings and examples involving Apple and
NVIDIA were known when selecting it. Do not describe these 40 pairs as a blind test.
Reserve the ten other symbols in the manifest. Freeze a separate second-round protocol
after resolving pilot disagreements and before reading the reserved companies.

## Decision for each pair

Classify the specific event on the card. A mention of the general theme does not
establish the link. Record the strongest defensible grade, in the order below.

| Grade | Evidence required | Interpretation |
| --- | --- | --- |
| A | A dated filing or official action identifies the issuer as a party to this event or confirms that it experienced this event. | Company event |
| B | An official document establishes the event's scope and a separate issuer-specific primary document establishes a matching business activity, product, jurisdiction and period as applicable. Explain the link and the uncertainty. | Documented business exposure |
| C | A documented industry or market channel exists, with no company-specific evidence sufficient for A or B. Identify the channel. | Context only |
| D | The reviewed documents do not support a link, refer to a different matter or leave the scope unclear. State what is missing. | Unconfirmed |

A and B are candidates for company alerts. Keep C separate and optional. D does not
mean safe. A missing document, failed retrieval or unresolved conflict must be
marked pending and excluded from approval. Never turn a grade into an estimate of
loss, a change in risk state or an instruction to trade.

## Card-specific tests

- **AI chip export rules.** Check the product, transaction, destination or end user,
  and applicable version of the rule. An earlier restriction, hiring language or the
  word "export" alone cannot establish B.
- **AI infrastructure financing.** Check the issuer's role in financing or funding AI
  infrastructure or a documented dependency on that funding. Distinguish borrowing,
  leases and commitments from general capital spending. Do not infer a cause for a
  stock price change.
- **Excess capacity tariffs.** Match the proposal to a covered origin and goods or
  documented import activity. Distinguish proposed measures from effective duties.
  Historical tariff expense alone does not establish exposure to this proposal.
- **NVIDIA investigation and leadership.** Require identification of the issuer or
  documented involvement in the specific inquiry, reporting delay or leadership
  events. Common ownership, supply relationships and industry membership alone
  do not establish participation.

## Evidence and review

1. Read the dated event and original official document. Check issuer filings including
   amendments, interim disclosures and superseding information. Record the document
   date, primary URL, section or other locator and a short factual paraphrase. Keep
   the issuer's statements distinct from AFMX's inference. Do not copy whole filings.
2. For each pair record the symbol, event ID, grade, source references, reason,
   counterevidence or limitation, review date and a concrete trigger for reassessment.
   A reference to an industry or theme in a search result is only a lead.
3. Preserve proposals independently. A second reviewer should work from this protocol,
   the manifest and original sources without seeing the candidate grades. Record a
   decision for every pair, including uncertain pairs. Keep discrepancies pending
   until adjudicated with evidence. Never use the proposal itself as the answer key.
4. Recheck upon amended filings, changes in scope, corporate reorganizations and card
   resolution. Keep prior dated judgments. A new mapping alone does not trigger mail.
   No proposal in this pilot authorizes publication or delivery.

## Scoring and release gates

Use one observation per issuer and card. Report the full A/B/C/D confusion table
and the A/B versus C/D split against independently reviewed labels. Count an
unconfirmed prediction as a miss when the reviewed link is positive. Report missing
or disputed reference labels separately. No final score until all 40 are adjudicated.

- Precision = TP / (TP + FP). Recall = TP / (TP + FN).
- Show counts and denominators. Use "undefined" for an empty denominator.
- Report reviewed pairs / 40, issuers with at least one A/B / 10 and source-backed
  A/B pairs / all A/B separately. No quota for new links.
- Pilot target: precision at least 90%. Launch target: at least 95% on an independent
  evaluation. Both require 100% primary evidence for positives, zero material factual
  errors and documented review of every false positive and false negative.
- A wrong issuer, a wrong event, treating a proposal as effective or claiming an
  actual impact without evidence is material. Aggregate scores cannot override a
  disputed decision. Small samples alone cannot establish launch readiness.
- Report recall alongside precision and compare both with the existing named-ticker
  mapping on the same pairs. Explain any loss in recall before expansion.
