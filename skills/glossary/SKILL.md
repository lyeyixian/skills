---
name: glossary
description: Build and sharpen a project's glossary of domain terms. Use when discussing codebase terminology, naming a domain concept, or writing or editing a CONTEXT.md or GLOSSARY.md.
---

# Glossary

Actively build and sharpen the project's domain language as you design. This is the *active* discipline: challenging terms, inventing edge-case scenarios, and writing terms down the moment they crystallise. (Merely *reading* the glossary for vocabulary is not this skill: that's a one-line habit any skill can do. This skill is for when you're changing the language, not just consuming it.)

## Where the glossary lives

Use the glossary the project already has, wherever it keeps it. Look for `CONTEXT-MAP.md`, `CONTEXT.md` or `GLOSSARY.md` at the root, then for a glossary that `AGENTS.md`, `CLAUDE.md` or `README.md` points to, then for those file names anywhere else in the repo. Keep its file name and format.

If a `CONTEXT-MAP.md` exists at the root, the repo has multiple contexts. The map points to where each glossary lives.

If the project has no glossary, ask the user before you create one. When they agree, create `CONTEXT.md` at the root with the format in [CONTEXT-FORMAT.md](./CONTEXT-FORMAT.md).

## During the session

The examples below call the glossary `CONTEXT.md`.

### Challenge against the glossary

When the user uses a term that conflicts with the existing language in `CONTEXT.md`, call it out immediately. "Your glossary defines 'cancellation' as X, but you seem to mean Y. Which is it?"

### Sharpen fuzzy language

When the user uses vague or overloaded terms, propose a precise canonical term. "You're saying 'account': do you mean the Customer or the User? Those are different things."

### Discuss concrete scenarios

When domain relationships are being discussed, stress-test them with specific scenarios. Invent scenarios that probe edge cases and force the user to be precise about the boundaries between concepts.

### Cross-reference with code

When the user states how something works, check whether the code agrees. If you find a contradiction, surface it: "Your code cancels entire Orders, but you just said partial cancellation is possible. Which is right?"

### Update the glossary inline

When a term is resolved, update the glossary right there. Don't batch these up: capture them as they happen.

The glossary should be totally devoid of implementation details. Do not treat it as a spec, a scratch pad, or a repository for implementation decisions. It is a glossary and nothing else.
