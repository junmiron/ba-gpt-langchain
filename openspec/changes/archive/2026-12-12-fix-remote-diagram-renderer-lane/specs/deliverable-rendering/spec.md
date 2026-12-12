## ADDED Requirements

### Requirement: Renderer selection by diagram kind

The system SHALL render each diagram through an ordered chain of renderers selected by diagram kind. The default chain for
Mermaid diagrams SHALL contain only the local `mmdc` renderer. When a remote renderer is configured, the chain SHALL try the
remote renderer first and `mmdc` second.

#### Scenario: Default configuration uses mmdc only

- **WHEN** no remote renderer is configured
- **THEN** every Mermaid diagram is rendered by `mmdc`
- **AND** the resulting SVG is byte-identical to the output produced before this change

#### Scenario: Remote configured, remote result accepted

- **WHEN** a remote renderer is configured and returns an SVG that passes the acceptance checks
- **THEN** that SVG is used
- **AND** `mmdc` is not invoked for that diagram

### Requirement: Fall-through on rejected or missing output

The system SHALL treat a renderer result that fails the acceptance checks the same as a renderer that returned nothing, and
SHALL try the next renderer in the chain. A renderer that is unreachable, times out or raises an error SHALL NOT cause the run
to fail while another renderer in the chain can still produce an accepted SVG.

#### Scenario: Remote returns an invalid SVG

- **WHEN** the remote renderer returns an SVG containing `<foreignObject>` labels
- **THEN** that SVG is rejected
- **AND** `mmdc` renders the diagram
- **AND** the rejection and its reason are recorded

#### Scenario: Remote is unreachable

- **WHEN** the remote renderer times out or is unreachable
- **THEN** `mmdc` renders the diagram
- **AND** the run does not fail

#### Scenario: Every renderer fails

- **WHEN** no renderer in the chain produces an accepted SVG
- **THEN** the diagram follows the same failure path as a diagram that produced no SVG before this change

### Requirement: Producer-independent figure normalisation

The system SHALL apply the same root-geometry normalisation and per-diagram element-id prefixing to every accepted SVG,
regardless of which renderer produced it, before the SVG is embedded in a deliverable.

#### Scenario: Remote SVG with default element ids

- **WHEN** an accepted SVG from a renderer that cannot set a root id contains generic ids such as `node1`
- **THEN** its element ids are prefixed with a per-diagram slug
- **AND** two such diagrams inlined in one document do not share any id

#### Scenario: Normalisation of an already-normalised SVG

- **WHEN** the normalisation step is applied to an `mmdc` SVG that already satisfies it
- **THEN** the SVG is unchanged
