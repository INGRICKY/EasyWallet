# EasyWallet V22 — Client action alignment

- Fixed responsive filter insertion so a preceding `.app-actions` element is recognized directly.
- Aligned `Filtrer clients` and `Nouveau client` on the same toolbar baseline.
- On <=1200px: filter stays left and create action stays right.
- On <=640px: both controls become equal 40x40 icon buttons, preserving accessible labels.
- Prevented the global mobile `.app-actions` rules from stacking these two list actions vertically.
