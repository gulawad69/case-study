# How to fix: Certificate rejected on connect (SecureLink VPN Client)

## Symptoms
Users report that certificate rejected on connect. You may see code VPN-801.

## Likely cause
Client certificate expired.

## Fix
1. Request a renewed certificate from the self-service portal.
2. Import the certificate into the SecureLink keystore.
3. Reconnect; the status should read Authenticated.

## Notes
Risk level: medium. Escalate to L2 if the issue returns within 24 hours.
