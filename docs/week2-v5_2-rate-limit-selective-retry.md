
# Week2 V5.2 â€” selective retry preparation for RateLimitError only

This is an offline preparation step. It makes zero Azure calls.

Reviewed full-run failure breakdown:
- 18 RateLimitError: transient/retryable
- 14 BadRequestError: Azure content filtering
- 2 ContentFilterFinishReasonError: Azure content filtering

The script removes only the 18 RateLimitError rows from the durable checkpoint.
The 16 content-filter failures remain preserved and are not automatically retried.

Before rewriting the checkpoint, it creates a numbered backup:
`checkpoint_results_before_rate_limit_retry_XX.jsonl`

Expected checkpoint size after preparation:
`24570 - 18 = 24552`

Run:

```powershell
python src\week2_prepare_rate_limit_retry.py
```

Expected marker:
`WEEK2_V5_2_RATE_LIMIT_RETRY_PREPARE_OK`

Stop after this command. The actual Azure retry is a separate controlled step.
