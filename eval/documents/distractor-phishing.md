# Incident Report: Credential Phishing Against Outlook Web Access

Case reference: IR-2021-0902-UK
Evidence: Mail gateway logs, authentication logs, no packet capture.

## Situation

On 2 September 2021 the service desk received three reports of an unexpected password
reset prompt. Authentication logs showed successful sign-ins for two accounts from an
address with no prior history.

## Affected accounts

Two accounts were accessed: a finance analyst and a payroll administrator. No endpoint
was compromised. There is no malware in this incident and no executable was downloaded.

## Delivery

A phishing message spoofing the internal IT service desk directed recipients to
hxxps://owa-portal-verify[.]net/auth, hosted at 198.51.100.73. The page was a
pixel-accurate copy of the organisation's Outlook Web Access sign-in form, including the
organisation's own banner image hotlinked from the real site.

Eleven recipients opened the message. Four submitted credentials. Two of the four had
multi-factor authentication enforced and the sign-in failed at the second factor.

## Post-compromise activity

Both successful sessions created an inbox rule named `.` that moved any message
containing the words invoice, payment or bank to the RSS Feeds folder and marked it read.
This is a standard business email compromise preparation step and is intended to hide the
reply traffic of an invoice fraud attempt from the account owner.

No data was exfiltrated in bulk. Mailbox audit logs show 61 individual message opens
across the two accounts.

## Detection notes

The mail gateway did not quarantine the message. Its sending domain had been registered
eight days earlier and had a valid certificate, so neither reputation nor TLS inspection
flagged it. The detection came from users, not from tooling.

## Recommendations

Reset credentials and revoke sessions for all four accounts that submitted. Enforce
multi-factor authentication for the remaining two. Block 198.51.100.73 and the sending
domain. Alert on inbox rules that move mail to RSS Feeds, which is rarely legitimate.
Add newly registered domains to the gateway's risk scoring.
