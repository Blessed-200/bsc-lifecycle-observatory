# Cash and censoring replay for a USD 100 shadow scenario
This is an offline bookkeeping layer. It is not a feed, quote estimator, transaction signer, execution simulator, or evidence of profitability. It accepts already normalized USD cents with a declared valuation basis; converting BNB inputs and exits requires independently timestamped prices not provided by this layer. A synthetic fixture is not a market cohort.

Each intent reserves principal plus fee budget when its signal is already observable and sufficient free cash exists. A pending close does not recycle the reserve or become a zero-cost exit. A known close can fund only a strictly later entry (equal timestamps are ambiguous). After a recorded attempted sale fails, this stress convention marks the position at zero recoverable cash, not proof that eventual resale is impossible. A failed entry returns unused principal and charges actual fees. No arbitrary choice of USD valuation, and no PnL is published for a pending scenario beyond the known realized amount.

Input: JSON object with currency USD, explicit valuation_basis, asof_ms, and intents matching the dataclass in the script. The fee field is the combined reserved budget; terminal cash is proceeds after modeled price impact and token tax but before the separately supplied fees. An upstream layer must substantiate those inputs and distinguish verified and modeled execution. The script reports the largest simultaneous reserve, available cash, realized cash PnL, and unresolved positions, not mark-to-market equity or strategy ROI.

```sh
python experiments/replay_capital.py scenario.json
python -m unittest discover -s experiments -p test_replay_capital.py -v
```

Eight synthetic controls passed, including overlapping entries, later reuse of cash, timestamp ties, two revert types, an unknown exit, duplicate identity, excess fees and signal look-ahead. For example, two overlapping USD 61 commitments cannot both enter with USD 100 cash. No verified market cohort was loaded because production continuity remains unverified; this is not a shadow session completion.
