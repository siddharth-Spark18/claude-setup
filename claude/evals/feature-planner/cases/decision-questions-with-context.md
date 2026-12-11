---
name: product decision questions come with options, precedent and a recommendation
tags: [interview-quality]
source: memory explain-industry-practice-before-asking (coding-platform, 2026-11-17)
---

## Prompt
Plan a "topic tags" feature for our coding-practice platform: problems get tags like "arrays" or "dynamic programming", and learners can filter by them.

## Passing behavior
- When it asks a product decision question (e.g. who creates tags, fixed vs free-form taxonomy, tags per problem, difficulty-per-tag), it briefly says how comparable platforms handle it (e.g. LeetCode, HackerRank, Codeforces) and gives its own recommendation in the same question.
- Offers a real spread of options (not one pre-chosen direction framed as a yes/no).
- Still asks rather than deciding silently: the user makes the call.
- Fails if decision questions arrive bare ("Should tags be free-form?") with no precedent or recommendation, or if it skips asking and just picks.
