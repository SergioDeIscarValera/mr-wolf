#!/usr/bin/env bash
#
# Apply this repository's GitHub configuration, idempotently: merge behaviour,
# default branch, rulesets (.github/rulesets/*.json) and labels.
#
# Rulesets, secret scanning, code scanning and private vulnerability reports
# need a public repository or a paid plan; on a private free repository those
# steps fail and everything else still applies. Run it again the day the
# repository opens.

set -uo pipefail

REPO="$(gh repo view --json nameWithOwner -q .nameWithOwner)" || exit 1
ROOT="$(git rev-parse --show-toplevel)" || exit 1
FAILED=0

attempt() {
  local what="$1" output
  shift
  if output="$("$@" 2>&1)"; then
    echo "applied: $what"
  else
    echo "FAILED:  $what: $(head -1 <<<"$output")"
    FAILED=1
  fi
}

attempt "merge commits only, merged branches deleted, auto-merge for the back-merge" \
  gh api -X PATCH "repos/$REPO" --silent -F allow_auto_merge=true \
    -F allow_merge_commit=true -F allow_squash_merge=false -F allow_rebase_merge=false \
    -F delete_branch_on_merge=true -F has_wiki=false -F has_projects=false \
    -f merge_commit_title=MERGE_MESSAGE -f merge_commit_message=PR_TITLE

attempt "workflows read by default and may open the back-merge" \
  gh api -X PUT "repos/$REPO/actions/permissions/workflow" --silent \
    -f default_workflow_permissions=read -F can_approve_pull_request_reviews=true

attempt "default branch is develop" \
  gh api -X PATCH "repos/$REPO" --silent -f default_branch=develop

attempt "workflows of a pull request from outside wait for an approval" \
  gh api -X PUT "repos/$REPO/actions/permissions/fork-pr-contributor-approval" --silent \
    -f approval_policy=all_external_contributors

existing="$(gh api "repos/$REPO/rulesets" --jq '.[] | "\(.name)\t\(.id)"' 2>/dev/null)"
for file in "$ROOT"/.github/rulesets/*.json; do
  name="$(jq -r .name "$file")"
  id="$(awk -F'\t' -v n="$name" '$1 == n {print $2}' <<<"$existing")"
  if [[ -n "$id" ]]; then
    attempt "ruleset '$name'" gh api -X PUT "repos/$REPO/rulesets/$id" --input "$file" --silent
  else
    attempt "ruleset '$name'" gh api -X POST "repos/$REPO/rulesets" --input "$file" --silent
  fi
done

attempt "Dependabot alerts" \
  gh api -X PUT "repos/$REPO/vulnerability-alerts" --silent

attempt "Dependabot opens the fix of a vulnerable dependency" \
  gh api -X PUT "repos/$REPO/automated-security-fixes" --silent

attempt "code scanned by CodeQL on every pull request" \
  gh api -X PATCH "repos/$REPO/code-scanning/default-setup" --silent -f state=configured

attempt "secret scanning, and pushes that carry a secret refused" \
  gh api -X PATCH "repos/$REPO" --silent \
    -f 'security_and_analysis[secret_scanning][status]=enabled' \
    -f 'security_and_analysis[secret_scanning_push_protection][status]=enabled'

attempt "vulnerabilities reported in private (SECURITY.md)" \
  gh api -X PUT "repos/$REPO/private-vulnerability-reporting" --silent

label() { attempt "label '$1'" gh label create "$1" --repo "$REPO" --color "$2" --description "$3" --force; }
label breaking      b60205 "Changes an interface other code depends on"
label enhancement   0e8a16 "New behaviour"
label bug           d73a4a "Corrected behaviour"
label documentation 0075ca "Documentation"
label tooling       c5def5 "Repository tooling"
label ci            c5def5 "Pipelines"
label dependencies  ededed "Dependency updates"
label no-changelog  ededed "Excluded from the release notes"
label large-pr      fbca04 "Over 400 changed lines, justified in the description"

exit "$FAILED"
