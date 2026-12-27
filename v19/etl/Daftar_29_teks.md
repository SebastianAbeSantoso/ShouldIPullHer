# The 29 effect overrides in v19

Claude reviewed 28 disagreements and one shared omission on 24 December. On 27 December, Abe kept those decisions after the three-model vote matched 83 of 96 reference effects. The overrides matched 92. Claude also wrote the reference list.

Abe hasn’t verified the individual entries. To check one, find the description in the game or in `inputs/base/2026-12-19/`. Compare the recipient, effect and amount.

## Eight cases where v19 differs from Qwen4 35B

| Record | Source description | Qwen3.5 9B | Qwen4 35B | Stored in v19 |
| --- | --- | --- | --- | --- |
| Argos, Skill | "Increases Glacies DMG taken by 5% for 50s", later 10% | Enemies take more Glacies damage | Enemies have less Glacies resistance | Qwen3.5 9B |
| Morgane, Ultimate | The team gets Truth Undenied: "Amplifies DMG by 12% for 50s" | The team deals 12% more, plus two wrong lines about enemies | Enemies take 12% more | Qwen3.5 9B, without the two wrong lines |
| Red Rose, P2 | The team ignores "10% of the enemy's DEF" for 50s | 10% less DEF | "Other", 10% | Qwen3.5 9B |
| Gucia, P6 | "Allows Gucia's Skills and Ultimate to ignore 18% of the enemy's Alba RES" | Nothing for others | Enemies have 18% less Alba resistance | Qwen3.5 9B, only Gucia benefits |
| Cynthia II, P2 | Her Ultimate keeps applying Sweetness Overload to enemies. Her Basic Attack's text says what that is: 15% more damage taken for 40s | "Other", with no amount | Nothing | Override, enemies take 15% more |
| Morgane, P3 | The team gets Truth Undenied. Her Ultimate's text says what that is: 12% more damage for 50s | "Other", with no amount | "Other", with no amount | Override, the team deals 12% more |
| Morgane, P2 | "Increases the Resonance RES Penetration" of the team by 7.5% for 50s | Resonance up 7.5% | Resonance resistance up 7.5% | Override, Resonance resistance down 7.5% |
| Gratia, Skill | "granting a shield to all characters in the team for 50s" | Nothing | Nothing | Override, a shield for the team |

## The 21 cases where v19 uses Qwen4 35B

| Record | Qwen3.5 9B | Qwen4 35B and v19 |
| --- | --- | --- |
| Gratia, Ultimate | Team: 8% more Glacies damage | Team: 8% more damage of any kind |
| Gucia, Ultimate | Team: 8% more Alba damage | Team: 8% more damage of any kind |
| Susan, Tactical Assault | Team: 8% more Gravitas damage | Team: 8% more damage of any kind |
| Red Rose, Skill | Team: 20% more Ignis damage | Team: 20% more damage of any kind |
| Red Rose, Ultimate | Team: CRIT DMG up 40%, Ignis only | Team: CRIT DMG up 40%, any element. The extra 1% per 100 ATK is left out |
| Cynthia II, Basic Attack | Enemies take 15% more Alba damage | Enemies take 15% more damage of any kind |
| Firtho, Skill | Team: ATK up 1.5%, Radiatio only, and healing | Team: ATK up 1.5% and healing |
| Feys, Skill | Team: a Gravitas shield | Team: a shield |
| Feys, P1 | Team: HP up | Team: healing |
| Argos, P5 | Team: 15% more damage | Team: 15% more Glacies damage |
| Bentham, P5 | Team: 15% more damage | Team: 15% more Glacies damage |
| Tinsley, P5 | Team: 15% more damage | Team: 15% more Alba damage |
| Susan, P3 | Team: 14% more damage | Team: 14% more Skill damage |
| Gucia, P1 | Team: CRIT up 24% | Team: Resonance CRIT up 24% |
| Gratia, P1 | Nothing for others | Team: 20% stronger shield |
| Grimm, Skill | 5% more Fulmen damage for all teammates | 5% more Fulmen damage for one teammate |
| The Empty Armour Mystery | Nothing for others | One teammate: ATK up 5 to 10% |
| Cinderella, Ultimate | Enemies take more Ignis damage | Nothing for others: it's Cinderella's own attack |
| Cinderella, P6 | Enemies have 55% less DEF | Nothing for others: only Cinderella's own attacks |
| Grimm, P6 | 50% more Basic Attack damage, on enemies | Nothing for others: Grimm's own attack |
| The Cinderella Mystery | Enemies take less damage | Nothing for others: the wearer deals more |

## Using Qwen4 35B for every disagreement

Run `python build.py --settle qwen4-35b` to compare the saved responses without the overrides. This uses no API calls.

The eight entries in the first table change. Matches with the reference list fall from 92 to 85 of 96. Morgane’s Ultimate and P3 lose their `BOOSTS_TEAM` edges, leaving 32 instead of 34. Gratia’s shield and Cynthia II’s 15% bonus disappear. The new extraction also misclassifies Gucia’s P6. The passages, vectors and other edges stay the same.

A retrieval check on 79 practice questions changed the text sent to Qwen in 28 cases, usually because different passages fit the token budget. The number of required facts retrieved stayed the same. This check stopped before generation.

| Questions | Changed prompts | Required facts in v19 | Required facts with Qwen4 35B |
| --- | ---: | ---: | ---: |
| 15 decisions | 2 | 59 of 73 | 59 of 73 |
| 16 plain facts | 3 | 21 of 21 | 21 of 21 |
| 48 two-link questions | 23 | 49 of 84 | 49 of 84 |

The check used a substitute search implementation and some substitute reranker scores. A T4 run with the full retrieval pipeline would be needed to confirm the counts.
