# Test 16: Completed order deletion semantics

Status: completed
Profile impact: none; deletes only the eIM API order record

## Objective

Verify the documented cleanup lifecycle on one disposable, completed read-only
PSMO order after its full response has been archived locally.

## Procedure

1. Confirm the selected order is `done`.
2. Archive its complete lookup response outside the repository.
3. Delete it and expect `status=deleted`.
4. Look it up and expect HTTP 200 with `status=absent`.
5. Delete it again and expect `status=absent`.

Use `tools/onomondo_completed_order_cleanup.py`, whose explicit confirmation
token and terminal-state check prevent accidental deletion of queued work.

## Evidence

Executed on 2026-10-08 against the completed Test 14 tag-list order:

```text
Facility: psmo
Resource ID: 01a11b58-c678-7df8-99a7-3f0cb8f294d8
Precondition: status=done
Archive: written outside the repository before DELETE
First DELETE: deleted
Following lookup: HTTP 200, status=absent
Second DELETE: absent
```

## Result

Passed. Deleting a completed order removes only its API record. The operation
was already terminal, no new device work appeared, and the profile was not
modified.
