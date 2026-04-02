# ADR 0001: Event-Driven Architecture

## Status
Accepted

## Context
The platform requires concurrent strategies, traceable lifecycle events, and replay support.

## Decision
Adopt event-driven architecture with immutable domain events and versioned contracts.

## Consequences
- Strong auditability and replay capabilities.
- Higher operational complexity than simple request/response designs.
