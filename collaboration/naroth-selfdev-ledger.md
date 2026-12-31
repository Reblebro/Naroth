# Naroth self-development capability ledger

| Family | Shape covered | Test that proves it | Defect that first needed it | Written for this defect |
|---|---|---|---|---|
| lower-bound | A guard `n < lim` that must also exclude the lower side: `lo < n < lim` (count on either side) | `test_native_planner_lower_bound_candidate_adds_lower_bound`, `test_native_planner_lower_bound_candidate_limit_on_left` | boundary guard on a counted loop (lower bound missing) | yes |
| early-return | A small or empty input that breaks a two-statement body; prepend `if n <= 0: return ...` | `test_native_planner_early_return_small_input` | `clip` nonpositive/unit limits | yes |
| wrap-call-argument | A call whose result the examples contradict; wrap one argument with `arg + s`, `s + arg`, `str(arg)`, or `len(arg)` | `test_wrap_call_argument_appends_slash` | `path_matches` prefix boundary | yes |
| boolean-operator-rewrite | A predicate whose result the examples contradict; rewrite one boolean operator (`or`<->`and`, drop/add `not`) and try its negation | `test_boolean_operator_rewrite_range` | `in_range` using `or` instead of `and` | yes |
| conditional-negation | A function returning `x` that must return `-x` for negative input; prepend `if x < 0: return -x` (also `x > 0` and `abs(x)`) | `test_conditional_negation_abs` | `abs_val` missing negative guard | yes |
