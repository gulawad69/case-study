# How to fix: Staged rollout stalls at 40 percent (NetCore Firmware Suite)

## Symptoms
Users report that staged rollout stalls at 40 percent. You may see code FW-3301.

## Likely cause
Update server rate-limit.

## Fix
1. Pause the rollout in the Firmware console.
2. Reduce Concurrent Devices to 50.
3. Resume the rollout and monitor the progress bar.

## Notes
Risk level: medium. Escalate to L2 if the issue returns within 24 hours.
