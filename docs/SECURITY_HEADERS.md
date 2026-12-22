# Production HTTP security headers

**Status: not enforced by the current GitHub Pages deployment.**

Last checked: 22 December 2026. Production URL: https://trintechdigitaldefense.github.io/

## Observed production state

The homepage returned HTTP 200 over HTTPS, and the browser reported a valid TLS certificate. Plain HTTP redirected to HTTPS.

The observed response did **not** include:

- `Strict-Transport-Security` (HSTS)
- `Content-Security-Policy` (CSP)
- `X-Content-Type-Options`
- `Referrer-Policy`
- `Permissions-Policy`

The response identified GitHub Pages as the origin service with a Fastly/Varnish delivery hop. That is not evidence that TrinTech has configured a managed edge policy.

## Important hosting limitation

GitHub Pages does not read this repository's `.headers` file as an HTTP response-header configuration. The file cannot enable HSTS, CSP, or other response headers. Do not claim that these controls are active until the production response confirms them.

The current site also contains inline JavaScript and CSS and loads Google Fonts. A restrictive CSP must therefore be designed and tested carefully. Do not apply a broad policy with `unsafe-inline` or wildcard sources just to make a scanner report a pass.

## Required deployment decision

Choose a supported edge or hosting configuration that can set response headers for the public site. Options include:

1. Put a custom domain behind a managed CDN/edge proxy that supports response-header policies.
2. Move the static site to a host that supports a version-controlled headers file or equivalent response-header configuration.

The public `github.io` hostname itself cannot be placed behind TrinTech-controlled DNS in the same way as a domain TrinTech owns. A custom domain and DNS ownership decision may therefore be required.

## Candidate baseline for staging

Review and test these controls before enabling them in production:

- HSTS with a conservative initial max-age; only consider `includeSubDomains` or preload after every affected hostname is confirmed HTTPS-only.
- `X-Content-Type-Options: nosniff`.
- `Referrer-Policy: strict-origin-when-cross-origin` (or a stricter policy if business workflows permit).
- `Permissions-Policy: camera=(), microphone=(), geolocation=()` for this brochure site.
- CSP initially in report-only mode. Build a policy around the actual scripts, styles, fonts, images, navigation and integrations. Prefer hashes/nonces or refactoring inline code over broad `unsafe-inline`.
- CSP `frame-ancestors 'none'` unless an approved embedding requirement exists.

## Production acceptance checklist

- [ ] Confirm custom domain, DNS owner, CDN/edge provider and origin architecture.
- [ ] Configure headers in the actual edge/hosting layer, not in `.headers`.
- [ ] Verify HTTP redirects to HTTPS.
- [ ] Verify TLS and HSTS behaviour on the production hostname.
- [ ] Inspect response headers on the homepage, Trust Centre, blog and product pages.
- [ ] Run CSP in report-only mode and fix violations before enforcement.
- [ ] Test theme toggle, mobile navigation, FAQ, WhatsApp/email links and all page assets after policy changes.
- [ ] Record exact observed header values and verification date.

Until this checklist is complete, the site should be described as HTTPS-enabled with valid TLS, but **not** as having a complete HTTP security-header baseline.
