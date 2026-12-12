# Orbit Cloud Agent Administrator Manual (v3.0)
Product SKU: OCA-SW  Revision date: 2025-06-01

## 1. Overview
The Orbit Cloud Agent is a software product. This manual covers installation, configuration, safety, and troubleshooting. The Orbit Cloud Agent is a software product. This manual covers installation, configuration, safety, and troubleshooting. The Orbit Cloud Agent is a software product. This manual covers installation, configuration, safety, and troubleshooting. 

## 2. Installation
Unpack the device, verify the contents against the packing list, and follow the quick-start card. Unpack the device, verify the contents against the packing list, and follow the quick-start card. Unpack the device, verify the contents against the packing list, and follow the quick-start card. 

## 3. Troubleshooting
### 3.1 Error OCA-1203: Agent cannot enroll to the tenant
Cause: expired enrollment token.
Procedure:
Step 1. Generate a new enrollment token in the Orbit portal under Devices > Tokens.
Step 2. Run oca-cli enroll --token <token> on the endpoint.
Step 3. Verify status with oca-cli status; it should read Connected.

### 3.2 Error OCA-2210: Agent high CPU after upgrade
Cause: log verbosity left at debug.
Procedure:
Step 1. Edit /etc/oca/agent.conf and set log_level to info.
Step 2. Restart the service with systemctl restart oca-agent.
Step 3. Confirm CPU returns below 5 percent within 10 minutes.

## 4. Safety and compliance
Use only the supplied power adapter. Do not open the enclosure. Use only the supplied power adapter. Do not open the enclosure. Use only the supplied power adapter. Do not open the enclosure. Use only the supplied power adapter. Do not open the enclosure. 