# Spec Delta

## ADDED Requirements

### Requirement: Actor ids fold diacritics before slugifying
The system SHALL derive IR actor ids from role names by folding diacritics to their ASCII equivalents before replacing non-id characters, so an accented role name yields a readable whole-word id with no placeholder underscore; lane headers derived from those ids therefore read as words rather than fragments.

#### Scenario: Accented role name produces a readable actor id
- **WHEN** the role name "Dirección de Siniestros" is derived into an IR actor id
- **THEN** the id is "direccion_de_siniestros" (the accented character folds to its ASCII letter, leaving no "_" placeholder)