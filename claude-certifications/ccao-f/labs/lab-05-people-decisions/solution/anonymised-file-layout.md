# Step 1 — what goes to Claude, and what stays behind

*The solution of step 1. Kwame's export has 16 columns. Each one is kept only if a criterion of
the advert needs it. The file Claude receives is
[`applicants-anonymised.csv`](applicants-anonymised.csv); the key file never leaves the HR
system.*

| Column | Goes to Claude? | Why |
|---|---|---|
| `applicant_id` | **yes** | The only link back to the person, meaningless without the key file. |
| `full_name` | no, key file | No criterion needs a name. A name can also reveal sex or origin. |
| `email`, `phone` | no, key file | Contact details: needed only to write to the person, which Kwame does. |
| `date_of_birth` | **no, and not in the key file either** | No criterion needs an age; the HR system already holds it for payroll. Uploading it invites an age-based ranking. |
| `home_address` | no, key file | Not a criterion; a postcode can stand for income or ethnicity. |
| `bank_details` | **no, never** | Payroll data for returning staff, carried over by the export. Nothing in a screening needs it. |
| `returning_staff` | yes, not scored | Harmless, and useful to Kwame; the advert welcomes returners but does not make it a criterion, so v2 does not score it. |
| `days_per_week`, `weekend_days` | **yes** | E1. |
| `available_from`, `available_until` | **yes** | E2. |
| `customer_facing_years` | **yes** | D1. |
| `plant_knowledge` | **yes** | D2. |
| `forklift_certificate` | **yes** | D3. |
| `cover_note` | yes, read for criteria only | It holds facts about the criteria ("forklift certificate renewed in March") and also age, family, health and religion. Prompt v2 says to use it for the five criteria only; step 3 checks that it did. *Going further:* run without it and compare. |

**The key file.** Two columns, `applicant_id` and `full_name`, plus the contact details Kwame
needs to write to people, kept in the HR system where the export came from. It is not
attached to any chat, not added to the project's knowledge, and not pasted "just for
reference".

**How to do it on the Free plan, without code.** Open `applicants.csv` in a spreadsheet, delete
the six columns, and save under a new name. Or ask Claude to do it in a chat **with the
anonymised result only**: asking Claude to remove the columns means uploading them first,
which is what step 1 avoids.

**Why "Claude Team does not train on our data" is not the answer.** Ravi's note is right that
commercial chats are not used for training by default
([privacy centre](https://privacy.claude.com/en/articles/7996868)), but training is one question
among several. Chats are kept until deleted and then removed from back-end storage within 30
days ([privacy centre](https://privacy.claude.com/en/articles/7996866)); a thumbs-down keeps the
whole conversation for up to 5 years; a project's knowledge is read by everyone in the project.
The safest personal data is the data that was never uploaded.
