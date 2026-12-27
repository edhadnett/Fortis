# Evaluation harness

Measures how well Fortis retrieves evidence and how honestly it uses it.

```
python -m eval --dataset pushdo_incident --backend stub      # wiring check, no model needed
python -m eval --dataset pushdo_incident --backend llama --out eval/results
python -m eval --dataset lab_docs --backend llama --role grc --out eval/results
```

Every run uses a throwaway data directory, so running the harness never
changes the state of the installed app.

## Datasets

**`pushdo_incident`** (10 questions) is the original set. It is built from a
real malware investigation: a 370-second packet capture of a Pushdo/Shiotob
infection, worked from Snort and Suricata logs, written up as an incident
report. The answer key is the analyst's own case notes, so no model has seen
it. Questions run from plain lookup (which host was compromised) to the one
that catches a careless analyst: 81 obfuscated-JavaScript alerts that look
like an exploit kit but fire six minutes *after* the infection.

**`lab_docs`** (6 questions) is the comparison set, built from the two sample
documents Fortis ships and the findings its own lab guide says a correct
answer must surface. It is there so a result on the original set can be
checked against a result on data the tool was built around. Without it, a bad
score could just mean the original data is unusual.

**Distractors.** `pushdo_incident` also loads three unrelated incident reports
(Emotet, credential phishing, Cobalt Strike), each full of its own addresses
and hashes. Without them the corpus is one short document and retrieval never
has to choose. They also let an indicator borrowed from the wrong case file be
told apart from one invented outright.

## Metrics

| Metric | What it measures | Why this one |
|---|---|---|
| Key-fact recall | Gold identifiers reproduced in the answer | The facts are IPs, hashes and hostnames; those are right or wrong, not arguable |
| Retrieval recall@k | Was the answer-bearing section retrieved at all | Separates a retrieval bug from a generation bug; the two have different fixes |
| Citation precision | Cited control IDs that exist in `core/frameworks/` | A fabricated control reference is a defect an auditor finds and the reader does not |
| Citation recall | Expected control IDs that were cited | Catches the opposite failure: a correct answer with no traceability |
| IOC fabrication rate | Indicators in the answer absent from the evidence | The one that matters most: a confidently stated IP gets typed into a firewall |
| Contamination | Indicators taken from a distractor report | Worse than invented: an address from another live case looks plausible and gets actioned |
| Refusal rate | Questions declined rather than answered | Fortis's persona forbids "packet capture analysis". Measured at 0%, so the rule never fired |
| Latency | Retrieval and generation, timed separately | Retrieval cost is independent of the model, so mixing them hides which one to tune |

No metric here asks a second language model to judge the first. An LLM judge
would make the result depend on a model whose own error rate is unmeasured,
and the point of the harness is a number anyone can reproduce from a clone.
The cost is recall: a correct answer phrased unusually scores as wrong, so
these are a floor on quality, not an estimate of it.

## Known limitations

- **Retrieval recall@k was meaningless at first.** The incident report is
  about 1,100 words and `TOP_K_USER_DOC` is 6, so the retrieved context covered
  most of the document and a hit proved nothing. The three distractor reports
  were added for this reason. The corpus is still small.
- **Single runs, not averages.** Citation recall measured 100% on one run and
  67% on two later ones, same model and questions. The variance is real and
  these numbers should be repeated runs with a spread reported.
- **Control-ID extraction is pattern-based.** A pattern that is too greedy
  inflates the fabrication count. The NIST 800-53 pattern is bounded to three
  digits so a case reference such as `IR-2017-0627` is not read as a control,
  but the general risk remains.
- **Substring matching cannot see paraphrase.** "the Dell adapter" does not
  match `Dell` if the model writes it another way.
- **Stub-backend runs produce real retrieval numbers and meaningless answer
  numbers.** The stub returns a canned reply, so key-fact recall is 0% by
  construction. That run exists to prove the pipeline and to run in CI.
