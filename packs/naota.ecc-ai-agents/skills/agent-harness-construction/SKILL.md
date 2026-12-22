---
name: agent-harness-construction
description: "Shape an agent's tools, action space and observation format so it finishes more tasks; use when defining or changing them."
group: "ECC: Agent AI"
---

# Agent Harness Construction

Use this skill when you are improving how an agent plans, calls tools, recovers from errors, and converges on completion.

## Core Model

Agent output quality is constrained by:
1. Action space quality
2. Observation quality
3. Recovery quality
4. Context budget quality

## Action Space Design

1. Use stable, explicit tool names.
2. Keep inputs schema-first and narrow.
3. Return deterministic output shapes.
4. Avoid catch-all tools unless isolation is impossible.

## Granularity Rules

- Use micro-tools for high-risk operations (deploy, migration, permissions).
- Use medium tools for common edit/read/search loops.
- Use macro-tools only when round-trip overhead is the dominant cost.

## Observation Design

Every tool response should include:
- `status`: success|warning|error
- `summary`: one-line result
- `next_actions`: actionable follow-ups
- `artifacts`: file paths / IDs

## Error Recovery Contract

For every error path, include:
- root cause hint
- safe retry instruction
- explicit stop condition

## Context Budgeting

1. Keep system prompt minimal and invariant.
2. Move large guidance into skills loaded on demand.
3. Prefer references to files over inlining long documents.
4. Compact at phase boundaries, not arbitrary token thresholds.

## Architecture Pattern Guidance

- ReAct: best for exploratory tasks with uncertain path.
- Function-calling: best for structured deterministic flows.
- Hybrid (recommended): ReAct planning + typed tool execution.

## Benchmarking

Track:
- completion rate
- retries per task
- pass@1 and pass@3
- cost per successful task

## Anti-Patterns

- Too many tools with overlapping semantics.
- Opaque tool output with no recovery hints.
- Error-only output without next steps.
- Context overloading with irrelevant references.

---

<!-- naota-goc -->
**Ghi chú của Naota.** Skill này của Affaan Mustafa (dự án ECC), lấy từ <https://github.com/affaan-m/ECC>, thư mục `skills/agent-harness-construction`. Giấy phép MIT.

Naota chỉ đổi mấy chỗ sau: phần đầu tệp có thêm ô `group` để trang Kỹ năng chia nhóm; mô tả được viết gọn lại cho vừa 150 ký tự, vì Naota chỉ đọc chừng đó để chọn skill. Lời hướng dẫn ở trên là chữ của tác giả, giữ nguyên.

Mô tả do tác giả viết:

> Design and optimize AI agent action spaces, tool definitions, and observation formatting for higher completion rates. Use when defining or revising an agent's tool set, action space, or observation format.
