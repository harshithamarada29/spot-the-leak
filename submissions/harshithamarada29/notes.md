# Week 1 Notes

## Before and After Scores

1. Preprocessing before split:
   - Before (script-2.py): 0.9737 accuracy
   - After (script-10.py): 0.9737 accuracy
   - Fix: Used a Pipeline so the scaler is fitted only on training data.

2. Group leakage:
   - Before (script-7.py): 0.62 accuracy
   - After (script-12.py): 0.115 accuracy
   - Fix: Used GroupShuffleSplit to keep groups separate.

## Observations

1. Hardest leak to identify: Group leakage, because the issue depends on how related samples are split.
2. Most surprising result: The preprocessing leak and clean version produced the same accuracy.
3. The group-based split produced much lower accuracy than the random split.
4. Same-bar trading produced an unusually high return because it used information from the current bar.
5. No additional flaw types outside the nine specified categories were identified.

# Week 2 Notes

## 1. Benchmark Results

| Benchmark | Found | Missed | False alarms | Lines correct | Leaky scripts flagged | Clean scripts flagged |
|---|---:|---:|---:|---:|---:|---:|
| Own (13 scripts) | 10 | 0 | 0 | 10/10 | 9/9 | 0/4 |

The checker detected all 10 labelled flaws in my own benchmark.
All reported line numbers were correct, with no false alarms.

## 2. Detection Observations

### Flaw Types Detected
- future_info
- preprocessing_before_split
- tiny_eval_set
- best_of_many
- test_used_for_selection
- target_leakage
- group_leakage
- zero_costs
- same_bar_trading

All labelled flaw types in my own benchmark were detected.

### Limitations
- The checker relies on AST patterns and may miss semantically equivalent code written differently.
- Preprocessing detection mainly checks whether fitting happens before the train-test split.
- Target leakage detection focuses on including the target variable in feature construction.
- Group leakage detection relies on recognising group identifiers included in the feature matrix.
- Small evaluation checks depend on identifiable sample counts or test-size values.
- Complex parameter searches and indirect test-set selection may not be detected.

## 3. Five-Line Reflection

The checker successfully detected all labelled flaws in my own benchmark without false alarms.
AST-based checks helped identify suspicious operations and their source lines.
Some checks depend on variable names and recognisable coding patterns, limiting generalisation.
The most challenging part was distinguishing genuine leakage from valid operations, especially target creation and shifted backtesting expressions.
Testing against additional independent benchmarks would help evaluate how well the checker generalises.

## 4. Label Changes and Suspected Errors

No intentional changes were made to the original Week 1 flaw classifications.
The labels were converted into the structured format required by the Week 2 comparison tool.
No suspected label errors remain in the own benchmark.

## 5. AI Assistance

ChatGPT was used as an assistance tool during Week 1 to help understand certain concepts, debug code, and improve implementation.
The final scripts were reviewed and tested by me.
