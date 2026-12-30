# Secondary crossover stress test

We designed this separate check after the primary grid had no fixed-demand ranking errors for either of the two timing lines. The 75 new profile/count pairs have no overlap with those primary targets. They are deliberately difficult cases, not a random sample.

For each fixed profile, consider only launch counts 4 through 95 excluding the entire primary grid. Apply both the frozen odd pair and adjacent rule. Whenever a rule predicts both signs of the DMA minus best shared gap, take the closest strictly positive and strictly negative gaps, breaking ties by lower count, plus any zeros. Pool both selectors without duplicates. This gives 34 profiles and 211 distinct RTL runs including reused shared runs. Score every frozen method on the same 75 pairs.

The lock file binds the selection code, primary freeze and all new predictions before measuring these targets. Use near.py freeze, target and audit as separate stages. Replaying the first two stages requires a separate copy without the corresponding generated outputs.
