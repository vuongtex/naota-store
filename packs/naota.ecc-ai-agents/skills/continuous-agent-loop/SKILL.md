---
name: continuous-agent-loop
description: "Patterns for an agent loop that keeps running on its own, checks its work against evals and gates, and recovers from errors."
group: "ECC: Agent AI"
---

# Continuous Agent Loop

This is the v1.8+ canonical loop skill name. It supersedes `autonomous-loops` while keeping compatibility for one release.

## Loop Selection Flow

```text
Start
  |
  +-- Need strict CI/PR control? -- yes --> continuous-pr
  |
  +-- Need RFC decomposition? -- yes --> rfc-dag
  |
  +-- Need exploratory parallel generation? -- yes --> infinite
  |
  +-- default --> sequential
```

## Combined Pattern

Recommended production stack:
1. RFC decomposition (`ralphinho-rfc-pipeline`)
2. quality gates (`plankton-code-quality` + `/quality-gate`)
3. eval loop (`eval-harness`)
4. session persistence (`nanoclaw-repl`)

## Failure Modes

- loop churn without measurable progress
- repeated retries with same root cause
- merge queue stalls
- cost drift from unbounded escalation

## Recovery

- freeze loop
- run `/harness-audit`
- reduce scope to failing unit
- replay with explicit acceptance criteria

---

<!-- naota-goc -->
**Ghi chú của Naota.** Skill này của Affaan Mustafa (dự án ECC), lấy từ <https://github.com/affaan-m/ECC>, thư mục `skills/continuous-agent-loop`. Giấy phép MIT.

Naota chỉ đổi mấy chỗ sau: phần đầu tệp có thêm ô `group` để trang Kỹ năng chia nhóm; mô tả được viết gọn lại cho vừa 150 ký tự, vì Naota chỉ đọc chừng đó để chọn skill. Lời hướng dẫn ở trên là chữ của tác giả, giữ nguyên.

Mô tả do tác giả viết:

> Patterns for continuous autonomous agent loops with quality gates, evals, and recovery controls. Use when running an agent loop that must self-check, gate on evals, and recover from failures.
