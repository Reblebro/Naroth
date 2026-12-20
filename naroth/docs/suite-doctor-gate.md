# Suite doctor gate

## Skip rules

- A skip count must equal the number of named skip lines.
- A named skip fails unless `allowed_skips` explicitly names that exact skip. `allowed_skips=None` allows nothing.
- A pass requires zero skips, or every skip named and allowed. Unnamed skips and count-only skips never pass.
- A skip failure names the suite, the skip name when one exists, and the stated count against the counted count.
