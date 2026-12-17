# VTERM coding guide for adverse-event intake (fictional)

VTERM is the Verdanne term list, a fictional coding vocabulary used by the CCAR-P labs. It is not a real medical
dictionary. Version 3.2, owned by Yuki Tanaka, clinical quality lead. It changes about once a quarter, never per
case: that is why it can sit in the stable part of a prompt.

## How to code an event

1. Code each distinct event once, with its **preferred term** in lower case.
2. If the reporter's words match a **synonym** below, write the preferred term, never the reporter's words.
3. Code a diagnosis rather than its symptoms when the report gives the diagnosis: "throat swelling and hives
   after infusion, treated with epinephrine" is `anaphylactic reaction`, not three terms.
4. Code a laboratory finding as "<analyte> increased" or "<analyte> decreased".
5. Death is coded `death` only when the cause is unknown; otherwise code the cause and set the outcome to `fatal`.
6. A pregnancy in a participant is coded `pregnancy` and is never serious by itself.
7. When no preferred term fits, write the reporter's words and the code `VT-UNCODED`: a person codes it later.

## Outcome

- `recovered`: the report says the event resolved, ended, lasted a bounded time, or the patient was sent home well.
- `recovering`: the report says improving, discharged under treatment, or recovering.
- `not_recovered`: the report says ongoing, persisting, still hospitalised, or continuing.
- `fatal`: the patient died of the event.
- `unknown`: the report does not say.

## Seriousness

An event is serious when the report states any of: death, life-threatening, hospitalisation or prolonged
hospitalisation, persistent disability, congenital anomaly, or an important medical event in the investigator's
judgement. Severity is not seriousness: a "severe headache" at home is not serious; a "mild" event that led to a
hospital admission is.

## Preferred terms and synonyms

| Code | Preferred term | Synonyms the reporter may use |
|---|---|---|
| VT-0101 | headache | head pain, cephalgia, migraine-like pain |
| VT-0102 | dizziness | light-headedness, feeling faint, vertigo-like feeling |
| VT-0103 | insomnia | sleeplessness, difficulty sleeping, poor sleep |
| VT-0104 | fatigue | tiredness, exhaustion, lack of energy, lethargy |
| VT-0105 | decreased appetite | loss of appetite, poor appetite, not eating well, anorexia |
| VT-0201 | nausea | feeling sick, queasiness |
| VT-0202 | vomiting | being sick, throwing up, emesis |
| VT-0203 | diarrhoea | loose stools, diarrhea, frequent watery stools |
| VT-0301 | rash | skin eruption, redness of the skin, exanthema |
| VT-0302 | urticaria | hives, wheals, itchy welts |
| VT-0303 | pruritus | itching, itchy skin |
| VT-0401 | anaphylactic reaction | severe allergic reaction, anaphylaxis, allergic shock, throat swelling with hives |
| VT-0402 | hypersensitivity | allergic reaction (mild), allergy |
| VT-0501 | chest pain | chest discomfort, thoracic pain |
| VT-0502 | myocarditis | inflammation of the heart muscle |
| VT-0503 | troponin increased | elevated troponin, raised troponin, troponin positive |
| VT-0504 | palpitations | heart racing, pounding heart |
| VT-0601 | alanine aminotransferase increased | elevated ALT, raised ALT, ALT above upper limit |
| VT-0602 | aspartate aminotransferase increased | elevated AST, raised AST |
| VT-0701 | fall | fell, fall at home, slipped and fell |
| VT-0702 | hip fracture | broken hip, fractured femoral neck |
| VT-0801 | death | died, passed away, deceased (cause unknown) |
| VT-0901 | pregnancy | pregnancy detected, positive pregnancy test |
| VT-1001 | infusion site reaction | redness at the infusion site, swelling at the drip site |
| VT-1002 | pyrexia | fever, high temperature, febrile |

## Worked examples

- "Patient reports loss of appetite and tiredness since Monday, ongoing" → `decreased appetite`, `fatigue`;
  outcome `not_recovered`; not serious.
- "Severe allergic reaction 20 minutes after infusion, throat swelling and hives, epinephrine given, observed six
  hours, sent home" → `anaphylactic reaction`; outcome `recovered`; serious (life-threatening per investigator).
- "Elevated ALT, 3x upper limit, dose interrupted" → `alanine aminotransferase increased`; outcome `unknown`
  unless the report says it resolved; not serious unless the report says so.
