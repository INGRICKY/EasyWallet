# EasyWallet Frontend V21 — Mobile button & topbar correction

This pass targets two regressions reported after V20:

1. buttons felt oversized on small screens;
2. topbar actions could collide/overlap when horizontal space was limited.

## Changes

- Mobile topbar now uses a collision-safe two-column grid.
- On phones the topbar is intentionally reduced to menu + brand + search + profile.
- Lower-priority tools are hidden from the phone topbar instead of being squeezed together.
- Explicit topbar tool priority classes replace fragile `nth-of-type` behavior.
- Brand text automatically disappears at 430px and below.
- Topbar controls scale to 36px / 34px / 32px across smaller breakpoints.
- General mobile buttons are more compact in height, padding and font size.
- Table action buttons use an even denser mobile size.
- Action bars wrap into compact rows instead of forcing every button to full width.
- Explicit `.btn-block` buttons remain full width by design for form submit CTAs.
- Button groups wrap instead of causing horizontal overflow.

## Target widths

- 992px+: full desktop/tablet shell
- 768–991px: reduced tool strip
- 431–767px: compact mobile topbar with brand label
- 341–430px: icon + logo topbar
- 320–340px: extra-compact controls
