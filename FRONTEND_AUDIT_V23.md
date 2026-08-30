# EasyWallet Frontend V23 — Medium-screen topbar

This pass focuses specifically on the topbar between tablet and compact-laptop widths.

## Behaviour

- 992–1279 px: compact desktop topbar with a reduced brand, usable global search, only priority tools, and an avatar/logout user chip.
- 992–1099 px: additional compaction removes the message indicator to protect the search area.
- 768–991 px: a single-row tablet topbar with menu + brand on the left and search + notifications + profile on the right.
- Secondary chat/document/print controls are hidden before they can wrap or overlap.
- Brand names and search inputs use min-width:0 and ellipsis to prevent collision.
- Controls are normalized to 38px in medium ranges.
