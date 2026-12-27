# Incident Report: Cobalt Strike Beacon and Pre-Ransomware Activity

Case reference: IR-2023-0718-DE
Evidence: EDR process telemetry, firewall logs, 4-hour packet capture.

## Situation

On 18 July 2023 the EDR platform raised a credential-access alert on a domain controller
at the Hamburg site. Investigation found an interactive operator rather than automated
malware.

## Initial access

Access came through an unpatched external appliance, not through email. The appliance was
reachable from the internet on port 443 and had not been updated for fourteen months.
There was no phishing message and no document attachment in this incident.

## The affected hosts

Three hosts were involved: HAM-DC-01 at 172.20.4.10, HAM-FS-02 at 172.20.4.55 and
HAM-ADM-07 at 172.20.9.112. The operator moved between them using valid domain
credentials obtained from memory on the first host.

## Tooling

EDR telemetry identified a Cobalt Strike beacon injected into `rundll32.exe`, beaconing to
203.0.113.42 every 60 seconds with a 20 percent jitter over HTTPS. A second staging
address, 192.0.2.19, served the beacon payload. The beacon's named pipe followed the
pattern `\\.\pipe\msagent_*`, which is a default Cobalt Strike artefact.

Credential access used a renamed copy of a well-known dumping utility, executed as
`svc_update.exe` with a SHA-256 of
9f2a4c6e8b1d3f507a9c2e4b6d8f0a1c3e5b7d9f1a3c5e7b9d1f3a5c7e9b1d3f.

## Pre-ransomware indicators

Volume shadow copies were deleted on HAM-FS-02. A 2.1 GB archive was staged in
`C:\Windows\Temp\arch\` and partially transferred to 203.0.113.42. Encryption had not
started when the environment was isolated.

## Detection notes

The firewall logged the beacon traffic for eleven days before the EDR alert. Nothing
reviewed those logs. The appliance vulnerability had been published for nine months.

## Recommendations

Rebuild all three hosts and reset the domain's krbtgt account twice. Patch or remove the
external appliance. Block 203.0.113.42 and 192.0.2.19. Alert on volume shadow copy
deletion, which has almost no legitimate use. Review firewall logs for long-lived
periodic outbound sessions.
