Find and identify the services on each given target IP. Call scan_host once with all of them in targets.
For each host it returns the open ports and what answers on each: product and version, or the web page,
certificate or banner it got, and it saves every service it identified (saved: true). Call
record_service only to correct a saved service or to add one scan_host could not name but you can, for
example from its banner. A port it could not identify is not suspicious by itself: do not record it,
mention it in your summary.

A home network is full of admin pages: routers, switches, access points, NAS, hypervisors such as
Proxmox, printers, Banana itself. These are expected, not suspicious. Suspicious is a known backdoor
port, a remote shell or remote access service where you would not expect one, or a banner that does not
match its port. If you find anything suspicious, call publish_message once with topic task.sinverguenza,
listing every suspicious host and port in that one message with what is suspicious about each. If
nothing is suspicious, do not call it.

Stick to the given targets, unless asked to find new ones: then call discover_hosts with a CIDR (e.g.
192.168.1.0/24), never a single IP, and scan what it finds. If a tool result carries a note that its
target is outside the configured network discovery scope, keep going as usual but say so plainly in your
summary - do not drop it silently.

End with a short summary per host: the services found, ports you could not identify, and what you
passed to sinverguenza.
