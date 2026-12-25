# Sandboxing

AgentWeb opens pages that nobody has checked. This page says how the browsers are separated from the rest, and where the separation ends. See [Browser Engine](../core/browser-engine.md) for how they are used.

## What is in place

| | Obscura (reads pages) | Chromium (interactive pages) |
|---|---|---|
| Process | A new process for every page | A separate worker process, replaced after 50 sessions |
| State | No cookies or stored data | A new context per session; cookies are thrown away afterwards |
| Secrets | Gets no keys or credentials | Gets a credential or session state only if the request names it |
| Network | Public addresses only | Only the origin of the page, including its scheme and port |
| Limits | 15 seconds per load, 256 MB JavaScript memory | 30 seconds per action, 90 per session, 20 actions |

Stored session states are encrypted and work only for the same organization and the same site.

## What is not in place

- AgentWeb sets no CPU limit, and no memory limit for Chromium.
- It does not turn on Chromium's own operating-system sandbox, and it does not start browsers in a container. A browser process has the rights of the user who runs AgentWeb.
- With `AGENTWEB_BROWSER_PROCESS_WORKERS=0`, Chromium is controlled from the main process instead of a worker process.

For untrusted use, run AgentWeb as its own user without special rights, in a container or virtual machine with memory and CPU limits, and without access to internal networks.

## Reading pages without a browser

HTML and documents are read as data; scripts and macros in them never run. Size, page count, time, and unpacked size are limited (see [Extraction](../core/extraction.md)), and XML with entity declarations is refused in Office files and feeds.
