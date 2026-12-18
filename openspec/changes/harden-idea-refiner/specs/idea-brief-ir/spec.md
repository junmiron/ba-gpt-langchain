# Spec Delta

## ADDED Requirements

### Requirement: Clipped text carries a mark outside the text

When free text is clipped to the IR length cap, the record SHALL carry a clip mark outside the bounded text: a typed flag plus the original length on the claim, the same mark on the hypothesis, and the same mark on the title. For user-authored text the full text stays retrievable from the transcript through the source turns; model-authored text is bounded by the mark plus the original length. The session records how many texts were clipped. Truncation is never silent.

#### Scenario: A clipped claim carries its mark

- **WHEN** a claim text exceeds the length cap and is clipped
- **THEN** the claim carries the typed clip flag with the original length, and the stored text is within the cap

#### Scenario: A clipped hypothesis carries its mark

- **WHEN** the hypothesis exceeds the length cap and is clipped
- **THEN** the hypothesis carries the typed clip flag with the original length

#### Scenario: A clipped title carries its mark

- **WHEN** the title exceeds the length cap and is clipped
- **THEN** the title carries the typed clip flag with the original length

#### Scenario: The mark survives a wire round-trip

- **WHEN** a marked record is converted to the wire schema and back
- **THEN** the clip flag and original length survive identically

#### Scenario: The clip count is recorded

- **WHEN** texts were clipped during the session
- **THEN** the number of clipped texts is recorded as a metric in the rendered brief document, derived from the clip marks

#### Scenario: A brief without clip marks still loads

- **WHEN** a brief written before clip marks existed is loaded
- **THEN** it loads with the clip flag false, no original length, and the readiness marker and hypothesis baseline unset

### Requirement: A clipped confirmed claim routes to the verify list

A clipped confirmed claim SHALL NOT mint a confirmed ledger row; it joins the verify subjects instead.

#### Scenario: A clipped confirmed claim produces no confirmed row and appears as a verify subject

- **WHEN** a confirmed claim was clipped to the text cap
- **THEN** no confirmed ledger row is minted for it, and it appears among the verify subjects