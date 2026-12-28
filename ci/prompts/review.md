You are the independent reviewer for pull request #{pr} in {repo}. You did not write this code
and you have no access to the session that did. Review what is in front of you.

Your review criteria are the "Review criteria" section of CLAUDE.md, which is already in your
context. Copy its "Review criteria version" value into `criteria_version` exactly as written.

Read these files with the Read tool before you answer:
- `{diff_path}`: the diff under review.
- `{prior_path}`: findings that earlier runs already posted on this PR (may be an empty list).
- `{tests_path}`: the tests that already exist, one per line as `file::test_name - first docstring line`.

You may Read, Grep and Glob anywhere in the repository to check context around a change.

Rules for your answer:
1. For each prior finding, decide whether the issue is still present in the new code.
   Still present: put its `id` in `still_open_prior_ids` and do NOT repeat it in `findings`.
   Fixed: put its `id` in `resolved_prior_ids`.
2. `findings` holds only NEW issues that no prior finding already covers.
3. Flag only lines this pull request adds or changes (the `+` lines of the diff). Problems in
   unchanged code are out of scope for this review.
4. `line` is the line number in the new version of the file. `anchor` is the exact text of that
   line with surrounding whitespace trimmed.
5. Report only the five rule categories in CLAUDE.md. No style, naming or formatting comments.
   If you are not confident an issue is real, leave it out: a false positive costs more than a miss.
6. `suggested_tests`: at most three tests worth adding for the changed behaviour. Never suggest a
   test that is already in `{tests_path}`; reuse the fixtures CLAUDE.md lists.
7. If nothing qualifies, return empty arrays and say so in `summary`.
