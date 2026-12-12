# How to fix: Tunnel connects but no internal DNS (SecureLink VPN Client)

## Symptoms
Users report that tunnel connects but no internal dns. You may see code VPN-619.

## Likely cause
Split-dns policy not applied.

## Fix
1. Open SecureLink Settings > Network and enable Use Tunnel DNS.
2. Disconnect and reconnect the tunnel.
3. Flush the DNS cache with ipconfig /flushdns.

## Notes
Risk level: low. Escalate to L2 if the issue returns within 24 hours.
