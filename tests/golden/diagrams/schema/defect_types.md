# Seeded Defect Taxonomy (`tests/golden/diagrams/schema/defect_types.md`)

Reviewer benchmark mutations follow a closed six-type taxonomy (Spike Plan Section 4):

| Defect Type | Meaning | Example Mutation |
|---|---|---|
| `missing_branch` | A conditional split (`xor`) or rework loop required by a spec row is omitted. | Drop a `rejected -> notify` edge or omit a revision loop edge back to author. |
| `wrong_actor` | A step is placed in the wrong actor swimlane compared with the spec row. | Move `kyc_check` from `compliance` lane to `customer` lane. |
| `wrong_order` | Two causally dependent steps or a gateway and action are ordered backwards. | Reimburse claim before manager approval completes. |
| `unlabelled_outcome` | Gateway branches lack clear outcome labels needed to distinguish paths. | Replace `"Approved"` / `"Rejected"` on an `xor` split with vague `"path_a"` / `"path_b"` labels. |
| `invented_step` | A diagram task exists that has no grounding in any spec row (`step_ref: null`). | Insert an unrequested `"Customs Broker Audit"` task mid-flow. |
| `missing_step` | An in-scope `FR-` or `INT-` requirement step is absent from the diagram. | Delete tax-ID verification node required by `FR-003`. |
