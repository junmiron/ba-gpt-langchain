# Spec Delta

## ADDED Requirements

### Requirement: Permission-matrix no-actions note localizes in Spanish sessions
A Spanish session whose permission matrix records no action SHALL render the no-actions note in neutral formal Spanish; the English note remains byte-identical. The note stays a visible gap marker — it flags that the access model was not captured — never a silent omission.

#### Scenario: es session with no recorded matrix action ships the Spanish note
- **WHEN** an es session's assembled permission matrix finds no capability or permission evidence for any role
- **THEN** the note renders in Spanish (prefixed `_TBD:`) and the gap stays visible

#### Scenario: English note is byte-identical
- **WHEN** an en session reaches the same no-actions branch
- **THEN** the note is byte-identical to the pre-routing English literal