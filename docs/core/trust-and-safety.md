# Trust and Safety

These checks decide whether AgentWeb may contact an address at all. How much a source counts afterwards is a separate question; see [Trust Model](../concepts/trust-model.md).

## Addresses that are refused

- Anything other than `http` and `https`, and addresses that contain a user name or password.
- Private, loopback, link-local, and reserved addresses, and `localhost`.
- Domains, including their subdomains, that you list in `AGENTWEB_BLOCKED_DOMAINS`, separated by commas.

There is no built-in list of malicious or phishing sites.

## Check at connection time

A public name can point to a private address, and it can change between a check and the connection. When AgentWeb fetches a page, it therefore looks up the name, refuses it if **any** of its addresses is private, and connects only to the addresses it just checked. This also covers redirects, crawls, `robots.txt`, and documents.

Differences to know:

- **Obscura** refuses private addresses itself.
- **Chromium** is checked before the page opens, but looks up the name again itself.
- **Webhooks** are checked in the same way, when the monitor is created and again at each delivery.
- **With an HTTP proxy**, AgentWeb connects to your proxy, and the proxy must block private addresses.

`AGENTWEB_ALLOW_PRIVATE_TARGETS=1` turns the private-address check off, for example to read an intranet. Do not set it on a server that others can use.

## Behaviour towards other sites

- **`robots.txt`** is followed by the crawler. If the file cannot be read, the site is not crawled; a missing file means there are no rules. Single pages read by `/extract`, `/solve`, monitors, and the browser are not checked against `robots.txt`.
- **Pauses:** the crawler waits at least 0.1 seconds between requests to a host (`AGENTWEB_CRAWL_MIN_INTERVAL_SECONDS`).
- **Refusals** are accepted. After an HTTP 429 or 503 a page is tried at most three times, and not again if the server asks for more than 5 seconds. Search services that refuse are left alone for a while.
- AgentWeb uses its own name as user agent. It does not solve CAPTCHAs, get around bot protection, or read search engines' result pages.

## Content

AgentWeb does not filter topics or judge whether content is legal or harmful. The parser removes text that a page hides from readers, but visible text can still contain instructions aimed at AI agents. Treat all page text as untrusted.

See also [security/threat-model.md](../security/threat-model.md).
