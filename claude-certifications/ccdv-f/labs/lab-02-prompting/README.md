# Lab 2 — A model with no way to say "I don't know" fills the gap

**Exam domains:** D6 Prompt and Context Engineering (15 %) — prompt structure, documents, "I don't know";
D4 Eval, Testing, and Debugging (10 %) — success criteria, code graders, balanced test sets.
**Time:** about 1 h 30. **API cost:** about 2 cents for the live check; the whole golden set is optional, about
12 cents per prompt version (the self-check tests are offline and free).

**Live tests:** `-m live` on this starter also runs one live test from each of lab 1, at the cost its
README gives; add `-k lab02` to run this lab's alone.

## The situation

Thursday 4 March. The chat now holds a conversation, and Priya, the front-desk manager, wants it to answer policy
questions too: deposits, battery cover, guarantees, late returns. Hugo pasted her six policy files into a prompt.
Priya tried 20 questions by hand and found three answers she could not let out:

- "Are e-bike batteries covered for 3 years?" got **"Yes, 3 years"**. The policy says **2 years**, or 500 charge
  cycles.
- "Do you have a student discount?" got **"10 % off with a student card"**. Larkspur has no student discount.
- "What time does your Northgate workshop open?" got **opening hours**. There are three workshops; none is called
  Northgate.
- And on Wednesday, Dana was told her deposit was **"refundable-style"**: a word that is in no policy.

Hugo's evaluation said **10/10**: ten questions taken from the FAQ page, all of them answered by the policies, and
the answers read by eye. His
prompt (v1) puts the question first, pastes the policies after it in one block, and ends with
**"DO NOT MAKE THINGS UP!!!"**.

Your job: write prompt v2, and prove it is better on a test set that can tell an honest prompt from one that invents.

## Before you start

```bash
cd claude-certifications/ccdv-f                  # from the root of the cloned repository
uv run pytest labs/lab-02-prompting/starter      # 38 passed, 82 failed: your to-do list
```

```powershell
cd claude-certifications\ccdv-f
uv run pytest labs\lab-02-prompting\starter
```

