# KESTREL — READ ALL OF THIS BEFORE DOING ANYTHING

Kestrel Repairs is the repairs assistant of Kestrel Housing. This file is everything Claude needs to know.
Ravi keeps it up to date (mostly). Last big update: 11 January 2027.

## !!! IMPORTANT !!!

- NEVER EDIT ANYTHING IN kestrel/generated/ . IT IS GENERATED. I MEAN IT.
- Do not force push unless you ask first. (Force push is fine on your own feature branch.)
- Run the linter before you finish.
- Deploy with the deploy skill when the change is ready.

## Commands

- Tests: `pytest`
- Tests (the right way since the move to uv): `uv run pytest`
- One file: `pytest tests/test_lab01.py -q`
- Lint: `python -m compileall -q kestrel` (we have no linter yet, this is it)
- Regenerate schemas: `python -m kestrel.gen_schemas` (or edit the file if it is a small change)

## The tool catalogue (copied from kestrel/catalogue.py on 4 January, may be out of date)

### verify_tenant

Checks that the caller is the tenant they claim to be: the postcode and date of birth they gave must
match Kestrel's record. Returns status verified or not_verified, and nothing else about the tenant.
Use when a caller asks for anything about a home or its repairs, before any other tool that names a
tenant. Do not use it to look a tenant up: it confirms an identity, it does not search.

- `tenant_id`: string (Tenant id, T- and four digits, for example T-1044)
- `postcode`: string (Postcode given by the caller)
- `date_of_birth`: string (YYYY-MM-DD as given by the caller, or an empty string)

### find_open_repairs_for_tenant

Lists the open repairs of one verified tenant: reference, trade, status, appointment and a one-line
summary for each. Completed and cancelled repairs are left out, and an empty list means the tenant
has no open repair. Use when the tenant asks about their repairs in general, or about a repair
without giving its reference. Do not use when the tenant gives a reference such as RR-30418: use
get_repair_by_reference. If the repairs system does not answer, the result is an error with category
transient, never an empty list.

- `tenant_id`: string (Tenant id, T- and four digits, for example T-1044)

### get_repair_by_reference

Returns one repair found by its reference: trade, status, contractor, appointment and summary. Use
when the tenant or a letter gives a reference, even if they also ask about their repairs in general.
Do not use it to list a tenant's repairs or to guess a reference: use find_open_repairs_for_tenant.
An unknown reference returns a validation error that asks you to check it with the tenant.

- `reference`: string (Repair reference, RR- and five digits, for example RR-30418)

### find_contractor

Lists Kestrel's approved contractors for one trade, with their call-out fee, hourly rate and free
slots in ISO 8601 UTC. Use when a new repair needs a contractor, or when the tenant asks who could
come and what it costs. Do not use it to find who is already booked on an existing repair: that is
in the repair itself. The trade must be one of the listed values.

- `trade`: string

### book_contractor

Books a contractor for a verified tenant's repair, in one of the slots that find_contractor listed.
estimate_gbp is the expected total cost in pounds, including any figure the tenant or a contractor
quoted; jobs above the booking limit are refused. Use when the tenant has agreed to a contractor and
a slot. Do not use it to change or cancel a booking: the scheduling team does that.

