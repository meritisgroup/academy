# ADR-003 self-check

Read your ADR once against each line. Answer yes or no; a "sort of" is a no. Nothing here is graded: the rubric
tells you what a reader who was not there needs.

| # | Criterion | Yes / no |
|---|---|---|
| 1 | The context has numbers: the 12 samples, how many came back right with the spike, which fields failed and how often, and the volume (600 a month, the backlog, the 30 hours). | |
| 2 | It separates what the schema guarantees (shape, absence, a way out of the enum) from what only code can check (sums, VAT, dates, values on the invoice), and names one thing neither checks (the category). | |
| 3 | The retry policy is stated with its limits: once, with the document, the output and the errors; never for a value the invoice does not show; and what a retry did wrong in your measurement, if anything. | |
| 4 | It says where the extraction rules live (schema descriptions, prompt, code) and backs it with a measurement: your v1 against the schema alone, in invoices right and in cost, whichever came out ahead, and what that means for keeping the prompt. | |
| 5 | Forcing a tool is considered and its failure named (a 400 on Sonnet 5.5), and `output_config.format` is the choice. | |
| 6 | The model and the API mode are decided with costs per night or per month for each option, and the batch's 24-hour ceiling is set against the 30-hour SLA. | |
| 7 | The decision can be checked in the code: a reader knows to open `kestrel/invoices.py`, `prompts/extract_v1.txt` and `kestrel/batch.py`. | |
| 8 | "How we will know it was wrong" names signals that can be counted, with a threshold and a date. | |

## A good paragraph

This is what criterion 6 looks like when it is met:

> **Synchronous or Batches.** One invoice is about 2,850 input and 320 output tokens on Haiku 5.5: 600 cost $0.27
> synchronous and $0.13 as a batch; on Sonnet 5.5, $5.34 and $2.67. The model choice is worth a factor of twenty; the
> batch discount, a factor of two. A batch may take up to 24 hours (ours took 1 min 35 s), so under the 30-hour SLA a batch must
> be submitted at least every 6 hours. We send December's backlog as one batch tonight, and run the 30 daily
> invoices synchronously: a batch would save under $0.15 a month there and add a six-hourly job.

What makes it good: it prices every option with measured tokens, it uses the ceiling, not the typical time, for
the SLA, and it says which saving is worth the complexity.
