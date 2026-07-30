---
name: summarize
description: Summarize a conversation, document, or codebase into a concise overview
when_to_use: Use when the user asks to "summarize", "recap", "总结", "概括", or wants a high-level overview of something
allowed-tools:
  - Read
  - Glob
  - Grep
argument-hint: "[what to summarize]"
arguments:
  - topic
---

# Summarize

Provide a concise, structured summary of `$topic`.

## Steps

### 1. Gather information
Read the relevant files, messages, or context related to `$topic`.

**Success criteria**: You have a complete picture of what needs to be summarized.

### 2. Structure the summary
Organize findings into:

- **Overview**: One paragraph describing what `$topic` is about
- **Key Points**: 3-5 bullet points with the most important information
- **Details**: (if needed) Organized by category or chronology
- **Action Items**: (if applicable) What needs to be done next

### 3. Deliver
Present the summary in the user's language. Keep it concise — the user asked for a summary, not a novel.

**Success criteria**: The user can understand the essence of `$topic` in under 2 minutes.
