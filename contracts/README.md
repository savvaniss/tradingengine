# Contracts

This folder contains versioned, machine-readable contracts used across services.

## Layout

- `events`: Event schemas exchanged on the event bus.
- `replay`: Replay session and dataset contracts.
- `api`: Synchronous API contracts.

## Compatibility Rules

1. Contract filenames include semantic version tags.
2. Breaking changes require a new versioned file.
3. CI contract tests must pass before merge.
