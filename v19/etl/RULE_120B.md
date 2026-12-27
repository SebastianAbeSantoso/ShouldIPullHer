# Voting protocol for Nemotron 3 Super 120B

The protocol below predates the vote. On 27 December 2026 at 12:15 PM, the vote matched 83 of 96 reference effects. The minimum was 85, so Abe kept the v19 overrides. See [the comparison](ETL.md).

## What it replaces

In 28 of the 291 texts Qwen3.5 9B and Qwen4 35B disagree about what others receive. A third model reads those 28 and a fixed rule counts the votes. No Claude and no hand-written effect takes part. Gratia's Skill, where both missed the team shield, isn't one of the 28, so that shield stays missed.

## The third reader

Nemotron 3 Super 120B (`nvidia/nemotron-3-super-120b-a12b`, open weights) through OpenRouter. It isn't the RAGAS judge, which is Nemotron 3.5 Super 120B. That one is the only 120B Nemotron that Abe's NVIDIA key listed on Dec 24, so the vote needs OpenRouter.

- Same prompt, answer format, temperature (0.2), top_p (0.95) and seed (17) as the other two, reasoning off.
- One reply per text. A second try, with seed 43, happens only when the first isn't valid JSON or is cut off. The first valid reply counts, whatever it says.
- If the host refuses the fixed answer format, the script asks for plain JSON instead. If no host takes every setting, hosts may skip one, such as the seed. The saved file records both.

## The vote, per text

1. Only effects for someone other than the character itself are voted on. The character's own effects come from Qwen4 35B.
2. An effect has a vote only if its quote and numbers are really in the text. Code checks that.
3. Two effects are the same when the receiver, what changes, the direction, the element and the first number are the same. The upgrade rank comes from the catalog, so it is always the same. Trigger, duration and stacks are free sentences and aren't compared.
4. An effect that two or three models give is kept, in Qwen4 35B's words, or else in Qwen3.5 9B's.
5. The effects left over are put together when their quotes overlap in the text, because then they are about the same sentence.
   - If only one model has something there, it is dropped.
   - If two or three models each say something different, Qwen4 35B's version is kept. If Qwen4 35B has nothing there, nothing is kept.
6. If the 120B gives no valid reply for a text, Qwen4 35B's reading of that text counts.

## What gets reported

- Team effects right out of the 96 in `check/graph_team_effects.csv`: 73 for Qwen3.5 9B, 85 for Qwen4 35B and 92 with Claude's 29 choices. **Those 96 were also read by Claude**, so the number says how close a reading is to Claude's.
- Every text where the vote ends up different from the data in use now.
- The build run twice, with the hashes compared.

If the vote gets fewer than 85, a plain "follow Qwen4 35B" would be closer to that list and also needs no hand. Then Abe chooses before anything is frozen.

## Cost

About 18,000 tokens in and 4,000 out for the 28 texts, counted from the saved replies of Qwen4 35B. At the listed price of about $0.10 and $0.50 per million that is roughly half a US cent. The script stops at 5 cents, and doesn't start with less than $0.30 on the account, so $0.25 stays.
