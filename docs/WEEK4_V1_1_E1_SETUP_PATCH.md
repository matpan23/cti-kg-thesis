# v1.1 E1 setup patch

This patch is applied **before any v1.1 human annotation starts**.

It does not change the final IAA labels. Final entity/relation decisions remain:

- PRESENT
- ABSENT

It adds the technical draft state:

- UNREVIEWED

so package templates can contain the full frozen candidate universe without pre-filling a human decision.

`UNREVIEWED` is never included in Cohen's kappa and is forbidden once the corresponding review is marked complete.

The patch also adds:

- `src/week4_build_entity_e1_packages_v1_1.py`
- `src/week4_validate_entity_e1_v1_1.py`

No v1 diagnostic annotation is modified.
