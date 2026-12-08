<!--
SPDX-License-Identifier: CC-BY-SA-4.0
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
-->

# Branding

| File | What it is |
|------|------------|
| `canary-logo.svg` | The CANARY logo and wordmark. |
| `apple-touch-icon.png` | The icon for a phone's home screen (180 x 180 pixels, opaque: iOS fills transparency with black and rounds the corners itself). |
| `notice.txt` | The trademark notice shown in the footer of the instrument's web page. |

The CANARY name and logo are trademarks of Nimmo Smith Technologies Limited. They
are **not** covered by any licence in this repository (see the Trademark section
of [LICENSING.md](../../LICENSING.md)). For that reason `canary-logo.svg` carries
no SPDX licence identifier, and no separate copy of the file is kept anywhere else in the tree. The mark or the name also
appears in some CAD, print and circuit board files; the licences on those files grant no right to use either. The same holds for `apple-touch-icon.png`, which
is the mark as the page header shows it (the mark's group from `canary-logo.svg`, clipped at the 64-unit box of its nested SVG, as browsers draw it), centred on a white
square and rendered with Inkscape: an SVG of viewBox `18.5 4 56 56` with a white background rectangle and the group inside a clip path of the rectangle `0 0 64 64`, exported with
`inkscape in.svg --export-type=png --export-filename=apple-touch-icon.png -w 180 -h 180`.

Photographs and screen captures in `docs/images/` show the logo. The licence on
them does not cover the name or logo.

## Where the CANARY branding appears

- The repository's `README.md` shows the logo.
- The instrument's web interface shows the logo, an icon made from its mark, and the
  notice, by default. `src/scripts/deploy.sh` copies `canary-logo.svg` and
  `notice.txt` to `~/canary-src/branding/` on the board, and the web interface reads
  them from there. Without them the page shows its title as plain text and no notice.
- The unit names itself with the brand name: the WiFi network name (`CANARY-xxxx`),
  the hostname (`canary-xxxx`) and the system ID (`canary-<MAC>`, recorded as
  `system_id` in every frame's metadata).

## Replacing the branding

A build that the [trademark policy](../../TRADEMARKS.md) does not allow to carry
the CANARY name must replace the logo, the notice and the brand name. On the unit,
create
`/etc/canary/branding/` with any of:

| File | Effect |
|------|--------|
| `logo.svg` | Shown instead of the CANARY logo. With a custom logo and no `favicon.svg` the page has no icon. |
| `favicon.svg` | The page icon. |
| `apple-touch-icon.png` | The icon for a phone's home screen (180 x 180 pixels). With a custom logo and no `apple-touch-icon.png` there is none. |
| `brand.conf` | `KEY=value` lines (see below). |

`brand.conf` keys:

| Key | Meaning | Default |
|-----|---------|---------|
| `TITLE` | The page title, and the text shown when there is no logo. | `CANARY` |
| `NOTICE` | The footer line. An empty value shows no footer. | the CANARY notice |
| `BRAND` | The prefix of the names the unit creates: lower-case letters and digits, starting with a letter, at most 16. The WiFi network name uses it in capitals. | `canary` |

For example:

```
TITLE=YourBrand Sampler
NOTICE=YourBrand is a trademark of its owner.
BRAND=yourbrand
```

`BRAND` is read when the names are first created. Set it before the first start of
`canary-ap` and `canary-identity` (before provisioning, or by deleting
`/etc/canary/system-id` and `/etc/canary/wifi.conf` and restarting them): a unit
keeps the name and system ID it already has.
