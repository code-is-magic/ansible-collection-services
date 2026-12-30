---
name: tests
purpose: The collection's unit tests, its boot tests' pinned tools and its ansible-test sanity ignores.
owner: project
committed: true
contents: [boot/, sanity/, unit/]
---

# tests

The collection's unit tests, its boot tests' pinned tools and its ansible-test sanity ignores.

`unit/test_role_suites.py` runs the suites that the roles carry themselves. The boot tests are in
`roles/*/tests/boot/`.