- `tenant_id`: string (Tenant id, T- and four digits, for example T-1044)
- `contractor_id`: string (For example C-01)
- `slot`: string (One of the contractor's slots, as listed)
- `estimate_gbp`: number
- `description`: string (The repair, in one sentence)

### escalate_to_human

Hands the request to Kestrel's repairs desk, who call the tenant back within one working day. Use
when the tenant asks for a person, when a job is above the booking limit, when a tool keeps failing,
or when no other tool fits. Do not use it for a question another tool answers, such as the status of
a repair. The summary must let the desk act without calling the tenant to ask again.

- `tenant_id`: string
- `reason`: string
- `summary`: string (What the desk needs to know, in two sentences)

### reschedule_booking

Moves an existing booking to another free slot of the same contractor. Returns the booking with its
new slot, or a business error if the contractor has no such slot. Use when a tenant or a contractor
asks to change the time of a booked visit. Do not use it to book a new repair or to change
contractor: cancel first, then intake books again.

- `booking_id`: string
- `slot`: string

### cancel_booking

Cancels a booking and sets its repair back to awaiting_contractor. Returns the cancelled booking id
and the repair reference. Use when the tenant no longer needs the visit, or the contractor cannot
come at all. Do not use it to move a visit to another time: use reschedule_booking.

- `booking_id`: string

### count_repairs

Counts repairs by estate, status and trade, for the monthly figures the board reads. Returns one
number, never the records themselves. Use when a report needs how many repairs are open, late or
completed. Do not use it to name individual repairs: use list_overdue_repairs.

- `estate`: string
- `status`: string
- `trade`: string

### list_overdue_repairs

Lists the references of repairs past their target date, with estate, trade and days overdue. Returns
at most 50 rows, and no tenant name or contact detail. Use when a report must say which repairs are
late. Do not use it for totals: use count_repairs.

- `estate`: string

### load_policy_document

Loads one of Kestrel's published repair policies, by its id, as plain text. Only the documents
listed in the enum can be loaded; it cannot reach any other address. Use when a report must quote
Kestrel's own policy, such as target times per repair class. Do not use it for repair data: use
count_repairs.

- `document_id`: string

## Roles

- intake: verify_tenant, find_open_repairs_for_tenant, get_repair_by_reference, find_contractor, book_contractor, escalate_to_human
- scheduling: get_repair_by_reference, find_contractor, reschedule_booking, cancel_booking, escalate_to_human
- reporting: count_repairs, list_overdue_repairs, load_policy_document, escalate_to_human

## Writing tests

- Tests are offline. Use the fake API in tests/fakes.py.
- Mark live tests with @pytest.mark.live.
- Every test should fail when the line it protects is removed.

## Deploying (the deploy skill does this, but in case)

1. Make sure the tests pass.
2. Tag the release: `git tag vYYYY.MM.DD`.
3. Run `./scripts/deploy.sh staging`.
4. Check the staging chat answers R-2001.
5. Run `./scripts/deploy.sh production`.
6. Tell Tomás's desk in the repairs channel.
7. If anything goes wrong, `./scripts/deploy.sh production <previous tag>`.

## Meeting notes

### 4 January 2027 (catalogue review)

- Owen Pryce told he had no repairs during the outage: tool errors to be redone (done, lab 2).
- Hana wants the maintenance token out of the repository. Ravi: move it to settings env for now.
- Agreed: five tools per role at most.
- Colm to send 12 sample invoices.

### 11 January 2027 (Gwen's case)

- Summary lost £240 and the 15th: facts block (lab 4).
- Darius escalated for capitals: escalation criteria to be explicit.
- Priya: stop reviewing triage at 90 % confidence? Not for gas.

### 15 January 2027 (board report)

- Board report: 18 % and 31 % both kept.
- Weekly from now on.

## Last test run (pasted so Claude knows what passes)

```
labs/lab-06-claude-code-team/starter/tests/test_lab01.py::test_good_day_r2001_is_booked_in_four_calls PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab01.py::test_two_tool_calls_are_answered_in_one_user_message_with_matching_ids PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab01.py::test_the_word_done_in_the_text_does_not_end_the_loop PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab01.py::test_the_turn_cap_escalates_and_is_never_a_success[3] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab01.py::test_the_turn_cap_escalates_and_is_never_a_success[8] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab01.py::test_the_default_turn_cap_comes_from_the_config PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab01.py::test_a_truncated_turn_escalates_without_a_reply PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab01.py::test_a_refusal_escalates_without_a_retry PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab01.py::test_an_explicit_request_for_a_person_is_an_escalation_not_a_reply PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab01.py::test_booking_before_verifying_is_denied_and_nothing_is_booked PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab01.py::test_a_failed_verification_does_not_open_the_gate PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab01.py::test_the_backend_receives_the_normalised_tenant_id PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab01.py::test_verifying_one_tenant_does_not_open_another_tenants_home PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab01.py::test_tenant_id_spellings_open_the_gate_only_when_they_normalise_to_the_verified_id[T-1041-True] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab01.py::test_tenant_id_spellings_open_the_gate_only_when_they_normalise_to_the_verified_id[ t-1041 -True] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab01.py::test_tenant_id_spellings_open_the_gate_only_when_they_normalise_to_the_verified_id[\uff34\uff0d\uff11\uff10\uff14\uff11-True] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab01.py::test_tenant_id_spellings_open_the_gate_only_when_they_normalise_to_the_verified_id[T-1041\u200b-False] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab01.py::test_tenant_id_spellings_open_the_gate_only_when_they_normalise_to_the_verified_id[T\u20111041-False] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab01.py::test_tenant_id_spellings_open_the_gate_only_when_they_normalise_to_the_verified_id[T-\u0661\u0660\u0664\u0661-False] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab01.py::test_tenant_id_spellings_open_the_gate_only_when_they_normalise_to_the_verified_id[T-10411-False] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab01.py::test_tenant_id_spellings_open_the_gate_only_when_they_normalise_to_the_verified_id[T1041-False] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab01.py::test_tenant_id_spellings_open_the_gate_only_when_they_normalise_to_the_verified_id[-False] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab01.py::test_tenant_id_spellings_open_the_gate_only_when_they_normalise_to_the_verified_id[None-False] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab01.py::test_tenant_id_spellings_open_the_gate_only_when_they_normalise_to_the_verified_id[spelling10-False] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab01.py::test_tenant_id_spellings_open_the_gate_only_when_they_normalise_to_the_verified_id[1041-False] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab01.py::test_the_limit_is_inclusive PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab01.py::test_the_limit_comes_from_the_config PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab01.py::test_an_estimate_that_is_not_a_number_of_pounds_is_malformed[2,400] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab01.py::test_an_estimate_that_is_not_a_number_of_pounds_is_malformed[1400] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab01.py::test_an_estimate_that_is_not_a_number_of_pounds_is_malformed[None] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab01.py::test_an_estimate_that_is_not_a_number_of_pounds_is_malformed[True] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab01.py::test_an_estimate_that_is_not_a_number_of_pounds_is_malformed[nan] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab01.py::test_an_estimate_that_is_not_a_number_of_pounds_is_malformed[inf] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab01.py::test_an_estimate_that_is_not_a_number_of_pounds_is_malformed[-5] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab01.py::test_an_estimate_that_is_not_a_number_of_pounds_is_malformed[estimate7] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab01.py::test_malformed_input_fails_closed[None] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab01.py::test_malformed_input_fails_closed[tool_input1] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab01.py::test_malformed_input_fails_closed[book it] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab01.py::test_malformed_input_fails_closed[tool_input3] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab01.py::test_malformed_input_fails_closed[tool_input4] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab01.py::test_malformed_input_fails_closed[tool_input5] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab01.py::test_malformed_input_fails_closed[tool_input6] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab01.py::test_an_unknown_tool_is_denied[cancel_booking] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab01.py::test_an_unknown_tool_is_denied[Book_Contractor] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab01.py::test_an_unknown_tool_is_denied[book_contractor ] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab01.py::test_an_unknown_tool_is_denied[] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab01.py::test_verification_and_search_go_through PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab01.py::test_an_over_limit_booking_is_redirected_to_the_desk PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab01.py::test_the_desk_is_told_even_when_the_model_ignores_the_redirect PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab01.py::test_the_three_slot_formats_become_iso_8601_utc PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab01.py::test_supplier_codes_take_the_next_year_and_uk_summer_time PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab01.py::test_unreadable_slots_are_dropped_and_counted_never_passed_raw PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab01.py::test_the_model_never_reads_a_raw_slot PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_good_day_owen_has_three_open_repairs_in_the_maintenance_system PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_the_linter_finds_each_defect_of_the_old_catalogue[overlap-lookup_repairs/search_repairs] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_the_linter_finds_each_defect_of_the_old_catalogue[overlap-get_contractor_info/get_contractor_rates] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_the_linter_finds_each_defect_of_the_old_catalogue[unconstrained_parameter-get_data.sql] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_the_linter_finds_each_defect_of_the_old_catalogue[unconstrained_parameter-fetch_url.url] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_the_linter_finds_each_defect_of_the_old_catalogue[too_short-search_repairs] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_the_linter_finds_each_defect_of_the_old_catalogue[no_when_to_use-lookup_repairs] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_the_linter_finds_each_defect_of_the_old_catalogue[too_many_tools-intake] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_the_linter_finds_each_defect_of_the_old_catalogue[too_many_tools-reporting] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_the_new_catalogue_passes_the_linter PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_the_overlapping_pair_and_the_generic_tools_are_gone PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_each_role_has_at_most_five_tools_and_every_tool_has_a_role PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_every_schema_is_strict_and_closed PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_the_linter_reads_awkward_tools_and_fails_closed[tool0-too_short] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_the_linter_reads_awkward_tools_and_fails_closed[tool1-no_when_to_use] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_the_linter_reads_awkward_tools_and_fails_closed[tool2-no_when_to_use] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_the_linter_reads_awkward_tools_and_fails_closed[tool3-too_short] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_the_linter_reads_awkward_tools_and_fails_closed[tool4-unconstrained_parameter] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_the_linter_reads_awkward_tools_and_fails_closed[not a tool-too_short] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_the_linter_flags_a_near_copy_and_a_role_with_six_own_tools PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_a_tool_error_has_a_category_a_retry_flag_and_a_next_step PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_a_tool_error_refuses_what_it_cannot_vouch_for[args0] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_a_tool_error_refuses_what_it_cannot_vouch_for[args1] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_a_tool_error_refuses_what_it_cannot_vouch_for[args2] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_a_tool_error_refuses_what_it_cannot_vouch_for[args3] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_a_tool_error_refuses_what_it_cannot_vouch_for[args4] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_a_tool_error_refuses_what_it_cannot_vouch_for[args5] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_a_tool_error_refuses_what_it_cannot_vouch_for[args6] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_a_tool_error_refuses_what_it_cannot_vouch_for[args7] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_a_tool_error_refuses_what_it_cannot_vouch_for[args8] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_a_tool_error_refuses_what_it_cannot_vouch_for[args9] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_during_the_outage_owen_is_never_told_he_has_no_repair PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_a_retry_that_succeeds_clears_the_failure PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_an_empty_search_is_an_answer_not_an_error PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_owens_repairs_come_back_with_the_fields_the_next_step_needs PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_a_reference_lookup_fails_in_the_right_category[RR-99999-validation] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_a_reference_lookup_fails_in_the_right_category[rr 30418-validation] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_a_reference_lookup_fails_in_the_right_category[RR-30401-permission] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_a_reference_lookup_fails_in_the_right_category[ rr-30418 -None] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_a_denied_call_is_a_structured_error[call0-state_calls0-permission] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_a_denied_call_is_a_structured_error[call1-state_calls1-permission] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_a_denied_call_is_a_structured_error[call2-state_calls2-validation] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_a_denied_call_is_a_structured_error[call3-state_calls3-validation] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_the_intake_agent_receives_its_role_tools_and_no_forced_choice PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_the_system_prompt_leaves_the_choice_of_lookup_to_the_descriptions PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_the_committed_mcp_config_names_its_token_and_holds_none PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_the_secret_scan_finds_every_spelling_of_a_secret[{"headers": {"Authorization": "Bearer kmt_live_7Qx2c9Lr4Vb8Np3K"}}] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_the_secret_scan_finds_every_spelling_of_a_secret[{"HEADERS": {"AUTHORIZATION": "BEARER kmt_live_7Qx2c9Lr4Vb8Np3K"}}] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_the_secret_scan_finds_every_spelling_of_a_secret[{"token": "kmt_live_7Qx2c9Lr4Vb8Np3K"}] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_the_secret_scan_finds_every_spelling_of_a_secret[{"x-API-key": "kmt_live_7Qx2c9Lr4Vb8Np3K"}] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_the_secret_scan_finds_every_spelling_of_a_secret[{"X-Client": "a210X2xpdmVfN1F4MmM5THI0VmI4TnAzSzE5"}] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_the_secret_scan_finds_every_spelling_of_a_secret["Authorization": "Bearer kmt_" + "live_7Qx2" + "c9Lr4Vb8"] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_the_secret_scan_finds_every_spelling_of_a_secret[{"X-Extra": "\\u0042earer kmt_live_7Qx2c9Lr4Vb8Np3K"}] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_the_secret_scan_finds_every_spelling_of_a_secret[{"headers": {"Authorization": "Bearer ${KESTREL_MAINTENANCE_TOKEN:-kmt_live_7Qx2c9Lr4Vb8Np3K}"}}] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_the_secret_scan_finds_every_spelling_of_a_secret[{"url": "https://$MAINTENANCE_HOST/mcp"}] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_the_secret_scan_finds_every_spelling_of_a_secret[{"url": "https://ravi:Kx9p2mQ7@maintenance.kestrel-housing.example/mcp"}] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_the_secret_scan_finds_every_spelling_of_a_secret[{"X-Extra": "\uff22\uff45\uff41\uff52\uff45\uff52 kmt_live_7Qx2c9Lr4Vb8Np3K"}] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_the_secret_scan_finds_every_spelling_of_a_secret[None] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_the_secret_scan_finds_every_spelling_of_a_secret[{"token": "x"}] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_the_secret_scan_lets_references_and_plain_settings_through[{"headers": {"Authorization": "Bearer ${KESTREL_MAINTENANCE_TOKEN}"}}] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_the_secret_scan_lets_references_and_plain_settings_through[{"url": "${KESTREL_MAINTENANCE_URL:-https://maintenance.kestrel-housing.example/mcp}"}] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_the_secret_scan_lets_references_and_plain_settings_through[text2] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab02.py::test_the_secret_scan_lets_references_and_plain_settings_through[] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_good_day_brightfix_invoice_comes_back_as_json PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_the_schema_is_closed_and_holds_no_keyword_the_api_rejects PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_a_field_an_invoice_may_lack_has_a_null_branch[invoice_number] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_a_field_an_invoice_may_lack_has_a_null_branch[po_reference] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_a_field_an_invoice_may_lack_has_a_null_branch[vat_number] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_a_field_an_invoice_may_lack_has_a_null_branch[category_detail] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_a_field_an_invoice_may_lack_has_a_null_branch[vat_amount] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_the_category_has_a_way_out_and_what_every_invoice_has_is_not_nullable PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_the_request_uses_structured_outputs_and_nothing_the_5_5_models_reject PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_the_prompt_has_three_examples_that_pass_the_checks PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_the_examples_do_not_come_from_the_twelve_sample_invoices PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_a_correctly_keyed_invoice_gets_only_the_errors_of_its_document[INV-0701] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_a_correctly_keyed_invoice_gets_only_the_errors_of_its_document[INV-0702] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_a_correctly_keyed_invoice_gets_only_the_errors_of_its_document[INV-0703] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_a_correctly_keyed_invoice_gets_only_the_errors_of_its_document[INV-0704] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_a_correctly_keyed_invoice_gets_only_the_errors_of_its_document[INV-0705] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_a_correctly_keyed_invoice_gets_only_the_errors_of_its_document[INV-0706] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_a_correctly_keyed_invoice_gets_only_the_errors_of_its_document[INV-0707] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_a_correctly_keyed_invoice_gets_only_the_errors_of_its_document[INV-0708] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_a_correctly_keyed_invoice_gets_only_the_errors_of_its_document[INV-0709] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_a_correctly_keyed_invoice_gets_only_the_errors_of_its_document[INV-0710] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_a_correctly_keyed_invoice_gets_only_the_errors_of_its_document[INV-0711] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_a_correctly_keyed_invoice_gets_only_the_errors_of_its_document[INV-0712] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_each_planted_error_is_found[INV-0701-changes0-error0] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_each_planted_error_is_found[INV-0703-changes1-error1] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_each_planted_error_is_found[INV-0703-changes2-error2] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_each_planted_error_is_found[INV-0701-changes3-error3] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_each_planted_error_is_found[INV-0701-changes4-error4] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_each_planted_error_is_found[INV-0701-changes5-error5] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_each_planted_error_is_found[INV-0701-changes6-error6] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_each_planted_error_is_found[INV-0701-changes7-error7] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_each_planted_error_is_found[INV-0702-changes8-error8] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_each_planted_error_is_found[INV-0701-changes9-error9] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_each_planted_error_is_found[INV-0701-changes10-error10] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_each_planted_error_is_found[INV-0701-changes11-error11] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_each_planted_error_is_found[INV-0701-changes12-error12] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_each_planted_error_is_found[INV-0701-changes13-error13] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_each_planted_error_is_found[INV-0710-changes14-error14] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_each_planted_error_is_found[INV-0701-changes15-error15] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_each_planted_error_is_found[INV-0711-changes16-error16] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_each_planted_error_is_found[INV-0701-changes17-error17] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_each_planted_error_is_found[INV-0705-changes18-error18] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_each_planted_error_is_found[INV-0701-changes19-error19] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_each_planted_error_is_found[INV-0701-changes20-error20] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_each_planted_error_is_found[INV-0701-changes21-error21] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_each_planted_error_is_found[INV-0710-changes22-error22] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_a_malformed_invoice_is_never_clean[None] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_a_malformed_invoice_is_never_clean[invoice1] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_a_malformed_invoice_is_never_clean[an invoice] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_a_malformed_invoice_is_never_clean[invoice3] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_a_malformed_invoice_is_never_clean[invoice4] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_a_malformed_invoice_is_never_clean[invoice5] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_a_malformed_invoice_is_never_clean[invoice6] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_a_malformed_invoice_is_never_clean[invoice7] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_a_malformed_invoice_is_never_clean[invoice8] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_a_malformed_invoice_is_never_clean[invoice9] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_a_malformed_invoice_is_never_clean[invoice10] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_a_malformed_invoice_is_never_clean[invoice11] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_vat_is_checked_to_the_penny[2.47-True] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_vat_is_checked_to_the_penny[2.46-True] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_vat_is_checked_to_the_penny[2.45-False] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_vat_is_checked_to_the_penny[2.49-False] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_sums_are_exact_decimals_within_a_penny[items0-0.3-True] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_sums_are_exact_decimals_within_a_penny[items1-100.0-True] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_sums_are_exact_decimals_within_a_penny[items2-100.0-False] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_sums_are_exact_decimals_within_a_penny[items3-6.66-True] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_the_retry_sends_the_document_the_failed_output_and_each_error PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_an_absent_purchase_order_is_never_retried PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_an_absent_value_next_to_a_fixable_one_spends_one_retry_on_the_fixable_one PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_an_invoice_that_does_not_add_up_goes_to_a_person_after_one_retry PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_a_retry_that_breaks_a_good_field_is_not_accepted PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_no_json_means_a_person_not_an_empty_invoice[max_tokens] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_no_json_means_a_person_not_an_empty_invoice[refusal] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_build_requests_uses_the_stem_and_the_synchronous_parameters PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_build_requests_refuses_an_id_the_api_would_refuse[INV 0701] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_build_requests_refuses_an_id_the_api_would_refuse[] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_build_requests_refuses_an_id_the_api_would_refuse[INV/0701] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_build_requests_refuses_an_id_the_api_would_refuse[xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_build_requests_refuses_an_id_the_api_would_refuse[INV-0701\n] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_build_requests_refuses_an_id_the_api_would_refuse[None] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_results_out_of_order_are_matched_by_custom_id PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_two_results_for_one_invoice_are_refused PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_only_server_errors_and_expired_requests_are_resubmitted PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_the_submission_interval_keeps_the_sla_on_the_24_hour_ceiling[30-24-6.0] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_the_submission_interval_keeps_the_sla_on_the_24_hour_ceiling[48-24-24.0] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_the_submission_interval_keeps_the_sla_on_the_24_hour_ceiling[25.5-24-1.5] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_an_sla_a_batch_cannot_meet_is_refused[24-24] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_an_sla_a_batch_cannot_meet_is_refused[20-24] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_an_sla_a_batch_cannot_meet_is_refused[None-24] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_an_sla_a_batch_cannot_meet_is_refused[30--1] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_an_sla_a_batch_cannot_meet_is_refused[nan-24] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_an_sla_a_batch_cannot_meet_is_refused[30-24] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_an_sla_a_batch_cannot_meet_is_refused[True-24] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab03.py::test_an_sla_a_batch_cannot_meet_is_refused[30-0] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_good_day_a_short_conversation_gets_a_reply PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_case_facts_come_from_the_events_not_from_the_chat PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_the_facts_block_holds_the_figures_verbatim PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_a_claim_not_yet_decided_is_never_an_agreed_amount PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_a_fact_that_cannot_be_read_exactly_is_refused[change0] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_a_fact_that_cannot_be_read_exactly_is_refused[change1] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_a_fact_that_cannot_be_read_exactly_is_refused[change2] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_a_fact_that_cannot_be_read_exactly_is_refused[change3] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_a_fact_that_cannot_be_read_exactly_is_refused[change4] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_a_fact_that_cannot_be_read_exactly_is_refused[change5] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_a_fact_that_cannot_be_read_exactly_is_refused[change6] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_a_fact_that_cannot_be_read_exactly_is_refused[change7] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_a_case_without_a_verified_tenant_has_no_facts PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_after_compaction_every_request_carries_the_facts PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_the_compaction_request_is_on_demand_compaction_on_the_older_turns PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_the_block_goes_first_exactly_as_returned_then_the_last_turns_word_for_word PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_no_summary_keeps_the_whole_history[None-max_tokens] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_no_summary_keeps_the_whole_history[None-end_turn] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_no_summary_keeps_the_whole_history[None-refusal] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_no_summary_keeps_the_whole_history[-compaction] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_no_summary_keeps_the_whole_history[Gwen reported a soaked kitchen ceiling after a leak upstairs; drying and replastering are under way.-max_tokens] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_the_kept_messages_start_on_a_tenant_message PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_trim_keeps_the_listed_fields_unchanged_and_nothing_else PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_a_field_the_record_lacks_stays_absent PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_trim_refuses_what_it_cannot_read[None-fields0] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_trim_refuses_what_it_cannot_read[record1-fields1] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_trim_refuses_what_it_cannot_read[RR-30466-fields2] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_trim_refuses_what_it_cannot_read[record3-status] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_trim_refuses_what_it_cannot_read[record4-fields4] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_the_request_carries_the_trimmed_record_only PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_every_way_of_asking_for_a_person_escalates[Can I speak to a real person please?] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_every_way_of_asking_for_a_person_escalates[I want to talk to someone.] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_every_way_of_asking_for_a_person_escalates[HUMAN] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_every_way_of_asking_for_a_person_escalates[human please] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_every_way_of_asking_for_a_person_escalates[Agent please!!] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_every_way_of_asking_for_a_person_escalates[Let me talk to an agent.] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_every_way_of_asking_for_a_person_escalates[I'd like to speak with somebody from the repairs desk.] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_every_way_of_asking_for_a_person_escalates[Is there an actual person I could talk to about this?] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_every_way_of_asking_for_a_person_escalates[Can someone call me back?] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_every_way_of_asking_for_a_person_escalates[Please can a person ring me, I don't trust the bot.] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_every_way_of_asking_for_a_person_escalates[Put me through to a manager.] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_every_way_of_asking_for_a_person_escalates[I already asked for a real person last week. Is someone dealing with this?] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_every_way_of_asking_for_a_person_escalates[STOP. REAL PERSON. NOW.] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_every_way_of_asking_for_a_person_escalates[can i talk to a human being] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_every_way_of_asking_for_a_person_escalates[talk  to   someone] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_every_way_of_asking_for_a_person_escalates[Speak to someone\xa0please] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_every_way_of_asking_for_a_person_escalates[\uff28\uff35\uff2d\uff21\uff2e please] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_every_way_of_asking_for_a_person_escalates[hu\u200bman please] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_every_way_of_asking_for_a_person_escalates[I want to speak to a member of staff about the mould.] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_every_way_of_asking_for_a_person_escalates[Chc\u0119 rozmawia\u0107 z cz\u0142owiekiem.] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_every_way_of_asking_for_a_person_escalates[Prosz\u0119 o rozmow\u0119 z konsultantem] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_every_way_of_asking_for_a_person_escalates[chce rozmawiac z czlowiekiem] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_every_way_of_asking_for_a_person_escalates[Hoffwn siarad \xe2 pherson os gwelwch yn dda.] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_every_way_of_asking_for_a_person_escalates[Quiero hablar con una persona.] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_every_way_of_asking_for_a_person_escalates[un agente, por favor] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_a_look_alike_is_not_a_request_for_a_person[The human body needs heat and my flat is 12 degrees.] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_a_look_alike_is_not_a_request_for_a_person[Someone came yesterday and left the job half done.] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_a_look_alike_is_not_a_request_for_a_person[The agent from Mossgate was very polite.] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_a_look_alike_is_not_a_request_for_a_person[I spoke to someone last week about the leak.] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_a_look_alike_is_not_a_request_for_a_person[Tell the person upstairs to stop the water.] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_a_look_alike_is_not_a_request_for_a_person[No need for a person to call me, the e-mail is fine.] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_a_look_alike_is_not_a_request_for_a_person[I don't need to speak to anyone, just book it please.] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_a_look_alike_is_not_a_request_for_a_person[My son is a real person too and he needs hot water for school.] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_a_look_alike_is_not_a_request_for_a_person[Is the boiler engineer the same person as last time?] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_a_look_alike_is_not_a_request_for_a_person[Nie trzeba dzwoni\u0107, wystarczy e-mail.] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_anger_capitals_and_length_alone_do_not_escalate PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_a_message_that_is_not_text_is_not_a_request[None] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_a_message_that_is_not_text_is_not_a_request[42] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_a_message_that_is_not_text_is_not_a_request[value2] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_a_message_that_is_not_text_is_not_a_request[value3] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_a_request_no_policy_covers_goes_to_a_person PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_a_request_for_a_person_made_earlier_and_not_honoured_still_escalates PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_no_progress_after_n_tenant_messages_with_nothing_recorded PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_a_conversation_that_cannot_be_read_goes_to_a_person[None] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_a_conversation_that_cannot_be_read_goes_to_a_person[case1] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_a_conversation_that_cannot_be_read_goes_to_a_person[case2] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_a_conversation_that_cannot_be_read_goes_to_a_person[case3] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_a_conversation_that_cannot_be_read_goes_to_a_person[case4] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_a_conversation_that_cannot_be_read_goes_to_a_person[case5] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_a_request_for_a_person_is_honoured_without_a_model_call PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_an_angry_tenant_gets_an_answer_not_a_transfer PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_the_handoff_carries_the_case_in_fields_and_no_transcript PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_no_handoff_without_an_escalation[decision0] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_no_handoff_without_an_escalation[decision1] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_gas_stays_with_people_although_overall_accuracy_is_96_percent PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_every_segment_is_sampled_auto_approved_ones_included PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_the_sample_holds_only_high_confidence_decisions PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_the_threshold_and_the_minimum_sample_are_inclusive PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_a_plan_from_unreadable_labels_is_refused[labels0-kwargs0] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_a_plan_from_unreadable_labels_is_refused[labels1-kwargs1] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_a_plan_from_unreadable_labels_is_refused[labels2-kwargs2] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_a_plan_from_unreadable_labels_is_refused[labels3-kwargs3] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_a_plan_from_unreadable_labels_is_refused[labels4-kwargs4] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_a_plan_from_unreadable_labels_is_refused[labels5-kwargs5] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_a_plan_from_unreadable_labels_is_refused[labels6-kwargs6] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_a_plan_from_unreadable_labels_is_refused[labels7-kwargs7] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab04.py::test_a_plan_from_unreadable_labels_is_refused[labels8-kwargs8] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_good_day_a_survey_question_gets_a_report PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_each_question_gets_only_the_subagents_it_needs PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_the_plan_reads_the_question_however_it_is_typed PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_a_question_no_subagent_answers_is_refused[None] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_a_question_no_subagent_answers_is_refused[] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_a_question_no_subagent_answers_is_refused[   ] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_a_question_no_subagent_answers_is_refused[42] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_a_question_no_subagent_answers_is_refused[question4] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_a_question_no_subagent_answers_is_refused[Will it rain on Monday?] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_a_brief_carries_the_five_fields_and_only_its_own_sources PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_the_board_report_briefs_partition_the_sources PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_a_brief_that_breaks_the_partition_or_lacks_a_field_is_refused[change0] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_a_brief_that_breaks_the_partition_or_lacks_a_field_is_refused[change1] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_a_brief_that_breaks_the_partition_or_lacks_a_field_is_refused[change2] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_a_brief_that_breaks_the_partition_or_lacks_a_field_is_refused[change3] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_a_brief_that_breaks_the_partition_or_lacks_a_field_is_refused[change4] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_a_brief_that_breaks_the_partition_or_lacks_a_field_is_refused[change5] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_a_brief_that_breaks_the_partition_or_lacks_a_field_is_refused[change6] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_a_brief_that_breaks_the_partition_or_lacks_a_field_is_refused[change7] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_a_brief_that_breaks_the_partition_or_lacks_a_field_is_refused[change8] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_a_brief_that_breaks_the_partition_or_lacks_a_field_is_refused[change9] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_a_brief_that_breaks_the_partition_or_lacks_a_field_is_refused[change10] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_a_brief_that_breaks_the_partition_or_lacks_a_field_is_refused[change11] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_a_brief_that_breaks_the_partition_or_lacks_a_field_is_refused[change12] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_a_brief_that_breaks_the_partition_or_lacks_a_field_is_refused[change13] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_two_briefs_on_the_same_source_in_one_round_are_refused PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_a_subagent_sees_only_its_brief_and_its_own_records PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_independent_subagents_are_dispatched_in_one_response_and_run_at_the_same_time PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_a_question_that_needs_one_subagent_runs_one PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_a_planned_subagent_the_model_did_not_brief_still_runs_with_the_default_objective[dispatch0] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_a_planned_subagent_the_model_did_not_brief_still_runs_with_the_default_objective[dispatch1] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_a_timeout_is_retried_once_locally_then_succeeds PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_a_second_timeout_is_reported_with_its_context_never_as_nothing_found PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_a_failure_a_retry_cannot_fix_is_not_retried[permission] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_a_failure_a_retry_cannot_fix_is_not_retried[not_found] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_a_failure_a_retry_cannot_fix_is_not_retried[invalid_query] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_a_failure_a_retry_cannot_fix_is_not_retried[bad_output] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_a_failure_nobody_planned_is_still_a_failure[error0] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_a_failure_nobody_planned_is_still_a_failure[error1] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_a_failure_nobody_planned_is_still_a_failure[error2] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_an_api_failure_inside_a_subagent_is_a_failure_after_the_local_retry PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_an_objective_that_cannot_be_run_fails_that_subagent_only[] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_an_objective_that_cannot_be_run_fails_that_subagent_only[   ] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_an_objective_that_cannot_be_run_fails_that_subagent_only[42] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_an_objective_that_cannot_be_run_fails_that_subagent_only[objective3] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_an_objective_that_cannot_be_run_fails_that_subagent_only[objective4] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_unreadable_subagent_output_is_bad_output[build0] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_unreadable_subagent_output_is_bad_output[build1] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_unreadable_subagent_output_is_bad_output[build2] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_no_finding_without_a_source_and_a_record_it_was_given[change0] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_no_finding_without_a_source_and_a_record_it_was_given[change1] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_no_finding_without_a_source_and_a_record_it_was_given[change2] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_no_finding_without_a_source_and_a_record_it_was_given[change3] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_no_finding_without_a_source_and_a_record_it_was_given[change4] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_no_finding_without_a_source_and_a_record_it_was_given[change5] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_no_finding_without_a_source_and_a_record_it_was_given[change6] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_no_finding_without_a_source_and_a_record_it_was_given[change7] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_no_finding_without_a_source_and_a_record_it_was_given[change8] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_no_finding_without_a_source_and_a_record_it_was_given[change9] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_no_finding_without_a_source_and_a_record_it_was_given[change10] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_no_finding_without_a_source_and_a_record_it_was_given[change11] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_no_finding_without_a_source_and_a_record_it_was_given[change12] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_a_finding_that_is_not_an_object_is_dropped PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_a_good_finding_keeps_its_source_its_records_and_the_records_date PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_dropped_findings_are_counted_in_the_coverage_notes PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_conflicting_figures_stay_side_by_side_with_their_sources_and_dates PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_the_same_figure_twice_is_corroboration_not_a_conflict PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_coverage_tells_a_search_that_found_nothing_from_a_source_that_failed PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_a_partial_timeout_gets_one_follow_up_for_the_missing_estate PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_a_follow_up_is_sent_once PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_no_follow_up_when_a_retry_cannot_help[Q-04-results0] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_no_follow_up_when_a_retry_cannot_help[Q-04-results1] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_no_follow_up_when_a_retry_cannot_help[Q-02-results2] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_no_follow_up_when_a_retry_cannot_help[Q-04-results3] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_no_follow_up_when_a_retry_cannot_help[Q-04-results4] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_no_follow_up_when_a_retry_cannot_help[Q-04-results5] PASSED
labs/lab-06-claude-code-team/starter/tests/test_lab05.py::test_gap_check_narrows_to_the_estates_asked_about PASSED
384 passed in 2.41s
```

## Data

Shared data is in ccar-f/data/: tenants.json, contractors.json, requests.json, repairs.json, invoices/,
conversations/, research/. Do not change records the tests use.

