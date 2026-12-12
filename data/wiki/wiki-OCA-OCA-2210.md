# How to fix: Agent high CPU after upgrade (Orbit Cloud Agent)

## Symptoms
Users report that agent high cpu after upgrade. You may see code OCA-2210.

## Likely cause
Log verbosity left at debug.

## Fix
1. Edit /etc/oca/agent.conf and set log_level to info.
2. Restart the service with systemctl restart oca-agent.
3. Confirm CPU returns below 5 percent within 10 minutes.

## Notes
Risk level: low. Escalate to L2 if the issue returns within 24 hours.
