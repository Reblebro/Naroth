# Suite gate mobile-skip specification

This is the required skip-report behavior for Worker 6. It applies to the suite gate without editing `work/suite-doctor`.

## Definitions

- **Reported skip count**: the skip number stated by the report's summary or status line, such as `OK (skipped=1)` or `Summary: ... skipped=1`.
- **Named skip line**: a unittest skip line in the report body, such as `test_acceptance_skip (test_acceptance.AcceptanceTests.test_acceptance_skip) ... skipped 'conditional mobile skip'`.
- **Allowed skips**: the skip names configured for that suite. For the mobile suite, `allowed_skips=None` means the allowed set is empty. A mobile skip is never allowed by default.

## Required rules

1. **Reject a skip count with no matching name.** If the reported skip count is greater than the number of named skip lines, the gate must fail with a skip reason.
2. **Reject a named skip line with no matching count.** If the number of named skip lines is greater than the reported skip count, the gate must fail with a skip reason.
3. **Reject a count/name mismatch of any size.** A pass requires the reported skip count to equal the number of named skip lines.
4. **Reject unallowed skips.** Every named skip line must be in `allowed_skips`. When `allowed_skips` is `None` (including the mobile suite), no skip is allowed.
5. **Pass only when every skip is named and either allowed or zero.** Zero skips require zero named skip lines. A skip above zero requires every skipped test to be named, every name to be allowed, and all counts to match.
6. **Mobile requirement.** A mobile report with a named skip line, `OK (skipped=1)`, and `allowed_skips=None` must fail. The gate must exit non-zero, set `outside_suites.status` and `outside_suites.mobile.status` to `fail`, include `outside_suites` in `overall.steps_failed`, and state a skip error for the mobile suite.

## Worker 6 test table

`None` in the allowed column means `allowed_skips=None` (empty allowed set for mobile).

| # | Report / suite | Reported skip line | Named skip lines | Allowed skips | Expected | Reason |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | Mobile | `OK` (count 0) | 0 | `None` | **ACCEPT** | Zero skips and zero names match. |
| 2 | Mobile | `OK (skipped=1)` | 1 | `None` | **REJECT** | Named mobile skip is not allowed; count 1 does not get an exemption. |
| 3 | Mobile | `OK (skipped=1)` | 0 | `None` | **REJECT** | Reported count 1 has no named skip line. |
| 4 | Mobile | `OK` (count 0) | 1 | `None` | **REJECT** | Named skip line count 1 does not match reported count 0. |
| 5 | Mobile | `OK (skipped=2)` | 1 | `None` | **REJECT** | Reported count 2 does not match 1 named line; skip is also unallowed. |
| 6 | Mobile | `OK (skipped=2)` | 2 | `None` | **REJECT** | All skips are named, but `allowed_skips=None` allows no skips. |
| 7 | Mobile | `OK (skipped=1)` | 1 | `{"test_acceptance_skip"}` | **ACCEPT** | One named skip matches count 1 and is allowed. |
| 8 | Mobile | `OK (skipped=2)` | 2 | both named tests | **ACCEPT** | Every skip is named and allowed, and count 2 matches. |
| 9 | Mobile | `OK (skipped=1)` | 2 | first named test only | **REJECT** | 2 named lines do not match count 1; second test is not allowed. |
| 10 | Mobile | `OK (skipped=1)` | 0 | `{"test_acceptance_skip"}` | **REJECT** | Count 1 has no named line, even though a name is allowed. |
| 11 | Naroth suite | `OK (skipped=1)` | 0 | configured allowed set | **REJECT** | Unaccounted skip count with no named line. |
| 12 | Naroth suite | `OK (skipped=0)` | 0 | configured allowed set | **ACCEPT** | Zero skips and zero names match. |

Worker 6 should assert the gate outcome (accept or reject) and the reason wording for the reject rows. A clean mobile control with `OK`, zero skips, and zero names must remain accepted.
