# Incident Report: Emotet Infection, Rotterdam Logistics Office

Case reference: IR-2019-0311-NL
Evidence: 22-minute packet capture, Zeek connection logs, endpoint telemetry.

## Situation

On 11 March 2019 endpoint protection on a Windows 10 workstation at the Rotterdam
logistics office raised a detection for a macro-enabled document. The capture was taken
after the alert, so delivery is partly visible.

## The infected host

The compromised machine is 10.44.12.87, hostname RTM-WS-0412, MAC address
3c:97:0e:a1:bb:04, which resolves to Wistron. The host account belongs to a scheduling
clerk with no administrative rights.

## Delivery

The user opened an attachment named `Factuur_20190311.doc` received from a supplier
address that had itself been compromised. The macro invoked PowerShell with an encoded
command that retrieved a payload from hxxp://dekkerbouw-nl[.]com/wp-content/8sj2/ over
port 80. The responding address was 185.22.67.14.

The retrieved file was 312,832 bytes and began with the MZ header. Unlike a disguised
extension, this payload was written directly to `%TEMP%` with a random five-character
name and executed by the macro.

## Malware identification

Zeek flagged repeated POSTs to three addresses on non-standard ports: 185.22.67.14:8080,
91.205.175.9:7080 and 46.105.131.79:8443. The pattern of a short registration POST
followed by periodic beacons every 15 minutes is consistent with Emotet. Endpoint
telemetry named the sample Trojan:Win32/Emotet.PAA.

Emotet is a loader and commonly delivers TrickBot or Qakbot as a second stage. No second
stage was observed inside the capture window.

## Detection notes

Zeek recorded 148 connection attempts to the three command and control addresses. There
were no IDS alerts for the initial document, because the macro itself was not detected;
the first alert came from the endpoint agent at execution, not from the network.

## Recommendations

Isolate and rebuild 10.44.12.87. Block 185.22.67.14, 91.205.175.9 and 46.105.131.79.
Disable macros from the internet by group policy. Treat the supplier mailbox as
compromised and notify them out of band.
