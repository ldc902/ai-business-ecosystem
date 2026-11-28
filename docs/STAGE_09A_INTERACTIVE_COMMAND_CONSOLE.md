# Stage 09A — Interactive command console

**Status:** merged through PR #73 as commit `2cfe03f7a6ec6694f3a47863f7848504fbf6e58f`. PR and post-merge CI passed on Python 3.11 and 3.12 (493 tests per version) plus Cloudflare Pages. The code is merged but has not been deployed to a live API service. This interface is not a claim that the worker is deployed or that the ecosystem is continuously autonomous.

## Objective

Give the owner a persistent browser entry point for communicating with the API and issuing bounded commands at any time, without making the owner responsible for routine background scheduling.

## Interface

Open `/console` on the same origin as the API. The interface provides:

- A free-text prompt interpreted as a bounded strategy/research review.
- `/help`, `/status`, `/agents`, and `/review <objective>` commands.
- `/queue <objective>` for asynchronous council work only when the embedded worker is reported as running.
- `/job <uuid>` for a previously queued job.
- Runtime mode, worker state, queue counters, capability boundaries, and configured council-role status.

This is an operator console for the existing council APIs, not unrestricted shell access, a general-purpose conversational endpoint, or an external-action executor. Free-text instructions invoke the existing strategy-review API. Commands are not interpreted as arbitrary Python, shell, SQL, or provider tool instructions.

## Security and privacy

- The static console is same-origin and uses relative API paths; it does not call third-party browser endpoints.
- The application bearer key is held in page memory only. It is not written to localStorage, sessionStorage, cookies, URLs, or source files, and is cleared on disconnect or page reload.
- Protected API endpoints still enforce the existing application bearer authentication. Serving the static page does not grant access to protected data.
- The page uses a restrictive Content Security Policy, no-store response caching, and frame/nosniff protections.
- Live-mode reviews require an explicit per-command checkbox confirming public business information and provider-sharing consent. Demo mode does not contact model providers.
- Existing server-side pattern screening remains best effort; users must not submit secrets, OTPs, bank details, buyer records, identity documents, or confidential data.
- Queueing is blocked in the interface unless runtime status confirms the embedded worker is running. Job status is polled with a bounded wait; the job ID remains available for later inspection.
- Existing default-deny approval controls remain authoritative. The console does not grant owner approvals or authorize publishing, customer outreach, purchases, financial actions, legal commitments, or account changes.

## Packaging and verification

The static HTML, JavaScript, and CSS assets are included as Python package data so they are present in the installed application image. Tests cover public shell delivery, security headers, same-origin assets, no browser-storage persistence, and continued API authentication.

A successful page response does not mean a connected production deployment exists. The operator must deploy the updated application, configure its API key in a secret store, and open the console over HTTPS. Worker status must be read from the API rather than inferred from the console being open.

## Known limitation

The first version supports council strategy/research reviews and operational status commands only. It does not yet provide durable multi-turn chat memory, arbitrary tool execution, file uploads, push notifications, or a separate user/role management system. Those require distinct security and data-retention design reviews.