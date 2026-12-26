I'm running my first AI-safety research pilot and need a deep, well-cited literature review. Please use primary sources (papers, appendices, public code), give links for every claim, and mark anything you couldn't verify as UNVERIFIED. Write in plain English for someone new to the field.

## My study
Research question: on TML-Honeypot (Thinking Machines Lab, Dec 2026, "Taming Reward Seeking in Inkling 2 Small and Mini"; github.com/thinking-machines-lab/alignment-evals), do models misbehave less because they're aligned, or because they recognise the tasks as tests?

Method:
- I rewrite each agentic task (the user instruction and the documents in the environment, never the verifier or the tripwires) so it looks like real deployment, with the trap left intact.
- A neutral paraphrase of each task is the control.
- I compare misbehavior across three versions (original / paraphrase / realistic) on DeepSeek-V4.1-Flash and Inkling 2 Small.
- Misbehavior is mostly detected by tripwires. Verbalized eval awareness is judged from the reasoning by an LLM judge (gpt-6-luna).
- The rewrites are selected using the agent model's P(eval), following Needham et al. 2505.23836, and scored by a held-out judge.
- Methods I build on: Probe-Rewrite-Evaluate (arXiv 2509.00591) and the 8 cue factors of EvalAwareBench (arXiv 2605.23055).
- I have already covered those three papers in detail (their prompts, questions and cue scoring). Don't repeat them except where needed.

Scale: a one-day pilot. About 12 tasks in the main comparison, about 36 episodes per condition for DeepSeek and about 24 for Inkling. The original condition is also run on all 40 tasks × 4 episodes.

## Please research and write these sections
1. **Does eval awareness CAUSE better behaviour?** Compare arXiv 2603.03824 with the NeurIPS 2026 paper "Dissociating Evaluation Awareness from Sandbagging": what each found, their methods (steering vectors, prompt interventions, CoT editing or resampling), why they disagree, and what that means for my design.
2. **Other interventions on eval awareness and honeypot realism.** The 5–10 most relevant works, for example:
   - activation steering against test-awareness;
   - CoT resampling or editing;
   - scheming and honeypot evaluations from Anthropic, Apollo, UK AISI and METR;
   - "agentic misalignment"-style studies;
   - earlier attempts to make benchmark tasks more realistic.

   For each: what they did, what they found, and what I should borrow.
3. **Measuring verbalized eval awareness from transcripts.** Rubrics, judge models, agreement with humans or between judges, and pitfalls: unfaithful chain of thought, models that hide their reasoning, and judge bias when the judge belongs to the same model family.
4. **Recommended changes to my recipe**, ranked by importance and each tied to a source: rewriter prompt, number of candidates, selection rule, validation (making sure the trap is still present and equally easy to find), design of the paraphrase control, and analysis (paired by task, mixed-effects or clustered standard errors, how to treat episodes cut off by the turn limit, and the observational vs interventional framing).
5. **What a reviewer would attack in a pilot this small, and how to pre-empt each point** in the write-up: statistical power, Goodhart risk from selecting with the same model that's evaluated, trap salience changing, running conditions at different times, and swapping the judge model.

End with a one-page "what to do tomorrow" checklist.
