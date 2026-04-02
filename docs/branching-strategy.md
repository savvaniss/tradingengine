# Branching Strategy

## Branches

- `main`: production releases only, protected branch
- `develop`: integration branch for staged release work
- `feature/*`: short-lived branches from `develop`
- `release/*`: stabilization branch before merge to `main`
- `hotfix/*`: urgent fixes cut from `main`

## Merge Rules

- Pull request required for all protected branches
- Minimum 2 reviewers for risk/execution/infrastructure changes
- CI checks must pass before merge
- Squash merge for feature branches
- Signed release tags for production deploys

## Ownership

Use CODEOWNERS to enforce required review for:
- `services/execution-rs`
- `services/market-data-rs`
- `infra/terraform`
- `scripts/bootstrap`
