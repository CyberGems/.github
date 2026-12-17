# Git workflow for CyberGems repositories

This is the public counterpart of the Git workflow section kept in each private
`AGENTS.md`. It applies to every repository in the suite, including repositories
whose default branch is not yet protected. For release steps, see
[RELEASE_PROCESS.md](RELEASE_PROCESS.md).

## Short version

- Never push directly to `main` or `master`, even when the identity has admin rights. The single exception is a GitHub wiki repository (see below).
- Make one atomic commit per completed task, scoped to that task only.
- Push a scoped branch and open a pull request.
- Wait for every required status check to pass before merging.
- If the default branch moves while the PR is open, update the branch and wait for the checks again.
- Merge the PR yourself with `gh pr merge` once the checks pass.
- Never propose disabling branch protection or force-pushing to make a push succeed.
- If a check fails, fix the root cause in the branch instead of bypassing the check.

## Branch and PR flow

1. Run `git fetch` and compare with upstream before the first write of a session.
2. Create a branch that describes the task. Do not commit to the default branch.
3. Verify the change with the cheapest check that truly covers it: build or typecheck for code, a careful read for text-only changes.
4. Stage the exact files the task touched. Never use `git add .`, `git add -A` or `git commit -a`.
5. Commit with an English message that says what changed and why. Do not add AI signatures, footers or co-authored-by lines.
6. Push the branch and open a PR.
7. Wait for all required status checks to pass.
8. If the base branch advanced, fetch it, update the branch and wait for the checks again.
9. Merge with `gh pr merge --merge` once everything passes. No separate approval is currently required.
10. Report the PR, the commit and any remaining foreign work in progress.

## Required checks

The exact required contexts live in each repository's branch protection settings.
Query them when in doubt:

```bash
gh api repos/CyberGems/<repo>/branches/<branch>/protection/required_status_checks \
  --jq '.contexts[]'
```

Common required checks across the suite are:

- `readme-sync / README.md and README.es.md`
- `smoke`
- `shortcut-check / Announced shortcuts have handlers`
- `tray-tooltip / Tray tooltip format`
- `format-check` in CyberPaste
- `installer-languages` in CyberSnap

Do not add a check as required while it is failing. Fix the failure first, then
add the check. This matters when a repository is mid-refactor.

## Protected branches

The following public repositories protect their default branch with admin
enforcement, a required PR, zero approving reviews and up-to-date branches before
merge: CyberPaste, CyberSnap, CyberTray, CyberFeeds, CyberLauncher, CyberNotes,
CyberClock (`master`), CyberFiles, CyberManager, CyberWall (`master`) and
CyberViewer.

CyberGo, CyberTrade and `_Website` follow the same branch and PR workflow by
convention even though their default branch is not configured the same way.

## Website CMS exception

The Decap CMS for `_Website` commits directly to remote `main`. Run the CMS sync
check before creating a branch, before opening the PR and again before merging.
If the remote moved, bring those commits in with `git pull --ff-only`. Never
force-push: a rejected normal push is the safety net, not an error to work around.

## Concurrent work

Uncommitted work from another agent is expected. It is not a reason to skip
publishing, but it is a reason to be precise:

- Treat changes you did not create as intentional and leave them alone.
- Read and show any difference before overwriting a file another agent touched.
- Stop and ask if a foreign file appears in the staged set or local and origin have diverged.
- Do not stash, reset, clean or switch worktrees to make room for another agent.

## GitHub wiki repositories

A GitHub wiki is a separate git repository (`<App>.wiki`) that does not accept
pull requests. `gh pr create` fails there, there are no status checks to watch
and no PR to merge, so the branch/PR/merge rules above do not apply. Do not try
to open a wiki PR or wait for wiki checks.

Publish from the local wiki checkout with a linear fast-forward on `master`:

1. Confirm `git status -sb` is clean and run `git fetch origin`.
2. Make one atomic commit on a local scoped branch, for example
   `docs/sync-<topic>`, with an English message. Keep the English and Spanish
   pages in sync in the same commit.
3. Fast-forward and push: `git checkout master && git fetch origin -q && git merge --ff-only docs/sync-<topic> && git push origin master`.
   Use `--ff-only` so a moved remote stops the publish instead of rebasing or force-pushing.
4. Delete the local branch after the push. Do not push the scoped branch to the
   wiki remote; wiki history stays linear on `master`.
5. Verify with `git status -sb` and `git log origin/master -1`, then report the
   commit and the pages changed, not a PR number.

This is the only case where pushing `master` directly is correct. App repos,
`_Website` and support repos keep the normal PR flow.

## Release work

Commit release changes to a branch and merge the PR before tagging. Push only the
new tag with `git push origin vX.Y.Z`. Never force-push a tag or use
`git push --tags`, which would re-publish historical tags. See
[RELEASE_PROCESS.md](RELEASE_PROCESS.md) for the full release procedure.