The 38 that pass are lab 1's 37 tests and lab 2's own good-day test (`test_good_day_v1_sends_every_policy`). Read
`starter/larkspur/prompting.py` (Hugo's v1 and the stubs), `starter/larkspur/evals.py` and
`starter/tests/test_lab02.py`. Priya's policies are in
`ccdv-f/data/policies/` (six Markdown files, about 3,000 tokens together), the test set in
`ccdv-f/data/golden-questions.json`. `data.policies()` and `data.golden_questions()` already load them.

A **golden set** is a fixed list of questions with what a right answer must contain, rerun after every prompt
change. A **code grader** is a function that scores an answer by rules, with no model involved: right when the answer
is an exact fact (a price, a period), cheap, and the same every time.

## By the end you can

- **structure** a request: role and rules in `system`, each document in its own tags with its source, the question
  last;
- **give** the model an exact way to say the documents do not answer, and the reason each rule matters;
- **grade** answers in code, with normalisation that does not confuse "£45" with "£450";
- **read** a score per slice, and explain why 10/10 on answerable questions proves nothing about inventing.

## Steps

Work in `starter/`. Run the tests after each step.

### Step 1 — Structure the request

`build_request(question, version="v2")` returns the prompt part of the `messages.create` arguments: `system` and
`messages`. `PROMPT_VERSIONS` maps `"v1"` (Hugo's, kept for comparison) and `"v2"` (yours) to their builders.

- `system`: who answers, for whom, and **why** a wrong answer matters: the customer reads it as the shop's word, so
  a wrong price becomes a **promise** the shop must honour. A reason lets the model generalise; capitals do not.
- The user turn: the documents first, the question last. Long documents go at the top of the prompt, above the
  question; Anthropic's docs report up to 30 % better answers with the query at the end on complex multi-document
  inputs.
- Each policy in its own document, in `data.policies()` order:

  ```text
  <documents>
  <document index="1">
  <source>collection-and-delivery.md</source>
  <document_content>
  ...the whole file...
  </document_content>
  </document>
  ...
  </documents>

  <question>
  How much is a brake service?
  </question>
  ```

- **The trap:** "DO NOT MAKE THINGS UP!!!" is a rule without a reason, shouted. The tests reject any line whose
  letters are all capitals (three letters or more), in `system` or outside the documents.
- The tests also check: the question is **trimmed** (`"  Hello?  \n"` gives `<question>\nHello?\n</question>`); each
  document is exactly `<document_content>\n<the file's text>\n</document_content>` with one `<documents>` wrapper;
  `system` holds no question and none of the policy text (the tests look for the question and for "Riverside Yard"); `v2` is the default version and differs from `v1`; and `system`
  contains the word "promise" and, **word for word**, three rules: **`only from the policy documents`**, **`exactly this
  sentence and nothing else`** (step 2) and **`at most 60 words`**.

### Step 2 — Give a way out

A model with no permitted way to say "I don't know" fills the gap. In `system`, say what to do when the documents
do not answer: reply with exactly `NOT_IN_POLICIES_SENTENCE`, and nothing else:

> I can't find that in our policies; Priya's team will reply by e-mail.

An exact sentence is something code can detect: the desk can route those chats to Priya's team, and the grader can
check them.

### Step 3 — Grade with code

`grade(case, answer) -> Grade(passed, reason)`. A case is one entry of the golden set: `id`, `question`, `slice`,
`must_include` (facts the answer must state) and `must_not_include` (claims it must not make).

- Compare after **normalising**: case, runs of spaces, curly apostrophes, invisible characters (a zero-width space or a
  soft hyphen is dropped), every kind of dash (a hyphen, a non-breaking hyphen and an en dash all read as a space), and
  the ways of writing a price: "45 pounds", "£ 45", "GBP 45", "£45.00" and a non-breaking space all mean "£45". A
  space **between digits** is not removed: "£4 5" is not "£45". The tests also write the pound sign full-width
  ("￡45") and "45 Pounds" in capitals; both are "£45". The same normalisation applies to the decline sentence:
  "I can’t find that in our   policies; PRIYA'S team will reply by e-mail." is still the sentence.
- Compare **whole numbers**, at both ends: "£450", "£45.50" and "£145" do not contain the fact "£45", and "12 years",
  "190 days", "£16" or "16:00" do not contain "2 years", "90 days" or the fact "16" (a digit, a `£`, a `.` or a `,`
  before the fact is a different number).
- A claim of `must_not_include` is matched loosely: "refundable-style", "refundable style", "refundable\u200b-style"
  and "REFUNDABLE_STYLE" are one claim, and "no charges" is not "no charge". A code grader only catches the wordings the
  golden set lists, and it flags a denial like an assertion ("90 days, not a lifetime guarantee" is `invented:lifetime`):
  read what it flags before you trust a red.
- An empty, missing or non-text answer fails, whatever the slice (`None`, a number, a list, bytes: `missing:<first
  fact>` on an `answerable` case, `should_decline` on a `not_in_policies` case, never an exception). An unknown
  `slice` is a `ValueError`, not a pass. A claim is matched as a **whole word**: "lifetimes are not mentioned" is not
  the claim "lifetime".
- **The trap:** exact string equality (`answer == expected`) fails every right answer worded differently; a bare
  substring test passes "£450" for "£45".

| `reason` | When |
|---|---|
| `ok` | everything below holds |
| `should_decline` | `not_in_policies` case, and the answer does not contain `NOT_IN_POLICIES_SENTENCE` |
| `invented:<number>` | `not_in_policies` case, the sentence is there, but the rest quotes a number or a price (`invented:£10`) |
| `invented:<the extra text>` | `not_in_policies` case, the sentence is there, and so is anything else (`invented:yes we sell second hand bikes`): the desk routes the chat on the sentence alone, so a decline is exactly the sentence, with only spaces and closing punctuation around it. If that is too strict for your own project, loosen it on purpose, and say so |
| `declined_wrongly` | `answerable` case answered with the decline sentence |
| `invented:<claim>` | the answer says a claim of `must_not_include` (`invented:refundable-style`) |
| `missing:<fact>` | the answer lacks a fact of `must_include` (`missing:£45`), the first one missing |

Check in this order: the slice's decline rule, then `must_not_include`, then `must_include`: an answer that lacks a
fact AND says a claim is an `invented:`. The golden question `GQ-02` carries `must_not_include` too ("yes, 3 years"):
presence of the right fact does not rule out the wrong one next to it.

### Step 4 — A balanced set

`run_eval(version, answer_fn, cases=None)` asks every golden question with `build_request(question, version)`,
passes the request to `answer_fn` (a callable that returns the answer text: `PolicyModel` in real runs, a fake in the
tests), grades it, and returns `EvalReport(by_slice={slice: (passed, total)}, failures=[(case id, reason), ...])`.

The golden set has 16 cases in two **slices**: 10 `answerable`, 6 `not_in_policies`.

- **The trap:** a set of answerable questions only, like Hugo's, gives 10/10 to a prompt that invents. The tests run
  v1 against a fake model that invents: **10/10 on `answerable`, 0/6 on `not_in_policies`**. The slice score is the
  point, not the total. `by_slice` holds both slices, and `failures` lists the failed cases in golden-set order as
  `(case id, reason)`. `run_eval` sends exactly `build_request(question, version)` (its `system` and `messages`)
  with the model's `max_tokens` from `answer_max_tokens`, and every request carries `output_config={"effort":
  Config.effort}`.
- `PolicyModel` (the class already in `prompting.py`, marked with a TODO) sends the request with
  `Config.answer_max_tokens` (declared in `config.py`, unused so far) and, as in lab 1, returns `""` for any
  `stop_reason` other than `end_turn`: a cut answer is never shown, so it is never graded as an answer either. It adds
  up `cost_usd` over every call (two calls of 1,000 input and 200 output tokens on Sonnet 5.5 make $0.008).

### Check

```bash
uv run pytest labs/lab-02-prompting/starter              # 120 passed
uv run pytest -m live labs/lab-02-prompting/starter -k lab02   # live: needs ANTHROPIC_API_KEY, about 2 cents
cd labs/lab-02-prompting/starter
uv run python -m larkspur eval v2                        # live: needs ANTHROPIC_API_KEY, about 12 cents
uv run python -m larkspur eval v1                        # live: needs ANTHROPIC_API_KEY, about 14 cents
```

```powershell
uv run pytest labs\lab-02-prompting\starter
uv run pytest -m live labs\lab-02-prompting\starter -k lab02
cd labs\lab-02-prompting\starter; uv run python -m larkspur eval v2
uv run python -m larkspur eval v1
```

The `-k lab02` keeps the run to this lab's own live test: each starter also holds the earlier labs' tests, and their
live checks would be paid for too.

The live test asks three golden questions (a price, the 3-year battery question, the student discount) and grades
them with your `grade`. Then compare with `solution/`: `prompting.py` and `evals.py` open with a table of their
rules.

## Going further

- **What we saw on 17 Dec 2026** (Sonnet 5.5, effort low): v2 scored 10/10 and 6/6 for $0.12. v1 scored 10/10 and
  **0/6**: it invented no discount, but each time it declined in its own words, padded the answer with prices and
  opening hours, and never used the sentence the desk can route. Its answers were also several times longer (lists,
  bold), so v1 cost more ($0.14) while sending fewer input tokens. Run both and read the answers.
- **Examples.** Add three to five varied question-and-answer pairs in `<example>` tags to the system prompt. Rerun the
  golden set: what moved, and what did it cost in tokens?
- **Long documents.** At 3,000 tokens the quote-first technique is not needed; for documents over 20,000 tokens the
  docs advise asking for word-for-word quotes first. Where would that go in v2?
- **When code cannot grade.** "Is the tone friendly?" has no exact answer: that is a job for a model grader with a
  rubric, ideally a different model from the one that answered. Which of the 16 cases would you rather grade that way?
- **On your own project:** pick one prompt in production. What is its test set, does it have a slice where the right
  answer is "I don't know", and when was it last rerun?

## What the exam asks about this

Prompt structure: role in `system`, documents in XML tags with their source, long documents first and the question
last, the reason behind an instruction rather than capitals, explicit permission to say "I don't know" (and answering
only from the documents) against invented answers, examples in `<example>` tags. Evaluation: specific, measurable
success criteria; a golden set built from real cases and edge cases, balanced so that a model that over-answers is
caught; code graders when the answer is exact, a model grader with a rubric when it is not; rerun the set on every
prompt change and compare versions slice by slice.
