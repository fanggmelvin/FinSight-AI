# FinSight AI benchmark

The benchmark exercises FinSight's upload, calculation, reporting and workbook question-answering code. The regression suite also exercises the Streamlit workflows. The accuracy result below measures the deterministic financial outputs against independent expected values.

## Verified results

| Workbook group | Workbooks passed | Numerical financial outputs | Saved cell values | Source cell references | All checks |
| --- | ---: | ---: | ---: | ---: | ---: |
| Synthetic annual and transaction workbooks | 24 of 24 | 492 of 492 | 240 of 240 | 240 of 240 | 1,116 of 1,116 |
| Home Depot forecasting model and FP&A financial model | 2 of 2 | 73 of 73 | 40 of 40 | 40 of 40 | 154 of 154 |
| Total | 26 of 26 | 565 of 565 | 280 of 280 | 280 of 280 | 1,270 of 1,270 |

The pytest suite passed 508 cases, including 48 added for this benchmark. The upload-to-answer test exercises Copilot routing with a simulated model response. All seven public workbook downloads and the separate live OpenAI connectivity check failed at DNS resolution in the test environment. The table includes the generated fixtures and the two available Excel models.

The synthetic suite generates 12 transaction workbooks and 12 annual statement workbooks with varied headers, column orders, units and actual or forecast labels. Financial checks cover revenue, COGS, gross profit, gross margin, budget variance, monthly revenue, revenue change reconciled across product, country and segment, and revenue under a stated growth assumption. Other checks cover sheet and period selection, original source rows, report contents and citations. A growth assumption check verifies the resulting arithmetic. Forecast accuracy requires a separate backtest against realized results.

The Home Depot checks compare annual revenue, COGS, gross profit and gross margin with values saved in the income statement for all available years. The FP&A checks independently sum saved transaction values to verify revenue, COGS, gross profit, gross margin and calendar-month revenue. Workbook lookup and citation checks compare sampled FinSight answers with the stored values and addresses in the workbook XML. The checks use an absolute tolerance of `1e-6`, with a half-cent tolerance for Home Depot monetary outputs after scaling to dollars and exact two-decimal text matching for the growth scenario.

Five workflows used for résumé scope are workbook Q&A with cell citations, financial and budget variance analysis, revenue driver attribution, growth scenario modeling, and executive reporting with evidence. The machine checks validate selected outputs for each workflow. Streamlit regression tests cover navigation, scenario controls, report downloads and Copilot request routing.

## Reproduce the results

Run these commands from the project root in PowerShell. Pass the local paths to the two models for the reference-model checks. The generated fixtures require only the project dependencies.

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m benchmarks.run --workbook 'path\to\Fang_Home Depot forecasting model.xlsx' --workbook 'path\to\FP&A_Financial_Model.xlsx' --download-public --output .pytest_cache/finsight-benchmark.json
```

The JSON records completed checks, failures and machine timings by workbook group. The runner keeps public workbooks in the pytest cache and excludes failed downloads from tested-workbook counts.

## Measure analyst time saved

The two reference workbooks had a median machine import time of 0.157 seconds in the benchmark run. The 90% analyst time-savings target requires paired measurements with Excel and FinSight.

Give at least three Excel users matched tasks in both tools. Include an actual-versus-budget variance, a revenue decline investigation, and an executive summary with a growth scenario. Use equivalent workbook variants and alternate which tool goes first. Time each task from opening the source workbook until the participant submits a deliverable that meets the same accuracy and source requirements. Record participant, task, workbook, tool order, elapsed seconds, corrections and completion. Report failures and the number of accepted pairs alongside the median paired time reduction. For each accepted pair, calculate `100 × (Excel time − FinSight time) / Excel time`.
