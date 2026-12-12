# How to fix: Agent cannot enroll to the tenant (Orbit Cloud Agent)

## Symptoms
Users report that agent cannot enroll to the tenant. You may see code OCA-1203.

## Likely cause
Expired enrollment token.

## Fix
1. Generate a new enrollment token in the Orbit portal under Devices > Tokens.
2. Run oca-cli enroll --token <token> on the endpoint.
3. Verify status with oca-cli status; it should read Connected.

## Notes
Risk level: low. Escalate to L2 if the issue returns within 24 hours.
