# Incident Report: Malware Infection at the Japan Field Office

Case reference: IR-2017-0627-JP
Analyst: E. Hadnett
Evidence: 370-second packet capture (17,239 packets), Snort alerts (subscription ruleset),
Suricata alerts (Emerging Threats Pro).

## 1. Situation

On 27 June 2017 two intrusion detection systems raised high-priority alerts for a Windows host
at the company's Japan office. The task was to identify the compromised machine, how it was
infected, and the malware involved.

The Suricata log is dated 28 June because it was produced by replaying the capture with
tcpreplay. All times in this report come from the capture and the Snort log, in UTC.

## 2. The infected host

The compromised machine is 192.168.1.96. It is the only internal host generating traffic and
appears in all 381 IPv4 conversations. Its MAC address is 00:15:c5:de:c7:3b, which resolves to
Dell. A DHCP request names the host FlashGordon-PC.

Filtering by user agent returns 637 requests claiming Internet Explorer 6 on Windows XP and
only two claiming Internet Explorer 11. Those two are POSTs to the command and control server,
not the user browsing. All 642 requests came from the malware, which changes user agent by job.
Three of the four strings report Windows NT 6.1 with WOW64, so the host is most likely 64-bit
Windows 7. Because all four strings came from the malware, that is an inference, not proof.

## 3. How the infection occurred

The capture opens with a DNS lookup for matied.com at 13:38:32.234. 418 milliseconds later the
host sends GET /gerv.gun to 119.28.70.207 using WinHttpRequest, a scripting component rather
than a browser. The server returns 241,664 bytes beginning 4D 5A, the MZ header of a Windows
executable, followed by the DOS stub and the PE section names. The .gun extension is a disguise.
Snort rule 15306 fires on those two bytes.

Nothing precedes the request. There is no landing page, no redirect and no exploit kit, so
delivery happened outside the capture window.

Open-source reporting identifies a Japanese invoice malspam campaign on the same day. Two zip
attachments each held a JavaScript file with a double extension, DOC0978043-2017.6.doc.js and
2017-547805549-231.pdf.js, so a recipient with file extensions hidden would see a document.
Both downloaded matied.com/gerv.gun, the URL in this capture, and the payload hash published
with them matches the file extracted from the capture.

The chain is therefore malspam, zip attachment, double-extension dropper, then gerv.gun. The
email itself is not in evidence, so this rests on the matching URL and hash rather than on
direct observation.

## 4. Malware identification and behaviour

Both sensors identify the same family independently. Snort reports Win.Trojan.Pushdo outbound
connections 498 times out of 591 alerts. Suricata reports Backdoor.Win32.Pushdo.s check-ins
823 times.

Third-party analysis labels the payload Shiotob or Ursnif, a banking trojan, not Pushdo. These
are not in conflict: IDS signatures classify network behaviour, antivirus classifies file
content, and Pushdo is a loader, so traffic and payload can carry different names.

At 13:43:49 the host resolves centler.at to 119.28.70.207, the same server that delivered the
payload. Two POST check-ins follow. One machine runs both delivery and command and control
under two domain names.

Three more files arrive between 13:43:52 and 13:43:58: trow.exe, wp.exe and t64.bin. The first
two are Windows executables. t64.bin is 3.1 MB and does not begin with MZ, so it is encrypted
or packed and its contents cannot be determined from the capture.

From 13:44:01 the host sends 637 POST requests to unrelated legitimate websites, having
resolved 402 domains in six minutes. No user browses at that rate. This decoy traffic hides one
real command and control connection inside hundreds of harmless-looking ones and is
characteristic of Pushdo.

## 5. Detection comparison

The two sensors gave different coverage. The counts differ for identical traffic, 498 against
823, because alert counts are not event counts and rules fire at different points in a session.
Suricata also flagged three sinkhole signatures that Snort missed, showing part of the attacker
infrastructure had already been seized. Snort found more on web content.

The 81 obfuscated-JavaScript and policy alerts look like an exploit kit at first. They are false
positives. Every one falls between 13:44:01 and 13:44:40, after the 13:38:32 infection, and they
come from the legitimate sites hit by the decoy traffic. Reporting them as the infection vector
would reverse cause and effect.

## 6. Impact and recommendations

Operational. Isolate and rebuild 192.168.1.96. Pushdo is a loader, so the payload set is unknown
and cleaning is unreliable. Treat credentials used on that host as compromised. Block
119.28.70.207, 145.131.10.21, 143.95.151.192 and 59.106.164.230 at the perimeter. Blocking
matied.com alone would not have stopped the command and control, which ran on a second domain
at the same address. Hunt other hosts for the same pattern.

Strategic. Block script files inside archives at the mail gateway and enforce visible file
extensions by group policy, which defeats the double extension used here (ISO/IEC 27001:2022
A.8.7, protection against malware). Add invoice-themed lures to awareness training (A.6.3).
Subscribe to threat intelligence so known sinkholed infrastructure is blocked before it is
contacted (A.5.7). Align incident handling with NIST SP 800-61 and NCSC phishing guidance.
