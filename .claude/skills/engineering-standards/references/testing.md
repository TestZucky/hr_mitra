# Pragmatic testing

Tests exist to let the team change code with confidence. A test earns its place
by catching a real regression someday; a test that cannot do that is pure
maintenance cost and makes refactoring harder. **More tests is not the goal —
the right tests are.**

## Write a test when

- **It encodes a business rule or non-trivial logic**: calculations, scoring,
  state transitions, eligibility/permission decisions, parsing, date and money
  handling.
- **It pins the contract of a public boundary**: an API endpoint's status codes
  and response shape, an exported function, behaviour a user sees in a
  component.
- **It is a regression test for a bug you just fixed** — fails before the fix,
  passes after. This is the one test that is almost always worth writing.
- **The edge case carries real risk**: empty input, boundaries, duplicates,
  invalid data, concurrency, a dependency failing or timing out.
- **The code is hard to verify by hand** or expensive when wrong (payments,
  data deletion, access control, migrations of important data).

## Do not write a test when

- It tests the **framework, library or language** (that the ORM saves, that the
  router routes, that a validator library validates).
- The code is **trivial**: getters/setters, constructors, constants, plain
  data mapping, pass-through wrappers with no branching.
- It **asserts implementation details** — private methods, internal state,
  which helper got called, the exact order of internal calls. Such tests break
  on every refactor while behaviour is unchanged, which trains people to
  ignore failures.
- It is a **change-detector**: mocks every collaborator and asserts the mocks
  were called, or snapshots a large output. It passes when the real
  integration is broken and fails whenever anyone touches the code.
- It is **"renders without crashing"** or a snapshot of a whole component tree.
- It **duplicates** coverage that a lower- or higher-level test already gives.
- Its only purpose is to **raise a coverage number**. Coverage is a tool for
  finding untested logic, not a target; 100% coverage with weak assertions is
  worse than 70% with meaningful ones.

When asked to implement something, do not add a test file out of reflex. Decide
with the lists above, and if no test is warranted say so in one line rather
than padding.

## How to write the ones you keep

- **Test behaviour through the public interface**: given this input/state, the
  observable output/effect is that. Tests coupled to behaviour and decoupled
  from structure survive refactors.
- **Prefer a few integration-level tests over many isolated unit tests** for
  typical application code (handler → service → real test database). They give
  the most confidence per test. Use unit tests for dense pure logic, and keep
  end-to-end tests to a handful of critical journeys — they are slow and
  brittle.
- **Mock only at true boundaries** you do not control: third-party HTTP APIs,
  payment/LLM/telephony providers, the clock, randomness. Do not mock your own
  modules, and prefer a real database over a mocked repository.
- **Deterministic and fast**: no real network, no `sleep`, no reliance on wall
  clock, time zone, ordering of unordered collections, or state left by another
  test. A flaky test is worse than none — people stop trusting the suite.
- **One behaviour per test, named as a sentence**:
  `rejects_job_when_salary_max_is_below_min`, not `test_create_job_2`.
- Arrange → act → assert, with the smallest setup that makes the point. Use
  builders/factories for data instead of large shared fixtures.
- Assert on what matters (status, key fields, side effect), not on entire
  payloads.
- For UI, query the way a user finds things (role, label, text), and assert on
  what the user sees.

## Follow the repository

Use the existing test framework, layout, helpers and naming. If the area you
are touching has no tests and no harness, do not introduce a test framework as
a side effect of an unrelated task — raise it as a follow-up.

## Review checklist

- [ ] Tests cover the behaviour that changed — and would fail without the change
- [ ] Bug fixes come with a regression test
- [ ] No tests of trivial code, the framework, or implementation details
- [ ] No over-mocking or large snapshots
- [ ] Deterministic: no network, sleeps, clock or order dependence
- [ ] Names describe behaviour

## Further reading

Martin Fowler, "The Practical Test Pyramid" · Kent C. Dodds, "Write tests. Not
too many. Mostly integration." · Google Testing Blog, "Change-Detector Tests
Considered Harmful" and "Test Behavior, Not Implementation" · Kent Beck, "Test
Desiderata"
