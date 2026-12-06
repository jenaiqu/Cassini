# Recording and reviewing knowledge

Start with `python -m cassini knowledge --help`. Commands below use the project `atlas`. Place `--project atlas` before the action. Omitting it selects the global Knowledge Web namespace. Each record defaults to private. Use `reference` for material the configured inference provider may see, or `shareable` for material also eligible for explicit export.

## Acquisition decisions

| Input | Initial result |
| --- | --- |
| Explicit memory, preference, decision or question supplied by the owner | Accepted immediately under the local acquisition policy unless the source requires review. |
| Automatic input | Disabled per project on a fresh installation. After `auto on`, a preference with a user source or an observation with an observation source can be accepted automatically. Other categories require review. |
| Fact, model inference, candidate procedure, document, experiment or completed interaction | Pending review. The owner may reject it, retain it as a qualified record, or supply evidence in a separate validation. |
| Protected credential patterns, configured secret values, excessive input or unsupported fields | The operation fails. The source and proposals from an invalid batch roll back together. |

An authorized caller supplies the category and, where applicable, the source. Ordinary chat does not invoke an automatic learning producer. `auto off` disables future automatic acquisition in that project. It preserves previously recorded receipts and review decisions. The scope and content fingerprint make repeated equivalent submissions idempotent.

```sh
python -m cassini knowledge --project atlas acquire preference "Use metric units"
python -m cassini knowledge --project atlas create source "Test card, run 3" --data '{"type":"experiment"}'
python -m cassini knowledge --project atlas acquire fact "The gauge reads 12 mm" --source SOURCE_ID
python -m cassini knowledge --project atlas pending
python -m cassini knowledge --project atlas review PROPOSAL_ID approve --reason "Retain the reported reading"
python -m cassini knowledge --project atlas provenance ENTITY_ID
```

Uppercase identifiers above stand for IDs printed by the preceding commands. A review receipt records the decision and the new entity, when applicable. Approval of a fact records an observation or inference. Validation separately requires an explicit reason, a current assertion revision and evidence with a current, adequately disclosed source. Unknown, model and interaction sources cannot independently validate an assertion. Unresolved competing claims block validated and demonstrated status. Demonstrated status also requires an experimental source, a successful outcome and recorded conditions. The owner evaluates the evidence and its applicability.

## Structured input and job recovery

`knowledge process --reference "test card"` reads this UTF-8 JSON object from standard input. Save the object to a file and redirect it to the command, or supply it directly through the calling program.

```json
{"version":1,"candidates":[{"category":"fact","text":"The gauge reads 12 mm."}]}
```

The parser accepts 1–16 candidates and at most 32 KiB. Keys must be unique. Each candidate has a category, text and optional type-specific data. The system stamps its own source, provenance and fingerprint. Repeated candidates return one proposal ID. The queue holds up to 2,048 pending proposals across the installation. Review or reject existing proposals to free capacity. A source, outcome or target revision change causes a stale approval to fail and leaves the proposal pending for inspection.

`knowledge learn-turn CONVERSATION_ID TURN_ID` processes a completed reply containing that schema within the most recent 100 turns of the selected conversation. Both structured paths use zero provider calls. For unstructured input, `knowledge extract --request-id ID --reference "test card"` explicitly invokes the configured free extraction role. The CLI reads up to 4 KiB of source text from standard input. Use a fresh 32-character lowercase hexadecimal ID per distinct job. `knowledge job ID` reports the state, proposal IDs and ledger error count in the same project.

The job commits a started receipt before calling the gateway. Success commits proposals and results atomically. Replaying a completed request with identical input returns its receipt. A failed or interrupted ID blocks redispatch. A started receipt after a crash means provider completion is unknown. Inspect the job and ledger before deciding whether to submit again with a new ID. Ordinary conversation retries retain the M2 behavior.

## Procedures, conflicts and revisions

A procedural proposal must include objective, preconditions, inputs, ordered steps, outputs, constraints and limitations. `outcome` records success or failure, conditions, lesson, optional cause and the source. Pass that outcome ID to `acquire procedure --outcome ID` along with the text and structured fields. Approval retains a derivation edge. Procedural validation requires a successful outcome. A later failure can support a proposed revision using `--target ID --rev N`. Applying the correction preserves earlier steps and validation history. Recorded steps grant no permission to execute them.

Use `reason evidence ID`, `reason conflicts ID` and `reason gaps ID` to inspect recorded evidence or uncertainty. A question can represent a missing project prerequisite and can be linked with `depends_on`. Use `link A contradicts B --candidate` for a possible disagreement. `resolve EDGE_ID --reason TEXT` records the owner's resolution. `history ID`, `validations ID` and `edge-history ID --rev N` expose the original snapshots and reasons.

`similar ID` lists current same-kind lexical matches within the project. Operators can record a candidate `related_to` link for later review. `consolidate KEEP RETIRE --keep-revision N --retire-revision M` previews compatibility and exact content equality. After review, `--apply --reason TEXT` retires the redundant record, keeping both histories. Revision checks reject a stale preview. Similar words alone never apply a merge.
